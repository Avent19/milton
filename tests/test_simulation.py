"""A long simulation: 12 market days of random (but repeatable) fake prices, Milton run every 30 minutes like on GitHub.
Checks after EVERY run: cash never negative, ledger == trade list, equity - start == realized + unrealized.
Checks after every day: nothing is held overnight. At the end: the practice -> learning switch happened."""
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from datafeeds import market_calendar as cal
from tests.fakes import FakeConfirm, FakeMarket, minute_bars
from tests.test_paper_trader import TraderTest
from trading import paper_trader, settings

ET = ZoneInfo("America/New_York")
UNI = {f"S{i}": (f"Stock {i}", ["Tech", "Health", "Energy"][i % 3]) for i in range(6)}


def market_days(start, n):
    out, d = [], start
    while len(out) < n:
        if cal.session(d):
            out.append(d)
        d += timedelta(days=1)
    return out


@unittest.skipIf(os.environ.get("MILTON_QUICK_TESTS") == "1",
                 "long simulation: runs on every code change (tests.yml), not on every scheduled run, to save free minutes")
class LongRun(TraderTest):
    def test_twelve_days(self):
        rng = np.random.default_rng(7)
        days = market_days(date(2026, 11, 2), 12)
        cfg = dict(settings.DEFAULTS, practice_goal=6, learn_min_days=3, max_observations_per_run=6)
        price = {s: 40.0 + 10 * i for i, s in enumerate(list(UNI) + ["SPY"])}
        history = {s: [] for s in price}                     # (day, close, volume) for daily bars
        intraday = {s: [] for s in price}
        for day in days:
            for s in price:
                n = 390
                rets = rng.normal(0.0002 if s != "S5" else -0.0003, 0.0012, n)
                closes = list(price[s] * np.cumprod(1 + rets))
                vols = list(rng.uniform(500, 4000, n))
                intraday[s].append(minute_bars(day, [round(c, 4) for c in closes], volume=vols))
                intraday[s] = intraday[s][-5:]
                history[s].append((day, closes[-1], sum(vols)))
                price[s] = closes[-1]
            for hh, mm in [(9, 37)] + [(h, m) for h in range(10, 16) for m in (7, 37)]:
                now = datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)
                bars = {s: pd.concat(intraday[s]) for s in price}
                daily = {s: pd.DataFrame({"open": [c for _, c, _ in history[s]], "high": [c for _, c, _ in history[s]],
                                          "low": [c for _, c, _ in history[s]], "close": [c for _, c, _ in history[s]],
                                          "volume": [v for _, _, v in history[s]]},
                                         index=pd.DatetimeIndex([pd.Timestamp(d) for d, _, _ in history[s]]))
                         for s in price}
                # daily history must not include today's close (it is not known yet): the scanner filters it out
                paper_trader.run(now, fetch=FakeMarket(bars, daily), confirm=FakeConfirm(), universe=UNI, cfg=cfg)
                self.check_books()
            t = self.trades()
            if len(t):
                self.assertFalse((t["status"] == "open").any(), f"position held overnight after {day}")
        t = self.trades()
        closed = t[t["status"] == "closed"]
        self.assertGreaterEqual(len(closed), cfg["practice_goal"], "not enough trades to test the switch")
        self.assertIn("learning", set(t["mode"]))
        self.assertIn("practice", set(t["mode"]))
        self.assertTrue(closed["lesson"].astype(str).str.len().gt(20).all())
        obs = pd.concat(pd.read_csv(p) for p in Path("data/observations").glob("*.csv"))
        self.assertGreater((obs["status"] == "done").sum(), 50)
        eq = pd.read_csv("data/equity_log.csv")
        self.assertEqual(len(eq), 12 * 13)


if __name__ == "__main__":
    unittest.main()
