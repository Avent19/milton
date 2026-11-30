"""Fake market data for tests: no network, no keys, fully predictable."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

ET = ZoneInfo("America/New_York")


def minute_bars(day, closes, start="09:30", volume=1000.0, highs=None, lows=None, opens=None):
    """1-minute bars starting at `start` ET on `day` (a date). `closes` is a list of prices, one per minute.
    By default each bar's open is the previous close and high/low hug the bar."""
    h, m = (int(x) for x in start.split(":"))
    t0 = datetime(day.year, day.month, day.day, h, m, tzinfo=ET)
    idx = [(t0 + timedelta(minutes=i)).astimezone(timezone.utc) for i in range(len(closes))]
    opens = opens or [closes[0]] + list(closes[:-1])
    highs = highs or [max(o, c) for o, c in zip(opens, closes)]
    lows = lows or [min(o, c) for o, c in zip(opens, closes)]
    vols = volume if isinstance(volume, list) else [volume] * len(closes)
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes, "volume": vols},
                        index=pd.DatetimeIndex(idx, name="ts"))


def daily_bars(end_day, close=100.0, volume=390000.0, days=20):
    """`days` daily bars ending the market day BEFORE `end_day`, all with the same close and volume."""
    idx, d = [], end_day
    while len(idx) < days:
        d = d - timedelta(days=1)
        if d.weekday() < 5:
            idx.append(pd.Timestamp(d))
    idx.reverse()
    n = len(idx)
    return pd.DataFrame({"open": [close] * n, "high": [close] * n, "low": [close] * n, "close": [close] * n,
                         "volume": [volume] * n}, index=pd.DatetimeIndex(idx))


class FakeMarket:
    """Stands in for datafeeds.market_data.fetch: returns whatever bars a test put in."""
    def __init__(self, bars=None, daily=None, fail=False):
        self.bars, self.daily, self.fail, self.calls = bars or {}, daily or {}, fail, 0

    def __call__(self, symbols, now):
        self.calls += 1
        if self.fail:
            raise ConnectionError("fake outage")
        return {"bars": {s: b for s, b in self.bars.items() if s in symbols},
                "daily": {s: b for s, b in self.daily.items() if s in symbols}}


class FakeConfirm:
    """Stands in for the second price source. `prices` maps symbol -> price (or an Exception to raise).
    Returns (source, price, age_in_seconds); `age` is how old the second source's price is (None = no timestamp)."""
    def __init__(self, prices=None, default_gap=0.0, age=5.0):
        self.prices, self.default_gap, self.age, self.calls = prices or {}, default_gap, age, []

    def __call__(self, symbol, price):
        self.calls.append(symbol)
        p = self.prices.get(symbol)
        if isinstance(p, Exception):
            raise p
        return ("fake", p if p is not None else price * (1 + self.default_gap / 100), self.age)
