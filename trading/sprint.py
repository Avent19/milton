"""Sprints: instead of jogging all day, Milton trades hard for one 2-hour window a day and learns the rest of the time.

THE DAY
  collect (evening, overnight) gather every new headline (trading/news.py)
  plan    (from 6:45 a.m.)   focus stocks and today's window, from the news and the evidence (trading/planner.py)
  sprint  (2 hours)          one long job: a check every 3 minutes, no new buys in the last 15 minutes, and at the
                             end of the window everything is closed by the job itself, on its own clock
  review  (after the close)  replay the whole day every 3 minutes (only using prices known at each moment), see what
                             each exit plan would have made, and learn which window works best

CHOOSING THE WINDOW
  He compares the windows on his "Strong setup" observations (Balanced plan, after costs): the average of daily
  averages, with an uncertainty across days. A window only counts after `learn_min_days` days of evidence; then the
  best cautious estimate (average minus uncertainty) wins. Until then: "open", the busiest part of the day.
  The review replays EVERY window every day, so all three keep collecting evidence whichever one he trades.
"""
import statistics
from datetime import datetime, timedelta

import pandas as pd

from trading import clock

ET = clock.ET
WINDOWS = {"open": "09:35", "midday": "11:35", "close": "13:45"}       # start times, New York time
LABELS = {"open": "Open (8:35 CT)", "midday": "Midday (10:35 CT)", "close": "Close (12:45 CT)"}   # shown in Central Time
DEFAULT = "open"
MIN_LEFT = timedelta(minutes=30)          # a window cut shorter than this by an early close does not exist that day
PLAN_FROM = (6, 45)                       # the day's plan is written from 6:45 a.m. New York time
EARLY_START = timedelta(minutes=60)       # a sprint job may start up to an hour early and wait
REVIEW_AFTER_CLOSE = timedelta(minutes=10)
FINAL_RETRIES = 3                         # extra tries, a minute apart, if the final check could not close everything


def bounds(window, day, cfg):
    """(start, end) of a window on a market `day` (UTC datetimes), or None if it does not exist that day."""
    probe = datetime(day.year, day.month, day.day, 12, 0, tzinfo=ET)
    dl = clock.deadline(probe, cfg)
    if dl is None or window not in WINDOWS:
        return None
    h, m = (int(x) for x in WINDOWS[window].split(":"))
    start = datetime(day.year, day.month, day.day, h, m, tzinfo=ET)
    end = min(start + timedelta(minutes=float(cfg["sprint_minutes"])), dl)
    if end - start < MIN_LEFT:
        return None
    return start.astimezone(clock.timezone.utc), end.astimezone(clock.timezone.utc)


def window_of(t, cfg):
    day = clock.market_date(t)
    for w in WINDOWS:
        b = bounds(w, day, cfg)
        if b and b[0] <= t < b[1]:
            return w
    return None


def _mean_unc(vals, cfg=None):
    from trading.brain import uncertainty
    if not vals:
        return None, None
    return statistics.mean(vals), uncertainty(vals, cfg)


def window_stats(obs, cfg=None):
    """{window: {"mean", "unc", "days", "n"}} from Strong-setup observations (Balanced plan, after costs)."""
    out = {}
    ok = obs is not None and len(obs) and {"window", "bucket", "r_balanced", "date"} <= set(obs.columns)
    for w in WINDOWS:
        daily, n = [], 0
        if ok:
            sub = obs[(obs["window"] == w) & (obs["bucket"] == "STRONGER")].copy()
            sub["r_balanced"] = pd.to_numeric(sub["r_balanced"], errors="coerce")
            sub = sub.dropna(subset=["r_balanced"])
            n = len(sub)
            daily = [float(g["r_balanced"].mean()) for _, g in sub.groupby("date")]
        m, u = _mean_unc(daily, cfg)
        out[w] = {"mean": m, "unc": u, "days": len(daily), "n": n}
    return out


def time_left(window, day, cfg, now):
    """True if `window` exists on `day` and has at least MIN_LEFT still to go at `now`."""
    b = bounds(window, day, cfg)
    return bool(b) and b[1] - now >= MIN_LEFT


def choose_window(stats, cfg, day=None, now=None):
    """(window, why). Only windows that exist on `day`, with at least MIN_LEFT still to go at `now`, can be chosen."""
    exists = [w for w in WINDOWS if day is None or bounds(w, day, cfg)]
    if not exists:
        return DEFAULT, "the market is closed"
    if day is not None and now is not None:
        left = [w for w in exists if time_left(w, day, cfg, now)]
        if not left:
            return exists[-1], "too late: under 30 minutes are left of every window today, so no buys"
        exists = left
    ok = [(s["mean"] - s["unc"], w) for w in exists for s in [stats.get(w) or {}]
          if s.get("unc") is not None and s.get("days", 0) >= cfg["learn_min_days"]]
    if not ok:
        w = DEFAULT if DEFAULT in exists else exists[0]
        return w, f"not enough evidence yet, so the default ({LABELS[w]})"
    low, w = max(ok)
    return w, f"best so far: {LABELS[w]} (cautious estimate {low:+.2f}% a trade)"


def phase(now, plan, reviewed, cfg):
    """What this run should do: "collect" (news), "plan", "sprint", "review" or "idle"."""
    s = clock.session(now)
    if s is None:
        return "collect"                                    # weekends and holidays: keep collecting headlines
    opens, closes = s
    today = str(clock.market_date(now))
    if now >= closes + REVIEW_AFTER_CLOSE:
        return "collect" if today in reviewed else "review"
    et = now.astimezone(ET)
    if not (bool(plan) and plan.get("date") == today):
        return "plan" if (et.hour, et.minute) >= PLAN_FROM else "collect"
    b = bounds(plan["window"], clock.market_date(now), cfg)
    if b and b[0] - EARLY_START <= now < b[1]:
        return "sprint"
    return "collect" if now < opens else "idle"


def waited_note(trades, plan):
    """If the plan had focus stocks and no trade was opened that day: a journal note saying he waited (that is fine)."""
    focus = [f["symbol"] for f in (plan or {}).get("focus") or []]
    if not focus:
        return None
    opened = pd.to_datetime(trades["opened_at"], utc=True, errors="coerce") if len(trades) else pd.Series(dtype="datetime64[ns, UTC]")
    if (opened.dt.tz_convert(ET).dt.date.astype(str) == plan["date"]).any():
        return None
    return (f"Waited for {', '.join(focus)} during the {plan.get('label', 'planned')} sprint: their setups never appeared, "
            "so no trade today. That is allowed: not buying is a decision too.")


def run_sprint(start, end, now, sleep, run, save, every_min=3, save_every_min=30, on_error=None, publish=None,
               publish_every_min=15):
    """Wait for `start`, call run(at) every `every_min` minutes until `end`, then run(at, flatten=True) once.
    The final check is tried again (FINAL_RETRIES times, a minute apart) if it crashed or left a position unsold.
    Progress is saved every `save_every_min` minutes and at the end. If `publish` is given, the website is
    republished after the first check and then every `publish_every_min` minutes (the workflow publishes the final
    state after the sprint). A failing publish never stops the sprint. Returns the number of checks."""
    last_pub = None
    step = timedelta(minutes=every_min)
    if now() < start:
        sleep((start - now()).total_seconds())
    checks, last_save = 0, now()
    while now() < end:
        at = now()
        try:
            run(at)
        except Exception as e:                    # one bad check (a data hiccup) must not end the sprint
            if on_error:
                on_error(e)
        checks += 1
        if now() - last_save >= timedelta(minutes=save_every_min):
            save()
            last_save = now()
        if publish and (last_pub is None or now() - last_pub >= timedelta(minutes=publish_every_min)):
            last_pub = now()
            try:
                publish()
            except Exception as e:                # the live website is a nice-to-have; trading comes first
                if on_error:
                    on_error(e)
        k = int((now() - start) / step) + 1      # next 3-minute mark after start
        nxt = min(start + k * step, end)
        if nxt > now():
            sleep((nxt - now()).total_seconds())
    for k in range(1 + FINAL_RETRIES):
        if k:
            sleep(60)
        try:
            res = run(now(), flatten=True)
            if not (isinstance(res, dict) and res.get("unsold")):
                break
        except Exception as e:
            if on_error:
                on_error(e)
    save()
    return checks + 1
