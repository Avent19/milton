"""Shadow dry run: replay every recent finished market day (with a plan file) through all six shadows, in a COPY of
data/, check that every pretend account is isolated, and build the website from that copy. Never changes data/.

    python shadow_dryrun.py            (needs Yahoo prices: run it on GitHub, Actions tab -> "Shadow dry run")
"""
import json
import shutil
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd


def _checks(trades, daily, live_trades):
    """Plain-English problems ([] = all good)."""
    out = []
    if len(trades):
        per = trades.groupby(["date", "shadow", "seed"])["pnl_usd"].sum().round(6)
        day = daily.set_index(["date", "shadow", "seed"])["pnl_usd"].round(6)
        bad = [k for k, v in per.items() if abs(day.get(k, 0.0) - v) > 1e-6]
        if bad:
            out.append(f"daily totals do not add up for {bad[:3]}")
        for (sh, seed, d), g in trades.groupby(["shadow", "seed", "date"]):
            if (g["entry_time"] > g["exit_time"]).any():
                out.append(f"{sh}/{seed} {d}: a sale before its buy")
        if len(trades[trades["shadow"] == "F"]):
            out.append("cash (F) traded")
        cost_in = (trades["entry_fill"] / trades["entry_quote"]).round(9).nunique()
        cost_out = (trades["exit_fill"] / trades["exit_level"]).round(9).nunique()
        if cost_in != 1 or cost_out != 1:
            out.append("not every shadow paid the same costs")
    f = daily[daily["shadow"] == "F"]
    if len(f) and float(pd.to_numeric(f["pnl_usd"]).abs().sum()) != 0.0:
        out.append("cash (F) earned or lost money")
    live = daily[(daily["shadow"] == "A") & (daily["basis"] == "live record")]["date"].astype(str)
    for d in live:
        a = trades[(trades["shadow"] == "A") & (trades["date"].astype(str) == d)]
        m = live_trades[live_trades["opened_at"].astype(str).str[:10] == d] if len(live_trades) else live_trades
        if sorted(zip(a["symbol"], a["entry_time"])) != sorted(zip(m["symbol"], m["opened_at"])):
            out.append(f"{d}: shadow A did not copy live Milton's trades")
    return out


def run(now, fetch=None, universe=None, work=None):
    from datafeeds import market_data
    from trading import clock, settings, shadow, sprint
    import build_site
    cfg = settings.load()
    universe = universe or market_data.UNIVERSE
    work = Path(work or tempfile.mkdtemp())
    src = Path("data").resolve()
    shutil.copytree(src, work / "data", dirs_exist_ok=True)
    shutil.rmtree(work / "data" / "shadows", ignore_errors=True)        # start the scores from nothing
    md = (fetch or market_data.fetch)(sorted(set(universe) | {market_data.MARKET}), now)
    old_data, old_dir, old_start = shadow.DATA, shadow.DIR, shadow.START
    shadow.DATA, shadow.DIR = work / "data", work / "data" / "shadows"
    shadow.START = date.min                                              # a rehearsal may replay older days
    days = []
    try:
        spy = md["bars"].get(market_data.MARKET)
        for day in sorted({ts.astimezone(clock.ET).date() for ts in spy.index}) if spy is not None else []:
            s = clock.session(datetime(day.year, day.month, day.day, 12, 0, tzinfo=clock.ET))
            plan = shadow.plan_for(day)
            if s is None or plan is None or now < s[1] + sprint.REVIEW_AFTER_CLOSE:
                continue
            if shadow.run_day(day, md, cfg, plan, universe):
                days.append(str(day))
        trades, daily, spy_rows = shadow.read()
    finally:
        shadow.DATA, shadow.DIR, shadow.START = old_data, old_dir, old_start
    try:
        live = pd.read_csv(work / "data" / "milton_trades.csv")
    except (OSError, ValueError, pd.errors.EmptyDataError):
        live = pd.DataFrame(columns=["symbol", "opened_at"])
    summary = {}
    for k, g in daily.groupby("shadow"):
        summary[k] = {"days": int(g["date"].nunique()), "runs": int(g["seed"].nunique()),
                      "trades": int(len(trades[trades["shadow"] == k])),
                      "pnl_usd": round(float(pd.to_numeric(g["pnl_usd"]).sum()) / max(1, g["seed"].nunique()), 2),
                      "basis": sorted(set(g["basis"].astype(str)))}
    built = True
    try:
        build_site.build(out=work / "site", data_dir=work / "data", now=now)
        built = (work / "site" / "shadows.html").exists()
    except Exception as e:
        print(f"website build failed: {type(e).__name__}: {e}")
        built = False
    return {"days": days, "summary": summary, "problems": _checks(trades, daily, live), "site_built": built,
            "spy_days": int(len(spy_rows)), "work": str(work)}


if __name__ == "__main__":
    res = run(datetime.now(timezone.utc))
    lines = ["# Shadow dry run", "", f"Days replayed: {', '.join(res['days']) or 'none'}", "",
             "| Shadow | Days | Runs | Trades | $ after costs (per run) | Basis |", "|---|---|---|---|---|---|"]
    for k, v in res["summary"].items():
        lines.append(f"| {k} | {v['days']} | {v['runs']} | {v['trades']} | {v['pnl_usd']:+.2f} | {', '.join(v['basis'])} |")
    lines += ["", f"SPY benchmark days: {res['spy_days']}", f"Website built: {res['site_built']}",
              "Problems: " + ("none" if not res["problems"] else "; ".join(res["problems"]))]
    text = "\n".join(lines)
    print(text)
    Path("shadow_dryrun_report.md").write_text(text + "\n", encoding="utf-8")
    sys.exit(1 if res["problems"] or not res["site_built"] else 0)
