"""Milton's day (pretend money only). The GitHub workflow starts this several times a day; each run works out which
phase it is and does only that:

  scout   before the open: count news headlines, choose today's 2-hour sprint window (trading/scout.py)
  sprint  one long run: a check every 3 minutes inside the window, everything closed at the end (trading/sprint.py)
  review  after the close: replay the day to learn, without trading (trading/review.py)
  idle    nothing to do (a manual "Run workflow" click still checks open positions)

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

    def fetch(symbols, now):
        if "daily" not in cache:
            md = market_data.fetch(symbols, now)                  # first check: 5 days of 1-minute bars + daily history
            cache["daily"] = md["daily"]
            return md
        return {"bars": market_data.fetch_intraday(symbols), "daily": cache["daily"]}

    def run(at, flatten=False):
        res = paper_trader.run(datetime.now(timezone.utc), fetch=fetch, cfg=cfg, window=(start, end), flatten=flatten,
                               observe=False, news=plan.get("news") if plan.get("news_ok") else None)
        print(datetime.now(timezone.utc).strftime("%H:%M:%S"), res, flush=True)

    def save():
        if os.environ.get("MILTON_SAVE") == "1":
            subprocess.run(["bash", "cloud_save.sh"], check=False)

    return sprint.run_sprint(start, end, now=lambda: datetime.now(timezone.utc), sleep=time.sleep, run=run, save=save,
                             every_min=float(cfg["check_every_min"]), save_every_min=30,
                             on_error=lambda e: (traceback.print_exc(), _alert(
                                 f"One sprint check failed ({type(e).__name__}: {str(e)[:120]}); the sprint carried on.",
                                 datetime.now(timezone.utc))))


def run_day(now, cfg, scout, sprint, review, trade_once, output=None, manual=False):
    """Decide the phase, do it, and write `phase=...` for the workflow. Returns the phase."""
    from trading import clock
    from trading import scout as scout_mod
    from trading import sprint as sprint_mod
    from trading.review import reviewed_days
    plan = scout_mod.load_plan()
    ph = sprint_mod.phase(now, plan, reviewed_days(), cfg)
    if ph == "scout":
        plan = scout(now, cfg=cfg)
        now = datetime.now(timezone.utc) if now is None else now
        if sprint_mod.phase(now, plan, reviewed_days(), cfg) == "sprint":
            ph = "sprint"
    if ph == "sprint":
        day = clock.market_date(now)
        if not plan or plan.get("date") != str(day):
            w, why = sprint_mod.choose_window({}, cfg, day)
            plan = {"date": str(day), "window": w, "news": {}, "news_ok": False}
        b = sprint_mod.bounds(plan["window"], day, cfg)
        sprint(b[0], b[1], plan=plan, cfg=cfg)
    elif ph == "review":
        review(now, cfg=cfg)
    elif ph == "idle" and manual:
        trade_once(now, cfg=cfg)
    if output:
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"phase={ph}\n")
    print("Milton phase:", ph, flush=True)
    return ph


def main():
    from trading import paper_trader, review, scout, settings
    now = datetime.now(timezone.utc)
    cfg = settings.load()
    try:
        run_day(now, cfg,
                scout=lambda n, cfg: scout.run(n, cfg=cfg),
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
