"""The transaction ledger: an append-only record of every pretend dollar and share that moves.
Nothing is ever edited or deleted in it. Cash and share quantities can always be rebuilt from it,
and reconcile() checks it against the trade list so double-counting cannot hide."""
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from core.io import write_csv

LEDGER = Path("data/milton_ledger.csv")
COLUMNS = ["seq", "ts", "trade_id", "symbol", "kind", "cash_delta", "share_delta", "price",
           "fee_usd", "impact_pct", "cash_after", "note"]
TOL = 0.01          # one cent


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def tid(x):
    """Trade ids as plain text: 1, 1.0 and '1' are all the same trade; blank/NaN means 'no trade'."""
    try:
        if x is None or x != x or str(x).strip() == "":
            return ""
        return str(int(float(x)))
    except (TypeError, ValueError):
        return str(x)


def read(path=None):
    path = Path(path or LEDGER)
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    led = pd.read_csv(path)
    led["trade_id"] = led["trade_id"].map(tid)
    return led


def add(kind, cash_delta=0.0, share_delta=0.0, trade_id="", symbol="", price=0.0, fee_usd=0.0,
        impact_pct=0.0, note="", path=None, ts=None):
    """Append one row. Refuses to let cash go negative. `ts` (UTC text) defaults to now."""
    path = Path(path or LEDGER)
    old = read(path)
    cash_before = float(old["cash_after"].iloc[-1]) if len(old) else 0.0
    after = round(cash_before + cash_delta, 6)
    if after < -TOL:
        raise ValueError(f"ledger refused: cash would become ${after:,.2f}")
    row = {"seq": len(old) + 1, "ts": ts or _now(), "trade_id": tid(trade_id), "symbol": symbol, "kind": kind,
           "cash_delta": round(cash_delta, 6), "share_delta": share_delta, "price": price,
           "fee_usd": round(fee_usd, 6), "impact_pct": round(impact_pct, 4), "cash_after": after, "note": note}
    path.parent.mkdir(parents=True, exist_ok=True)
    write_csv(pd.concat([old, pd.DataFrame([row])], ignore_index=True)[COLUMNS], path)
    return after


def reconcile(trades, path=None, equity_path=None):
    """Compare the ledger with the trade list. Returns {"ok": bool, "problems": [...], ...}."""
    problems = []
    led = read(path)
    if led.empty:
        return {"ok": False, "problems": ["the ledger is empty"], "ledger_cash": 0.0, "trade_cash": 0.0}
    deposits = float(led.loc[led["kind"] == "deposit", "cash_delta"].sum())
    ledger_cash = float(led["cash_delta"].sum())
    if abs(ledger_cash - float(led["cash_after"].iloc[-1])) > TOL:
        problems.append("ledger running balance does not equal the sum of its rows")
    if ledger_cash < -TOL:
        problems.append(f"cash is negative (${ledger_cash:,.2f})")

    t = trades.copy()
    for c in ("stake", "proceeds", "qty", "qty_open"):
        t[c] = pd.to_numeric(t[c], errors="coerce").fillna(0.0) if c in t else 0.0
    trade_cash = deposits - float(t["stake"].sum()) + float(t["proceeds"].sum())
    if abs(trade_cash - ledger_cash) > TOL:
        problems.append(f"cash differs: trade list says ${trade_cash:,.2f}, ledger says ${ledger_cash:,.2f}")

    ids = set(led["trade_id"]) - {""}
    for _, r in t.iterrows():
        trade = tid(r.get("id"))
        sub = led[led["trade_id"] == trade]
        if sub.empty:
            problems.append(f"trade {trade} has no ledger entries")
            continue
        shares = float(sub["share_delta"].sum())
        if abs(shares - float(r["qty_open"])) > max(1e-9, 1e-6 * max(float(r["qty"]), 1e-12)):
            problems.append(f"trade {trade}: ledger holds {shares:.6g} shares, trade list says {float(r['qty_open']):.6g}")
        spent = -float(sub.loc[sub["kind"] == "buy", "cash_delta"].sum())
        if abs(spent - float(r["stake"])) > TOL:
            problems.append(f"trade {trade}: bought for ${spent:,.2f} in the ledger but stake is ${float(r['stake']):,.2f}")
        got = float(sub.loc[sub["kind"] == "sell", "cash_delta"].sum())
        if abs(got - float(r["proceeds"])) > TOL:
            problems.append(f"trade {trade}: ledger sale proceeds ${got:,.2f} but trade list says ${float(r['proceeds']):,.2f}")
    for missing in ids - {tid(x) for x in t.get("id", [])}:
        problems.append(f"ledger mentions trade {missing} which is not in the trade list")

    eq = Path(equity_path) if equity_path else None
    if eq and eq.exists():
        e = pd.read_csv(eq)
        if len(e) and abs(float(e["cash"].iloc[-1]) - ledger_cash) > 0.05 + TOL:
            problems.append(f"the last equity record shows cash ${float(e['cash'].iloc[-1]):,.2f} but the ledger says ${ledger_cash:,.2f}")
    return {"ok": not problems, "problems": problems, "ledger_cash": ledger_cash, "trade_cash": trade_cash}
