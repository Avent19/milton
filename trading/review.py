"""The after-close review: Milton replays the whole day to learn, without trading.

Every `review_every_min` minutes from 9:35 until 30 minutes before the deadline, he looks at the market exactly as it
was AT THAT MOMENT (the scanner only uses bars that had started before that time, and daily history from earlier days:
no peeking at the future), and writes down the best-scoring stocks (never Avoid). A stock is not written down again
within 15 minutes, so one long move does not count as many separate lessons. Then he replays the later bars to see
what each exit plan would have returned after costs: that part SHOULD use later prices, it is the outcome.

Results go to data/observations/YYYY-MM.csv (kind = "replay", with the sprint window each moment belongs to).
Days already reviewed are listed in data/reviews.csv; a missed evening is caught up later (Yahoo keeps ~5 days).
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from core.io import write_csv
from datafeeds import market_data
from trading import brain, clock, scanner, settings, shadow, sprint, whynot

DATA = Path("data")
REVIEWS = DATA / "reviews.csv"
DEDUPE = timedelta(minutes=15)
FIRST = (9, 35)
LAST_BEFORE_DEADLINE = timedelta(minutes=30)


def review_day(day, md, cfg, universe=None, news=None, now=None):
    """Observation rows (finished) for one market day."""
    s = clock.session(datetime(day.year, day.month, day.day, 12, 0, tzinfo=clock.ET))
    if s is None:
        return []
    dl = clock.deadline(s[0], cfg)
    t = datetime(day.year, day.month, day.day, *FIRST, tzinfo=clock.ET).astimezone(timezone.utc)
    last = dl - LAST_BEFORE_DEADLINE
    step = timedelta(minutes=float(cfg["review_every_min"]))
    pick = dict(cfg, max_observations_per_run=int(cfg["review_top_n"]))
    seen, rows = {}, []
    while t <= last:
        scan = scanner.scan(md, t, cfg, universe, news=news)          # only what was known at time t
        fresh = [r for r in scan if t - seen.get(r["symbol"], t - 2 * DEDUPE) >= DEDUPE]
        for o in brain.observe(fresh, t, pick):
            o.update(kind="replay", window=sprint.window_of(t, cfg))
            seen[o["symbol"]] = t
            rows.append(o)
        t += step
    if not rows:
        return []
    done = brain.resolve(pd.DataFrame(rows), md["bars"], now or (s[1] + timedelta(hours=1)), cfg)
    return done.to_dict("records")


def reviewed_days():
    try:
        return set(pd.read_csv(REVIEWS)["date"].astype(str))
    except (OSError, ValueError, KeyError, pd.errors.EmptyDataError):
        return set()


def _days_in(md):
    spy = md["bars"].get(market_data.MARKET)
    if spy is None or not len(spy):
        return []
    return sorted({ts.astimezone(clock.ET).date() for ts in spy.index})


def _save(rows):
    df = pd.DataFrame(rows)
    for month, part in df.groupby(pd.to_datetime(df["date"]).dt.strftime("%Y-%m")):
        path = DATA / "observations" / f"{month}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            old = pd.read_csv(path)
        except (OSError, ValueError, pd.errors.EmptyDataError):
            old = pd.DataFrame()
        both = pd.concat([old, part], ignore_index=True)
        write_csv(both.drop_duplicates(subset="id", keep="first"), path)


def _journal(text, now):
    from trading.paper_trader import JOURNAL_COLS, _read
    j = _read(DATA / "journal.csv", JOURNAL_COLS)
    row = {"ts": clock.utc_text(now), "kind": "system", "symbol": "", "text": text, "extra": "", "sub": ""}
    write_csv(pd.concat([j, pd.DataFrame([row])], ignore_index=True), DATA / "journal.csv")


def _plan_news(day):
    """That day's own plan (data/plans/YYYY-MM-DD.json), so a caught-up review keeps that day's news."""
    import json
    for path in (DATA / "plans" / f"{day}.json", DATA / "day_plan.json"):
        try:
            p = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if p.get("date") == str(day):
            return p.get("news") if p.get("news_ok") else None
    return None


def missed_sprint_note(day, cfg):
    """A journal line when the planned sprint never ran, or ran for less than half its checks. None if all was well."""
    plan = shadow.plan_for(day)
    if plan is None:
        if not any((DATA / "plans").glob("*.json")):
            return None                                      # before Milton made plans
        return (f"Missed sprint on {day}: no plan was written, so there was no sprint and no trade. GitHub probably started "
                "none of his morning runs in time.")
    b = sprint.bounds(plan.get("window"), day, cfg)
    if b is None:
        return None
    label = plan.get("label") or plan["window"]
    planned = int((b[1] - b[0]).total_seconds() // (60 * float(cfg["check_every_min"]))) + 1
    checks = int((whynot.load(day) or {}).get("checks") or 0)
    if checks == 0:
        return (f"Missed sprint on {day}: the plan was the {label} window, but no check ran, so there was no chance to trade. "
                "Usually GitHub started no run in time; it can also mean no prices could be downloaded.")
    if checks < planned / 2:
        return (f"Short sprint on {day}: only {checks} of about {planned} checks ran in the {label} window. "
                "Usually GitHub started the run late.")
    return None


def run(now, fetch=None, universe=None, cfg=None):
    """Review every finished market day in Yahoo's recent bars that has not been reviewed yet."""
    cfg, universe = cfg or settings.load(), universe or market_data.UNIVERSE
    md = (fetch or market_data.fetch)(sorted(set(universe) | {market_data.MARKET}), now)
    done, out, out_shadow = reviewed_days(), [], []
    for day in _days_in(md):
        s = clock.session(datetime(day.year, day.month, day.day, 12, 0, tzinfo=clock.ET))
        if str(day) in done or s is None or now < s[1] + sprint.REVIEW_AFTER_CLOSE:
            continue
        rows = review_day(day, md, cfg, universe, news=_plan_news(day), now=now)
        if rows:
            _save(rows)
        log = pd.DataFrame([{"date": str(day), "observations": len(rows), "reviewed_at": clock.utc_text(now)}])
        try:
            old = pd.read_csv(REVIEWS)
        except (OSError, ValueError, pd.errors.EmptyDataError):
            old = pd.DataFrame()
        DATA.mkdir(exist_ok=True)
        write_csv(pd.concat([old, log], ignore_index=True), REVIEWS)
        stats = sprint.window_stats(pd.DataFrame(rows), cfg) if rows else {}
        best = max(((v["mean"], w) for w, v in stats.items() if v["mean"] is not None), default=None)
        _journal(f"Review of {day}: replayed the day every {cfg['review_every_min']} minutes and wrote down {len(rows)} "
                 "observations (watched, not traded)."
                 + (f" Today's best window on paper: {sprint.LABELS[best[1]]} ({best[0]:+.2f}% a Strong-setup trade). "
                    "One day proves little." if best else ""), now)
        note = missed_sprint_note(day, cfg)
        if note:
            _journal(note, now)
        out.append(str(day))
    for day in _days_in(md):                                 # shadow tests: score each finished day once, in order
        s = clock.session(datetime(day.year, day.month, day.day, 12, 0, tzinfo=clock.ET))
        plan = shadow.plan_for(day) if s is not None and now >= s[1] + sprint.REVIEW_AFTER_CLOSE else None
        if plan:
            try:
                if shadow.run_day(day, md, cfg, plan, universe):
                    out_shadow.append(str(day))
            except Exception as e:                           # keeping score must never break Milton's own review
                print(f"shadow tests not run for {day}: {type(e).__name__}: {e}")
    try:                                                     # fill in chart files for any trade that lacks one
        from trading import charts
        from trading.paper_trader import TRADE_COLS, _read
        charts.write_all(_read(DATA / "milton_trades.csv", TRADE_COLS), md["bars"], now)
    except Exception as e:
        print(f"chart files not written: {type(e).__name__}: {e}")
    return {"days": out, "shadow_days": out_shadow}
