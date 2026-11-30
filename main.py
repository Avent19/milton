"""Milton's day (pretend money only). The GitHub workflow starts this many times a day; each run works out which
phase it is and does only that:

  collect  evenings, overnight, weekends: store new headlines for every stock (trading/news.py)
  plan     from 6:45 a.m.: collect the latest news, then write the day's plan: focus stocks and when to sprint
           (trading/planner.py). A plan written late goes straight into the sprint.
  sprint   one long run: a check every 3 minutes inside the planned window, focus stocks only, everything closed at
           the end (trading/sprint.py). If the moment never comes, no trade, and the journal says so.
  review   after the close: replay the day to learn (trading/review.py), then collect the evening's news
  idle     nothing to do (a manual "Run workflow" click still checks open positions)

If anything crashes, the full error is printed (see the GitHub Actions log) and an alert goes into the journal so it
shows on the site. The run then ends normally, so the website still gets rebuilt."""
import os
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path


def _alert(text, now):
    from trading.review import _journal
    try:
        _journal(text, now)
    except Exception:
        traceback.print_exc()


def real_sprint(start, end, plan, cfg):
    """The real 3-minute loop: Yahoo bars (daily history fetched once), Finnhub confirmations, saves to GitHub."""
    from datafeeds import market_data
    from trading import paper_trader, sprint
    cache = {}
    focus = [f["symbol"] for f in plan.get("focus") or []]
    news = plan.get("news") if plan.get("news_ok") else None

    def fetch(symbols, now):
        if "daily" not in cache:
            md = market_data.fetch(symbols, now)                  # first check: 5 days of 1-minute bars + daily history
            cache["daily"] = md["daily"]
            return md
        return {"bars": market_data.fetch_intraday(symbols), "daily": cache["daily"]}

    def run(at, flatten=False):
        res = paper_trader.run(datetime.now(timezone.utc), fetch=fetch, cfg=cfg, window=(start, end), flatten=flatten,
                               observe=False, news=news, focus=focus)
        print(datetime.now(timezone.utc).strftime("%H:%M:%S"), res, flush=True)

    def save():
        if os.environ.get("MILTON_SAVE") == "1":
            subprocess.run(["bash", "cloud_save.sh"], check=False)

    n = sprint.run_sprint(start, end, now=lambda: datetime.now(timezone.utc), sleep=time.sleep, run=run, save=save,
                          every_min=float(cfg["check_every_min"]), save_every_min=30,
                          on_error=lambda e: (traceback.print_exc(), _alert(
                              f"One sprint check failed ({type(e).__name__}: {str(e)[:120]}); the sprint carried on.",
                              datetime.now(timezone.utc))))
    import pandas as pd
    from trading.paper_trader import TRADE_COLS, _read
    note = sprint.waited_note(_read(Path("data/milton_trades.csv"), TRADE_COLS), plan)
    if note:
        _alert(note, datetime.now(timezone.utc))
    return n


def run_day(now, cfg, collect, plan, sprint, review, trade_once, output=None, manual=False):
    """Decide the phase, do it, and write `phase=...` for the workflow. Returns the phase."""
    from trading import clock, planner
    from trading import sprint as sprint_mod
    from trading.review import reviewed_days
    today_plan = planner.load()
    ph = sprint_mod.phase(now, today_plan, reviewed_days(), cfg)
    if ph == "collect":
        collect(now, cfg=cfg)
    elif ph == "plan":
        res = collect(now, cfg=cfg)
        today_plan = plan(now, news_ok=res.get("status") == "ok", cfg=cfg)
        if sprint_mod.phase(now, today_plan, reviewed_days(), cfg) == "sprint":
            ph = "sprint"
    elif ph == "review":
        review(now, cfg=cfg)
        collect(now, cfg=cfg)
    elif ph == "idle" and manual:
        trade_once(now, cfg=cfg)
    if ph == "sprint":
        b = sprint_mod.bounds(today_plan["window"], clock.market_date(now), cfg)
        sprint(b[0], b[1], plan=today_plan, cfg=cfg)
    if output:
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"phase={ph}\n")
    print("Milton phase:", ph, flush=True)
    return ph


def main():
    from trading import news, paper_trader, planner, review, settings
    now = datetime.now(timezone.utc)
    cfg = settings.load()
    try:
        run_day(now, cfg,
                collect=lambda n, cfg: news.collect(n, None),
                plan=lambda n, news_ok, cfg: planner.run(n, cfg=cfg, news_ok=news_ok),
                sprint=lambda s, e, plan, cfg: real_sprint(s, e, plan, cfg),
                review=lambda n, cfg: review.run(n, cfg=cfg),
                trade_once=lambda n, cfg: paper_trader.run(n, cfg=cfg, window=(n, n), observe=False),
                output=os.environ.get("GITHUB_OUTPUT"), manual=os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch")
    except Exception as e:
        traceback.print_exc()
        _alert(f"Milton's run crashed ({type(e).__name__}: {str(e)[:150]}). See the GitHub Actions log.", now)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                f.write("phase=crashed\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
