"""Milton's day (pretend money only). The GitHub workflow starts this many times a day; each run works out which
phase it is and does only that:

  collect  evenings, overnight, weekends: store new headlines for every stock (trading/news.py)
  plan     from 6:45 a.m.: collect the latest news, then write the day's plan: focus stocks and when to sprint
           (trading/planner.py). A plan written late goes straight into the sprint.
  sprint   one long run: a check every 3 minutes inside the planned window, focus stocks only, everything closed at
           the end (trading/sprint.py). If the moment never comes, no trade, and the journal says so.
  review   after the close: replay the day to learn (trading/review.py), then collect the evening's news
  cleanup  the sprint is over but a position is still open (its final check failed): close it now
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

    final = {}

    def run(at, flatten=False):
        # A second final check (a retry) only closes what is left: the sprint's record and summary exist already.
        res = paper_trader.run(datetime.now(timezone.utc), fetch=fetch, cfg=cfg, window=(start, end), flatten=flatten,
                               observe=False, news=news, focus=focus, exits_only=bool(final))
        if flatten and res.get("status") == "ran":
            final["done"] = True
        print(datetime.now(timezone.utc).strftime("%H:%M:%S"), res, flush=True)
        return res

    live_state = {}
    n = sprint.run_sprint(start, end, now=lambda: datetime.now(timezone.utc), sleep=time.sleep, run=run, save=save_progress,
                          every_min=float(cfg["check_every_min"]), save_every_min=30,
                          publish=lambda: publish_live(state=live_state),
                          publish_every_min=float(cfg["live_publish_every_min"]),
                          on_error=lambda e: (traceback.print_exc(), _alert(
                              f"One sprint check failed ({type(e).__name__}: {str(e)[:120]}); the sprint carried on.",
                              datetime.now(timezone.utc))))
    return n                     # the final check journals the "why no trade" sprint summary (trading/whynot.py)


def save_progress(run=subprocess.run, alert=None, environ=None):
    """Save the data files to GitHub mid-sprint. A failure is written to the journal instead of being ignored
    (the workflow also saves once more at the end). Returns True when saved."""
    environ = os.environ if environ is None else environ
    if environ.get("MILTON_SAVE") != "1":
        return True
    res = run(["bash", "cloud_save.sh"], check=False)
    if res.returncode != 0:
        (alert or _alert)(f"Milton could not save his progress to GitHub during the sprint (cloud_save.sh exit code "
                          f"{res.returncode}). He keeps going; the end-of-run save will try again.",
                          datetime.now(timezone.utc))
        return False
    return True


WRANGLER = "wrangler@4.163.0"    # Cloudflare's official publishing tool, pinned (released Nov 16 2026)


def publish_live(run=subprocess.run, build=None, environ=None, alert=None, state=None):
    """Rebuild the website and publish it to Cloudflare Pages in the middle of a sprint (the live view).
    The keys travel only in the environment of the publishing tool, never on its command line or in a file.
    A failure is written to the journal once per sprint; it never stops trading. Returns True when published."""
    env = os.environ if environ is None else environ
    token, account, project = env.get("CF_TOKEN"), env.get("CF_ACCOUNT"), env.get("CF_PROJECT")
    if not (token and account and project):
        return False
    if build is None:
        import build_site
        build = build_site.build
    build()
    res = run(["npx", "--yes", WRANGLER, "pages", "deploy", "site", f"--project-name={project}", "--branch=main",
               "--commit-dirty=true"], env={**env, "CLOUDFLARE_API_TOKEN": token, "CLOUDFLARE_ACCOUNT_ID": account},
              capture_output=True, text=True, check=False, timeout=300)
    if res.returncode != 0:
        print(f"live website update failed (exit code {res.returncode})", flush=True)
        if state is not None and not state.get("alerted"):
            state["alerted"] = True
            (alert or _alert)(f"The live website update failed during the sprint (exit code {res.returncode}). Milton "
                              "keeps trading; the website is updated again at the end of the sprint.",
                              datetime.now(timezone.utc))
        return False
    print(datetime.now(timezone.utc).strftime("%H:%M:%S"), "live website published", flush=True)
    return True


def leftover_positions(now):
    """True if a position is still open while the market is open (it can still be sold today)."""
    from trading import clock
    from trading.paper_trader import DATA, TRADE_COLS, _read
    s = clock.session(now)
    return bool(s and s[0] <= now < s[1] and (_read(DATA / "milton_trades.csv", TRADE_COLS)["status"] == "open").any())


def run_day(now, cfg, collect, plan, sprint, review, trade_once, output=None, manual=False, time_now=None):
    """Decide the phase, do it, and write `phase=...` for the workflow. Returns the phase.
    `time_now` gives the current time AFTER slow steps (collecting news and planning take about a minute)."""
    time_now = time_now or (lambda: datetime.now(timezone.utc))
    from trading import clock, planner
    from trading import sprint as sprint_mod
    from trading.review import reviewed_days
    today_plan = planner.load()
    ph = sprint_mod.phase(now, today_plan, reviewed_days(), cfg)
    if ph == "collect":
        collect(now, cfg=cfg)
    elif ph == "plan":
        try:
            res = collect(now, cfg=cfg)
        except Exception:                                    # no fresh headlines: plan without news, not without a plan
            traceback.print_exc()
            res = {"status": "failed"}
        try:
            today_plan = plan(now, news_ok=res.get("status") == "ok", cfg=cfg)
        except Exception as e:                              # a planning bug must never cost a whole trading day
            traceback.print_exc()
            reason = f"{type(e).__name__}: {str(e)[:120]}"
            today_plan = planner.backup(now, cfg, reason)
            _alert(f"Milton could not write its plan ({reason}). He uses a backup plan instead: the default "
                   f"{today_plan['label']} window with the whole watchlist. See the GitHub Actions log.", now)
        now = time_now()                                      # planning took a while: decide with the time NOW
        if sprint_mod.phase(now, today_plan, reviewed_days(), cfg) == "sprint":
            ph = "sprint"
    elif ph == "review":
        review(now, cfg=cfg)
        collect(now, cfg=cfg)
    elif ph == "idle" and leftover_positions(now):
        ph = "cleanup"
        trade_once(now, cfg=cfg)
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
                trade_once=lambda n, cfg: paper_trader.run(n, cfg=cfg, window=(n, n), observe=False, exits_only=True),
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
