"""The morning plan, written about 2 1/2 hours before the open from EVERYTHING Milton has: the headlines collected since
the last close (with their simple tone and urgency labels) and what his reviews have proven so far.

  focus stocks   stocks with news since the last close whose tone is not negative (he only buys), ranked by urgency,
                 then number of headlines, then tone; at most `plan_focus_max`. Stocks with negative-sounding news are
                 listed as "avoid today". No news at all: he sprints on the whole watchlist as before.
  when           1. evidence: once his reviews show which window works for stocks in the news (learn_min_days days),
                    he follows it;
                 2. starting rule (NOT proven, replaced by evidence later): a focus stock with a lot of urgent news
                    means waiting for Midday, so the first reaction can settle;
                 3. otherwise his normal window evidence, or the default (Open).
  In the sprint he only buys focus stocks, and only if their setup appears. If it never does, no trade: that is fine.

Saved to data/plans/YYYY-MM-DD.json (kept forever) and data/day_plan.json (today's), with every input listed.
"""
import json
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from core.io import write_text
from datafeeds import market_data
from trading import clock, news, settings, sprint

DATA = Path("data")


def last_close(now):
    """The most recent regular-session close before `now` (looks back up to 10 days)."""
    d = clock.market_date(now)
    for back in range(0, 11):
        day = d - timedelta(days=back)
        s = clock.session(datetime(day.year, day.month, day.day, 12, 0, tzinfo=clock.ET))
        if s and s[1] <= now:
            return s[1]
    return now - timedelta(days=1)


def _obs():
    files = sorted((DATA / "observations").glob("*.csv")) if (DATA / "observations").exists() else []
    return pd.concat([pd.read_csv(p) for p in files], ignore_index=True) if files else pd.DataFrame()


def _is_urgent(s):
    return s["urgent"] >= 2 or s["fresh"] >= 3


def run(now, cfg=None, universe=None, news_ok=True):
    cfg, universe = cfg or settings.load(), universe or market_data.UNIVERSE
    day = clock.market_date(now)
    since = last_close(now)
    summary = {k: v for k, v in news.summarize(news.load(), since, now).items() if k in universe} if news_ok else {}
    blank = {"count": 0, "tone": 0, "urgent": 0, "fresh": 0, "headlines": []}
    per = {s: summary.get(s, blank) for s in universe}

    # ---- focus stocks ----
    cands = [s for s, v in per.items() if v["count"] > 0 and v["tone"] >= 0]
    cands.sort(key=lambda s: (per[s]["urgent"] > 0, per[s]["count"], per[s]["tone"], s), reverse=True)
    focus = []
    for s in cands[: int(cfg["plan_focus_max"])]:
        v = per[s]
        why = (f"{v['count']} headline{'s' if v['count'] != 1 else ''} since the last close, tone {v['tone']:+d}"
               + (f", {v['urgent']} urgent" if v["urgent"] else "") + (f", {v['fresh']} in the last 3 hours" if v["fresh"] else ""))
        focus.append({"symbol": s, "count": v["count"], "tone": v["tone"], "urgent": v["urgent"], "fresh": v["fresh"],
                      "headlines": v["headlines"][:3], "reason": why})
    avoid = [{"symbol": s, "count": v["count"], "tone": v["tone"], "headlines": v["headlines"][:2]}
             for s, v in per.items() if v["count"] > 0 and v["tone"] < 0]
    focus_note = ("" if focus else
                  "No usable news, so he sprints on the whole watchlist." if news_ok else
                  "News unknown today (no Finnhub key, or collection failed), so he sprints on the whole watchlist.")

    # ---- when ----
    obs = _obs()
    stats = sprint.window_stats(obs, cfg)
    if len(obs) and "f_in_news" in obs.columns:            # observations from before the news features have no column
        news_obs = obs[pd.to_numeric(obs["f_in_news"], errors="coerce") == 1]
    else:
        news_obs = obs.iloc[0:0]
    news_stats = sprint.window_stats(news_obs, cfg)
    urgent_now = [f["symbol"] for f in focus if _is_urgent(f)]
    w_news, why_news = sprint.choose_window(news_stats, cfg, day, now)
    w_all, why_all = sprint.choose_window(stats, cfg, day, now)
    if focus and "best so far" in why_news:
        window, rule, why = w_news, "evidence", f"for stocks in the news, {why_news}"
    elif urgent_now and sprint.time_left("midday", day, cfg, now):
        window, rule = "midday", "starting rule"
        why = (f"urgent news for {', '.join(urgent_now)}: waiting for Midday so the first reaction can settle "
               "(a starting rule, not proven yet; his reviews will test it)")
    else:
        window, why = w_all, why_all
        rule = "evidence" if "best so far" in why_all else "default"
    b = sprint.bounds(window, day, cfg)

    plan = {
        "date": str(day), "made_at": clock.utc_text(now), "window": window, "label": sprint.LABELS[window],
        "start": clock.utc_text(b[0]) if b else "", "end": clock.utc_text(b[1]) if b else "", "why": why, "rule": rule,
        "focus": focus, "avoid": avoid, "focus_note": focus_note, "news_ok": bool(news_ok),
        "news": {s: {"count": v["count"], "tone": v["tone"], "urgent": v["urgent"]} for s, v in per.items()},
        "inputs": {"news_since": clock.utc_text(since), "headlines_considered": int(sum(v["count"] for v in per.values())),
                   "windows": stats, "news_windows": news_stats, "observations": int(len(obs))},
    }
    plan = json.loads(json.dumps(plan, default=lambda x: None if x != x else float(x)))     # plain JSON values only
    (DATA / "plans").mkdir(parents=True, exist_ok=True)
    write_text(DATA / "plans" / f"{day}.json", json.dumps(plan, indent=1))
    write_text(DATA / "day_plan.json", json.dumps(plan, indent=1))
    from trading.review import _journal
    names = ", ".join(f["symbol"] for f in focus) or "the whole watchlist"
    _journal(f"Plan for {day}: sprint in the {sprint.LABELS[window]} window ({why}). Focus: {names}."
             + (f" Avoid today (negative-sounding news): {', '.join(a['symbol'] for a in avoid)}." if avoid else "")
             + f" Based on {plan['inputs']['headlines_considered']} headlines since the last close.", now)
    return plan


def backup(now, cfg, reason):
    """If planning crashes, a simple plan so the day is not lost: the default window, the whole watchlist."""
    day = clock.market_date(now)
    window, _ = sprint.choose_window({}, cfg, day, now)
    b = sprint.bounds(window, day, cfg)
    plan = {"date": str(day), "made_at": clock.utc_text(now), "window": window, "label": sprint.LABELS[window],
            "start": clock.utc_text(b[0]) if b else "", "end": clock.utc_text(b[1]) if b else "", "rule": "backup plan",
            "why": f"the normal plan crashed ({reason}), so the default window with the whole watchlist",
            "focus": [], "avoid": [], "focus_note": "Backup plan: the whole watchlist.", "news_ok": False, "news": {},
            "inputs": {}}
    (DATA / "plans").mkdir(parents=True, exist_ok=True)
    write_text(DATA / "plans" / f"{day}.json", json.dumps(plan, indent=1))
    write_text(DATA / "day_plan.json", json.dumps(plan, indent=1))
    return plan


def load():
    try:
        return json.loads((DATA / "day_plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
