"""A long simulation: 12 market days of random (but repeatable) fake prices, Milton run hourly at :37 like on GitHub.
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
            for hh, mm in [(h, 37) for h in range(9, 16)]:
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
        self.assertEqual(len(eq), 12 * 7)


if __name__ == "__main__":
    unittest.main()


@unittest.skipIf(os.environ.get("MILTON_QUICK_TESTS") == "1", "long simulation: runs on every code change (tests.yml)")
class SprintDays(TraderTest):
    """6 market days of the new routine: scout -> 2-hour sprint (a check every 3 minutes) -> review.
    Checks the books after EVERY check, that nothing is held after a sprint, and that the review keeps learning."""

    def test_six_sprint_days(self):
        from trading import review, scout, sprint
        rng = np.random.default_rng(11)
        days = market_days(date(2026, 11, 30), 6)
        cfg = dict(settings.DEFAULTS, learn_min_days=3)
        price = {s: 40.0 + 10 * i for i, s in enumerate(list(UNI) + ["SPY"])}
        history = {s: [] for s in price}
        intraday = {s: [] for s in price}
        checks = 0
        for day in days:
            for s in price:
                closes = list(price[s] * np.cumprod(1 + rng.normal(0.0001, 0.0012, 390)))
                busy = rng.uniform(0.6, 1.8)                     # some days a stock trades much more than usual
                vols = list(rng.uniform(1500, 6000, 390) * busy)
                intraday[s] = (intraday[s] + [minute_bars(day, [round(c, 4) for c in closes], volume=vols)])[-5:]
                history[s].append((day, closes[-1], sum(vols)))
                price[s] = closes[-1]
            daily = {s: pd.DataFrame({"open": [c for _, c, _ in history[s]], "high": [c for _, c, _ in history[s]],
                                      "low": [c for _, c, _ in history[s]], "close": [c for _, c, _ in history[s]],
                                      "volume": [v for _, _, v in history[s]]},
                                     index=pd.DatetimeIndex([pd.Timestamp(d) for d, _, _ in history[s]])) for s in price}
            mk = FakeMarket({s: pd.concat(intraday[s]) for s in price}, daily)
            et = lambda hh, mm: datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)
            plan = scout.run(et(8, 40), news_getter=None, universe=UNI, cfg=cfg, environ={})
            start, end = sprint.bounds(plan["window"], day, cfg)
            clock_now = [et(9, 5)]

            def run(at, flatten=False):
                nonlocal checks
                paper_trader.run(at, fetch=mk, confirm=FakeConfirm(), universe=UNI, cfg=cfg, window=(start, end),
                                 flatten=flatten, observe=False)
                self.check_books()
                checks += 1
                clock_now[0] += timedelta(seconds=15)

            sprint.run_sprint(start, end, now=lambda: clock_now[0],
                              sleep=lambda s: clock_now.__setitem__(0, clock_now[0] + timedelta(seconds=s)),
                              run=run, save=lambda: None, every_min=3, save_every_min=30)
            t = self.trades()
            if len(t):
                self.assertFalse((t["status"] == "open").any(), f"position still open after the sprint on {day}")
            review.run(et(16, 20), fetch=mk, universe=UNI, cfg=cfg)
        self.assertGreaterEqual(checks, 6 * 40)
        obs = pd.concat(pd.read_csv(p) for p in Path("data/observations").glob("*.csv"))
        self.assertEqual(set(obs["kind"]), {"replay"})
        self.assertTrue((obs["status"] == "done").all())
        stats = sprint.window_stats(obs)
        self.assertTrue(all(stats[w]["days"] >= 3 for w in sprint.WINDOWS), stats)
        self.assertEqual(len(pd.read_csv("data/reviews.csv")), 6)
        self.assertGreater(len(self.trades()), 0, "Milton never traded in 6 sprints")
