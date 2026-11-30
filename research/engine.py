"""The backtest engine: replays daily bars one day at a time, like a real account would have lived them.

Each day, in this order:
  1. OPEN   orders decided at yesterday's close are filled at today's open (sells first, then buys with the cash
            that is really there). A BUY is good for that one morning only: with no open price (not listed yet,
            missing data) it expires and is logged; the strategy decides again from fresh data at the close.
            A SELL waits for the next real open (the position must not be forgotten).
  2. DAY    stop losses work like orders waiting at a broker: if today's low reaches the stop, the position is sold
            at the stop, or at the open if the stock opened below it (the worse price).
  3. CLOSE  the account is valued at the close, then the strategy decides, using ONLY data up to today's close.
Costs: Milton's own numbers (half-spread + slippage, each way), through trading/execution.py.
"""
import numpy as np
import pandas as pd

from trading import execution, settings

CFG = dict(settings.DEFAULTS)


def _sell(pos, price, date, i, reason, trades, fills):
    s = execution.sim_sell(pos["shares"], price, CFG)
    fills.append({"date": date, "symbol": pos["symbol"], "side": "sell", "fill": s["fill_price"], "shares": pos["shares"],
                  "reason": reason})
    trades.append({"symbol": pos["symbol"], "entry_date": pos["entry_date"], "entry_fill": pos["entry_fill"],
                   "exit_date": date, "exit_fill": s["fill_price"], "stake": pos["stake"], "proceeds": s["proceeds"],
                   "return_pct": (s["proceeds"] / pos["stake"] - 1) * 100, "reason": reason,
                   "days_held": i - pos["entry_i"]})            # trading days from the buy to the sell
    return s["proceeds"]


def run(p, strategy, start, cash=10000.0):
    """Run `strategy` on panel `p` ({"open","high","low","close"}: DataFrames, one column per symbol).
    The first decision is made at the close of day `start`. Returns equity, cash, invested share and trades."""
    idx = p["close"].index
    o, h, lo, c = (p[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    last_close = p["close"].ffill().to_numpy(dtype=float)
    col = {s: j for j, s in enumerate(p["close"].columns)}
    strategy.prepare(p)
    held, trades, fills, orders, expired = {}, [], [], [], []
    pend_sell, pend_buy = {}, []
    eq_out, cash_out, inv_out = [], [], []
    stop = getattr(strategy, "stop_pct", None)
    for i in range(len(idx)):
        # 1. OPEN: yesterday's decisions
        for sym, reason in list(pend_sell.items()):
            px = o[i, col[sym]]
            if sym not in held:
                del pend_sell[sym]
            elif not np.isnan(px):
                cash += _sell(held.pop(sym), px, idx[i], i, reason, trades, fills)
                del pend_sell[sym]
        for sym, weight, eq in pend_buy:
            px = o[i, col[sym]]
            if sym in held:
                continue
            if np.isnan(px):
                expired.append({"date": idx[i], "symbol": sym})      # good for one morning only
                continue
            dollars = min(weight * eq, cash)
            if dollars < 1.0:
                continue
            b = execution.sim_buy(dollars, px, CFG)
            cash -= dollars
            fills.append({"date": idx[i], "symbol": sym, "side": "buy", "fill": b["fill_price"], "shares": b["shares"],
                          "reason": ""})
            held[sym] = {"symbol": sym, "shares": b["shares"], "entry_fill": b["fill_price"], "stake": dollars,
                         "entry_date": idx[i], "entry_i": i,
                         "stop": b["fill_price"] * (1 - stop / 100) if stop else None}
        pend_buy = []
        # 2. DAY: stop losses
        for sym in list(held):
            pos = held[sym]
            j = col[sym]
            if pos["stop"] is not None and not np.isnan(lo[i, j]) and lo[i, j] <= pos["stop"]:
                fill = min(pos["stop"], o[i, j]) if not np.isnan(o[i, j]) else pos["stop"]
                cash += _sell(held.pop(sym), fill, idx[i], i, "stop loss", trades, fills)
                pend_sell.pop(sym, None)
        # 3. CLOSE: value the account, then decide
        invested = sum(pos["shares"] * last_close[i, col[s]] for s, pos in held.items())
        equity = cash + invested
        if i >= start:
            eq_out.append(equity)
            cash_out.append(cash)
            inv_out.append(invested / equity if equity else 0.0)
            if i < len(idx) - 1:
                sells, buys = strategy.decide(i, p, held, equity)
                orders += [{"decided": idx[i], "symbol": s, "side": "sell", "detail": r} for s, r in sells.items()]
                orders += [{"decided": idx[i], "symbol": s, "side": "buy", "detail": f"{w:.4f}"} for s, w in buys]
                pend_sell.update(sells)
                pend_buy = [(s, w, equity) for s, w in buys]
    out_idx = idx[start:]
    cols = ["symbol", "entry_date", "entry_fill", "exit_date", "exit_fill", "stake", "proceeds", "return_pct", "reason",
            "days_held"]
    return {"equity": pd.Series(eq_out, index=out_idx, name=strategy.name), "cash": pd.Series(cash_out, index=out_idx),
            "invested": pd.Series(inv_out, index=out_idx), "trades": pd.DataFrame(trades, columns=cols),
            "fills": pd.DataFrame(fills, columns=["date", "symbol", "side", "fill", "shares", "reason"]),
            "orders": pd.DataFrame(orders, columns=["decided", "symbol", "side", "detail"]),
            "expired": pd.DataFrame(expired, columns=["date", "symbol"]),
            "still_open": sorted(held)}


def buy_and_hold(p, symbols, start, cash=10000.0):
    """Split the money equally between `symbols` at the open after day `start`, pay the buying cost once, hold."""
    idx = p["close"].index
    first = start + 1
    have = [s for s in symbols if not np.isnan(p["open"][s].iloc[first])]
    shares = {s: execution.sim_buy(cash / len(have), p["open"][s].iloc[first], CFG)["shares"] for s in have}
    closes = p["close"][have].ffill()
    eq = sum(closes[s] * n for s, n in shares.items())
    out = eq.iloc[start:].copy()
    out.iloc[0] = cash                                   # before the first open, it is all still cash
    return out
