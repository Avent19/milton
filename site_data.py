"""Reads Milton's REAL files from data/ into the same shapes as sample_data.py, so build_site.py can show either.
load() returns None until the paper trader has run at least once (no ledger yet); then the site shows real data only.
Nothing here is typed in: every number is counted from a file."""
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from datafeeds import market_data
from trading import benchmark, brain, paper_trader, scanner, settings, sprint
from ui.fmt import ct, span


def _csv(path, cols=None):
    try:
        df = pd.read_csv(path)
    except (OSError, ValueError, pd.errors.EmptyDataError):
        return pd.DataFrame(columns=cols or [])
    return df


def _when(ts):
    t = pd.to_datetime(ts, utc=True, errors="coerce")
    return "" if pd.isna(t) else ct(t)                            # Central Time, e.g. "Nov 25, 09:30 CT"


def _num(x, default=0.0):
    v = pd.to_numeric(x, errors="coerce")
    return default if pd.isna(v) else float(v)


OLD_LABELS = {"Open (9:35)": "Open (8:35 CT)", "Midday (11:35)": "Midday (10:35 CT)", "Close (13:45)": "Close (12:45 CT)"}


def ct_labels(text):
    """Window names written before Dec 1 were in New York time; show them in CT. The files themselves never change."""
    text = "" if text is None else str(text)
    for old, new in OLD_LABELS.items():
        text = text.replace(old, new)
    return text


def _plan(data):
    try:
        plan = json.loads((Path(data) / "day_plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    plan["label"] = sprint.LABELS.get(plan.get("window"), ct_labels(plan.get("label")))
    plan["why"] = ct_labels(plan.get("why"))
    return plan


def _recent_trades(trades):
    """Trades opened on the most recent trading day (open ones first, then newest first) for the Live tab."""
    if trades is None or not len(trades):
        return [], None
    t = trades.copy()
    t["_t"] = pd.to_datetime(t["opened_at"], utc=True, errors="coerce")
    t = t.dropna(subset=["_t"])
    if not len(t):
        return [], None
    t["_d"] = t["_t"].dt.tz_convert("America/New_York").dt.date
    day = max(t["_d"])
    t = t[t["_d"] == day]
    t = t.assign(_open=(t["status"] == "open")).sort_values(["_open", "_t"], ascending=[False, False])
    ny = lambda x: "" if pd.isna(x) else pd.Timestamp(x, tz="UTC").tz_convert("America/Chicago").strftime("%H:%M")   # CT
    rows = [{"id": int(_num(r["id"])), "symbol": str(r["symbol"]), "status": str(r["status"]), "plan": str(r["plan"]),
             "opened": ny(r["opened_at"]), "closed": ny(r["closed_at"]) if r["status"] == "closed" else "",
             "entry": _num(r["entry_fill"]), "ret": _num(r["return_pct"], None) if r["status"] == "closed" else None,
             "reason": "" if pd.isna(r["reason"]) else str(r["reason"])} for _, r in t.iterrows()]
    return rows, day


def _latest_sprint(data):
    """The most recent 'why no trade' tally (data/sprints/YYYY-MM-DD.json), or None."""
    files = sorted((Path(data) / "sprints").glob("*.json")) if (Path(data) / "sprints").exists() else []
    try:
        return json.loads(files[-1].read_text(encoding="utf-8")) if files else None
    except ValueError:
        return None


def bucket_at_buy(t, now_bucket):
    """The rating a trade had when Milton BOUGHT it (saved with the trade), not the stock's rating today."""
    try:
        f = json.loads(t["flags"])
    except (TypeError, ValueError):
        f = {}
    if "strong" not in f:
        return now_bucket                                    # no record (a trade restored after a crash)
    return "STRONGER" if f["strong"] else "VOLATILE" if f.get("volatile") else "WEAK"


def load(data_dir, now=None, cfg=None):
    data = Path(data_dir)
    if not (data / "milton_ledger.csv").exists():
        return None
    now = now or datetime.now(timezone.utc)
    cfg = cfg or settings.load()
    trades = _csv(data / "milton_trades.csv", paper_trader.TRADE_COLS)
    for c in paper_trader.TRADE_COLS:
        if c not in trades:
            trades[c] = None
    led = _csv(data / "milton_ledger.csv")
    eq = _csv(data / "equity_log.csv", paper_trader.EQUITY_COLS)
    wl = _csv(data / "watchlist.csv")
    jr = _csv(data / "journal.csv", paper_trader.JOURNAL_COLS)
    obs_files = sorted((data / "observations").glob("*.csv")) if (data / "observations").exists() else []
    obs = pd.concat([pd.read_csv(p) for p in obs_files], ignore_index=True) if obs_files else pd.DataFrame()

    buckets = dict(zip(wl.get("symbol", []), wl.get("bucket", [])))
    prices = {r["symbol"]: (r.get("price"), r.get("quote_age_s")) for _, r in wl.iterrows()} if len(wl) else {}
    scanned = _when(wl["scanned_at"].iloc[0]) if len(wl) and "scanned_at" in wl else ""
    ages = pd.to_numeric(wl.get("quote_age_s", pd.Series(dtype=float)), errors="coerce").dropna()

    watch = []
    for _, r in wl.iterrows():
        if pd.isna(r.get("price")):
            continue
        watch.append((r["symbol"], r["name"], r["sector"], _num(r["price"]), _num(r.get("day_pct")), _num(r.get("rvol")),
                      int(_num(r.get("score"))), r["bucket"]))

    start = float(cfg["start_cash"])
    if len(eq):
        last = eq.iloc[-1]
        acct = {k: _num(last[k]) for k in ("cash", "market_value", "realized", "unrealized", "equity")}
    else:
        cash = _num(led["cash_after"].iloc[-1]) if len(led) else start
        acct = {"cash": cash, "market_value": 0.0, "realized": 0.0, "unrealized": 0.0, "equity": cash}
    acct["start"] = start
    acct["return_pct"] = (acct["equity"] / start - 1) * 100 if start else 0.0

    open_t = trades[trades["status"] == "open"]
    closed = trades[trades["status"] == "closed"].iloc[::-1]
    positions = []
    for _, t in open_t.iterrows():
        last, age = prices.get(t["symbol"], (None, None))
        last = _num(last, _num(t["entry_fill"]))
        held = span(pd.to_datetime(t["opened_at"], utc=True).to_pydatetime(), now)
        age_txt = "-" if age is None or pd.isna(age) else f"{_num(age):.0f} s"
        positions.append((t["symbol"], t["sector"], bucket_at_buy(t, buckets.get(t["symbol"], "WEAK")), _num(t["qty_open"]),
                          _num(t["entry_fill"]), last, held, age_txt, int(_num(t["id"]))))
    closed_rows = [(t["symbol"], bucket_at_buy(t, buckets.get(t["symbol"], "WEAK")), _num(t["stake"]), _num(t["return_pct"]),
                    str(t["reason"]), _when(t["closed_at"]), int(_num(t["id"]))) for _, t in closed.iterrows()]
    history = []
    for _, r in led.iloc[::-1].iterrows():
        if r["kind"] == "deposit":
            continue
        cost = _num(r.get("impact_pct"))
        tid = _num(r.get("trade_id"), None)
        history.append((_when(r["ts"]), r["symbol"], r["kind"], _num(r["cash_delta"]), cost, _num(r.get("fee_usd")),
                        _num(r["cash_after"]), None if tid is None else int(tid)))

    live_trades, live_date = _recent_trades(trades)
    stats = brain.factor_stats(obs, cfg)
    factors = []
    for group, keys in scanner.FACTOR_GROUPS:
        items = []
        for k in keys:
            fx = stats[k]
            ready = fx["unc"] is not None and fx["days"] >= cfg["learn_min_days"]
            items.append((scanner.FACTORS[k], fx["effect"], fx["unc"] if ready else None))
        factors.append((group, items))

    ps = brain.plan_stats(obs, cfg)
    plans = [(p["name"], p["tp"], p["sl"], brain.limit_text(p)) for p in brain._plans(cfg)]
    plan_obs = {p["name"]: ps[p["key"]] for p in brain._plans(cfg)}
    practice_log = [(_when(t["closed_at"]), t["symbol"], t["plan"], _num(t["entry_fill"]), _num(t["exit_fill"]),
                     _num(t["return_pct"]), str(t["reason"]), str(t["lesson"])) for _, t in closed.iterrows()]
    journal = []
    for _, j in jr.iloc[::-1].head(60).iterrows():
        extra = j.get("extra")
        if j["kind"] == "sell":
            extra = _num(extra)
        journal.append((_when(j["ts"]), j["kind"], "" if pd.isna(j.get("symbol")) else str(j["symbol"]), ct_labels(j["text"]),
                        None if pd.isna(extra) else extra, "" if pd.isna(j.get("sub")) else ct_labels(j["sub"])))
    resolved = obs[obs["status"] == "done"] if len(obs) and "status" in obs else obs
    n_closed = len(closed)
    return SimpleNamespace(
        WATCHLIST=watch, ACCOUNT=acct, POSITIONS=positions, CLOSED=closed_rows, HISTORY=history,
        EQUITY=[_num(x) for x in eq.get("equity", [])], IS_TRADING=bool(cfg.get("enabled", True)), IS_SAMPLE=False,
        PRACTICE_GOAL=int(cfg["practice_goal"]), EXIT_PLANS=plans, PRACTICE_LOG=practice_log, FACTORS=factors,
        JOURNAL=journal, PLAN_OBS=plan_obs, MODE=brain.mode(n_closed, cfg), SCANNED=scanned,
        AGES=(float(ages.min()), float(ages.max())) if len(ages) else None,
        OBS={"watched": len(obs), "resolved": len(resolved),
             "days": int(resolved["date"].nunique()) if len(resolved) else 0},
        HALTED=bool(eq["halted"].iloc[-1]) if len(eq) and "halted" in eq else False,
        SCOREBOARD=benchmark.scoreboard(eq, trades, cfg),
        LIVE_TRADES=live_trades, LIVE_DATE=live_date, WHY=_latest_sprint(data),
        PLAN=_plan(data), WINDOW_STATS=sprint.window_stats(obs, cfg),
    )
