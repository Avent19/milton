"""The strategies being tested. Every indicator is computed only from past and current closes (rolling averages,
past returns): nothing looks forward. The no-look-ahead tests scramble future prices to prove it.

A  DipBuyer  ("buying the dip")    stock above its 200-day average and RSI(2) below 15 -> buy at the next open.
                                    Sell after a close above the 5-day average, after 10 trading days, or at an 8% stop.
                                    Up to 10 positions of 10% each.
B  Momentum  ("riding the winners") at each month's last close, rank the stocks by 6-month return and hold the top 5
                                    (20% each), only while SPY is above its 200-day average; otherwise all cash.
                                    Only the changes are traded.
"""
import numpy as np
import pandas as pd

MARKET = "SPY"


class Strategy:
    name = "strategy"
    stop_pct = None

    def prepare(self, p):
        """Pre-compute indicators from the whole history at once (fast). Only backward-looking operations allowed."""

    def decide(self, i, p, held, equity):
        """At the close of day i: returns ({symbol: reason} to sell, [(symbol, share of equity)] to buy)."""
        return {}, []


def rsi(close, n=2):
    """Wilder's RSI: 0-100, low = the price fell hard over the last few days."""
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    out = 100 - 100 / (1 + up / down)
    return out.where(down != 0, 100.0)


def tradable(p):
    return [s for s in p["close"].columns if s != MARKET]


class DipBuyer(Strategy):
    name = "A: Buying the dip"

    def __init__(self, rsi_below=15.0, max_hold=10, stop_pct=8.0, slots=10, weight=0.10):
        self.rsi_below, self.max_hold, self.stop_pct, self.slots, self.weight = rsi_below, max_hold, stop_pct, slots, weight

    def prepare(self, p):
        c = p["close"][tradable(p)]
        self.c = c.to_numpy(dtype=float)
        self.ma200 = c.rolling(200).mean().to_numpy()
        self.ma5 = c.rolling(5).mean().to_numpy()
        self.rsi = rsi(c).to_numpy()
        self.syms = list(c.columns)

    def decide(self, i, p, held, equity):
        sells = {}
        for s, pos in held.items():
            j = self.syms.index(s)
            if self.c[i, j] > self.ma5[i, j]:
                sells[s] = "bounced above the 5-day average"
            elif (i + 1) - pos["entry_i"] >= self.max_hold:
                sells[s] = f"held {self.max_hold} trading days"
        room = self.slots - (len(held) - len(sells))
        cands = [(self.rsi[i, j], s) for j, s in enumerate(self.syms)
                 if s not in held and not np.isnan(self.ma200[i, j]) and not np.isnan(self.rsi[i, j])
                 and self.c[i, j] > self.ma200[i, j] and self.rsi[i, j] < self.rsi_below]
        cands.sort()
        return sells, [(s, self.weight) for _, s in cands[:max(0, room)]]


class Momentum(Strategy):
    name = "B: Riding the winners"

    def __init__(self, lookback=126, top=5, weight=0.20):
        self.lookback, self.top, self.weight = lookback, top, weight

    def prepare(self, p):
        c = p["close"][tradable(p)]
        self.syms = list(c.columns)
        self.ret = (c / c.shift(self.lookback) - 1).to_numpy()
        spy = p["close"][MARKET]
        self.spy_ok = (spy > spy.rolling(200).mean()).to_numpy()
        self.months = p["close"].index.to_period("M")

    def decide(self, i, p, held, equity):
        if self.months[i + 1] == self.months[i]:            # only at the month's last close (the calendar is known)
            return {}, []
        if not self.spy_ok[i]:
            return {s: "market below its 200-day average" for s in held}, []
        ranked = sorted(((self.ret[i, j], s) for j, s in enumerate(self.syms) if not np.isnan(self.ret[i, j])), reverse=True)
        top = [s for _, s in ranked[: self.top]]
        sells = {s: f"dropped out of the top {self.top}" for s in held if s not in top}
        return sells, [(s, self.weight) for s in top if s not in held]
