"""Per-trade candlestick charts: one small JSON file per trade, data/trades/trade_<id>.json, for the Results page.

Each file holds the 1-minute candles Milton's logic actually used (the same bars the scanner, the stops and the
targets look at: datafeeds.market_data.BAR_INTERVAL), from 30 minutes before the entry to 5 minutes after the exit
(or the latest bar while the trade is open), plus the trade's facts: entry, exit, stop, target, signal, size, P&L.

Open trades are refreshed at every check. A closed trade's file is final ("complete") once the 5 minutes after the
exit have passed when it is written; a trade closed moments ago is completed by a later run (e.g. the review).
A chart problem must never stop trading: callers wrap write_all() so an error is only reported.
"""
import json
from datetime import timedelta
from pathlib import Path

import pandas as pd

from core.io import write_text
from datafeeds import market_data

DATA = Path("data")
BEFORE = timedelta(minutes=30)
AFTER = timedelta(minutes=5)
SCHEMA = 1


def _num(x):
    v = pd.to_numeric(x, errors="coerce")
    return None if pd.isna(v) else float(v)


def _text(x):
    return None if x is None or (isinstance(x, float) and x != x) or str(x) in ("", "nan", "None") else str(x)


def _ts(text):
    return pd.Timestamp(text, tz="UTC")


def trade_chart(t, bars, now):
    """The chart file's contents for trade row `t`, or None if there are no bars for it."""
    if bars is None or not len(bars):
        return None
    opened = _ts(t["opened_at"])
    closed = t.get("status") == "closed" and _text(t.get("closed_at"))
    until = min(_ts(t["closed_at"]) + AFTER, pd.Timestamp(now)) if closed else pd.Timestamp(now)
    b = bars[(bars.index >= opened - BEFORE) & (bars.index <= until) & (bars.index < pd.Timestamp(now))]
    if not len(b):
        return None
    candles = [{"t": int(ts.timestamp()), "o": round(float(r["open"]), 4), "h": round(float(r["high"]), 4),
                "l": round(float(r["low"]), 4), "c": round(float(r["close"]), 4),
                "v": None if pd.isna(r.get("volume")) else float(r["volume"])} for ts, r in b.iterrows()]
    entry = _num(t["entry_fill"])
    stake, shares = _num(t["stake"]), _num(t["qty"])
    if closed:
        pnl = {"kind": "realized", "usd": round(_num(t["proceeds"]) - stake, 6), "pct": _num(t["return_pct"])}
        exit_ = {"time": _text(t["closed_at"]), "price": _num(t["exit_fill"]), "level": _num(t.get("exit_level")),
                 "reason": _text(t["reason"])}
    else:
        value = (_num(t.get("qty_open")) or 0.0) * candles[-1]["c"]
        pnl = {"kind": "unrealized", "usd": round(value - stake, 6), "pct": round((value / stake - 1) * 100, 4)}
        exit_ = None
    try:
        flags = json.loads(t["flags"]) if isinstance(t.get("flags"), str) else {}
    except ValueError:
        flags = {}
    return {
        "schema": SCHEMA, "id": int(float(t["id"])), "symbol": str(t["symbol"]), "sector": _text(t.get("sector")),
        "status": "closed" if closed else "open", "timeframe": market_data.BAR_INTERVAL,
        "complete": bool(closed) and pd.Timestamp(now) >= _ts(t["closed_at"]) + AFTER + timedelta(minutes=1),
        "signal": {"bucket": "STRONGER", "plan": _text(t.get("plan")), "plan_key": _text(t.get("plan_key")),
                   "why_plan": _text(t.get("why_plan")), "mode": _text(t.get("mode")),
                   "time_limit_min": _num(t.get("limit_min")), "flags": flags},
        "entry": {"time": _text(t["opened_at"]), "price": entry, "quote": _num(t.get("quote")),
                  "confirmed_by": _text(t.get("quote_source2")), "confirm_price": _num(t.get("quote2"))},
        "exit": exit_,
        "stop": entry * (1 - _num(t["sl"]) / 100), "target": entry * (1 + _num(t["tp"]) / 100),
        "trailing_stops": [],
        "size": {"stake_usd": stake, "shares": shares},
        "pnl": pnl,
        "window": {"from": candles[0]["t"], "to": candles[-1]["t"], "minutes_before_entry": int(BEFORE.total_seconds() // 60),
                   "minutes_after_exit": int(AFTER.total_seconds() // 60)},
        "candles": candles,
    }


def path_for(trade_id, out_dir=None):
    return Path(out_dir or DATA / "trades") / f"trade_{int(float(trade_id))}.json"


def write_all(trades, bars_by_symbol, now, out_dir=None):
    """Write or refresh chart files. Open trades: always refreshed. Closed trades: until complete. Returns trade ids."""
    written = []
    if trades is None or not len(trades):
        return written
    for _, t in trades.iterrows():
        if _num(t.get("id")) is None:
            continue
        p = path_for(t["id"], out_dir)
        if t.get("status") == "closed" and p.exists():
            try:
                if json.loads(p.read_text(encoding="utf-8")).get("complete"):
                    continue
            except ValueError:
                pass
        c = trade_chart(t, bars_by_symbol.get(str(t["symbol"])), now)
        if c is None:
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        write_text(p, json.dumps(c, separators=(",", ":")))
        written.append(c["id"])
    return written
