"""Risk limits. One lucky (or glitchy) trade must never be able to enlarge future bets.

 - Bets are sized from a FIXED base (sizing_capital, default $500), never from reported equity.
   The base can only shrink when verified equity falls below it (or grow by a % of REALIZED profit if you allow it).
 - Hard caps: dollars per trade, % per trade, total exposure, one stock, one sector (shared market risk).
 - Circuit breaker: daily loss, max drawdown, abnormal equity jump, or a failed reconciliation stops all
   new buying. Drawdown / abnormal / reconcile trips stay latched until you delete data/circuit_breaker.json.
"""
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import pandas as pd

from core.io import write_text

BREAKER = Path("data/circuit_breaker.json")
ET = ZoneInfo("America/New_York")


def sizing_base(cfg, verified_equity, realized, reconcile_ok):
    """The only number bet sizes are built from. Unrealized profit never raises it."""
    if not reconcile_ok or verified_equity is None:
        return 0.0                                  # no verified equity, no new bets
    base = cfg["sizing_capital"] + max(0.0, realized) * cfg["compound_realized_pct"] / 100
    return max(0.0, min(base, verified_equity))


def exposures(open_df):
    """Dollars at cost (what was paid for what is still held): total, by stock symbol and by sector."""
    if open_df is None or open_df.empty:
        return 0.0, {}, {}
    d = open_df.copy()
    d["stake"] = pd.to_numeric(d["stake"], errors="coerce").fillna(0.0)
    f = (pd.to_numeric(d["qty_open"], errors="coerce") / pd.to_numeric(d["qty"], errors="coerce")).fillna(1.0).clip(0, 1)
    d["at_cost"] = d["stake"] * f
    by_sym = d.groupby(d["symbol"].astype(str).str.upper())["at_cost"].sum().to_dict()
    by_sector = d.groupby(d["sector"].astype(str).str.lower())["at_cost"].sum().to_dict()
    return float(d["at_cost"].sum()), by_sym, by_sector


def allowed_size(want, symbol, sector, open_df, cash, reserve, base, cfg):
    """Largest bet <= want that respects EVERY limit. Returns (size, name_of_the_limit_that_cut_it)."""
    total, by_sym, by_sector = exposures(open_df)
    sym, sec = str(symbol).upper(), str(sector).lower()
    caps = {
        "dollar cap per trade": cfg["max_trade_usd"],
        "percent cap per trade": base * cfg["max_trade_pct"] / 100,
        "cash reserve": cash - reserve,
        "total exposure limit": base * cfg["max_total_exposure_pct"] / 100 - total,
        "single stock limit": cfg["max_stock_exposure_usd"] - by_sym.get(sym, 0.0),
        "same-sector limit": base * cfg["max_group_exposure_pct"] / 100 - by_sector.get(sec, 0.0),
    }
    reason, cap = min(caps.items(), key=lambda kv: kv[1])
    if want <= cap:
        return want, ""
    return max(0.0, cap), reason


# ---------- circuit breaker ----------
def breaker_state():
    try:
        return json.loads(BREAKER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def trip(reason, kind="latched"):
    state = {"kind": kind, "reason": reason, "tripped_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")}
    write_text(BREAKER, json.dumps(state))
    return state


def check_breaker(cfg, equity, equity_log, reconcile_ok, base, now=None):
    """Return (halted, reason). `equity_log` is the equity history DataFrame (before this check's row), with UTC
    timestamps. "Today" for the daily loss limit is the US market's date (New York time), not the UTC date."""
    state = breaker_state()
    if state.get("kind") == "latched":
        return True, f"circuit breaker tripped: {state.get('reason')} (delete data/circuit_breaker.json to resume)"
    if not reconcile_ok:
        trip("the ledger and trade list disagree")
        return True, "circuit breaker tripped: the ledger and trade list disagree"
    if equity_log is not None and len(equity_log):
        eq = pd.to_numeric(equity_log["equity"], errors="coerce").dropna()
        if len(eq):
            last, peak = float(eq.iloc[-1]), float(eq.max())
            if last > 0 and abs(equity - last) / last * 100 > cfg["abnormal_move_pct"]:
                trip(f"equity moved {abs(equity - last) / last * 100:.0f}% between two checks (${last:,.2f} to ${equity:,.2f})")
                return True, "circuit breaker tripped: abnormal equity movement"
            if peak > 0 and (peak - equity) / peak * 100 >= cfg["max_drawdown_pct"]:
                trip(f"drawdown of {(peak - equity) / peak * 100:.0f}% from the peak of ${peak:,.2f}")
                return True, "circuit breaker tripped: maximum drawdown reached"
        now = now or datetime.now(timezone.utc)
        day = now.astimezone(ET).date()
        stamps = pd.to_datetime(equity_log["ts"], utc=True, errors="coerce")
        today = equity_log[stamps.dt.tz_convert(ET).dt.date == day]
        if len(today):
            start_of_day = float(pd.to_numeric(today["equity"], errors="coerce").iloc[0])
            loss = start_of_day - equity
            if loss >= base * cfg["daily_loss_limit_pct"] / 100 > 0:
                return True, f"daily loss limit reached (down ${loss:,.2f} today); buying resumes tomorrow"
    return False, ""
