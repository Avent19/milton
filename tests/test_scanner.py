"""Tests for the scanner (turning 1-minute bars into the watchlist) and for parsing yfinance's download format."""
import unittest
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from datafeeds import market_data
from tests.fakes import daily_bars, minute_bars
from trading import scanner, settings

ET = ZoneInfo("America/New_York")
DAY = date(2026, 11, 25)
CFG = dict(settings.DEFAULTS)


def at(hh, mm):
    return datetime(2026, 11, 25, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def rising(n=60, start=100.0, step=0.05):
    return [round(start + i * step, 4) for i in range(n)]


class Features(unittest.TestCase):
    def test_basic_numbers(self):
        bars = minute_bars(DAY, rising(60), volume=2000.0)          # 60 minutes, steadily up from 100 to 102.95
        f = scanner.features(bars, daily_bars(DAY, close=100.0, volume=390000.0), at(10, 30), "Tech")
        self.assertAlmostEqual(f["price"], 102.95)
        self.assertAlmostEqual(f["day_pct"], 2.95, places=4)
        self.assertAlmostEqual(f["gap_pct"], 0.0)
        # 60 minutes of 2000 shares = 120,000; a normal day is 390,000, of which 60/390 would be done by now = 60,000.
        self.assertAlmostEqual(f["rvol"], 2.0, places=2)
        self.assertAlmostEqual(f["range_pos"], 1.0)
        self.assertGreater(f["mom_30"], 0)
        self.assertTrue(f["above_vwap"])
        # The newest bar starts at 10:29. Its last trade happened somewhere between 10:29 and now (10:30), so the
        # honest, cautious age is measured from the bar's START: 60 s. Never a time in the future.
        self.assertAlmostEqual(f["quote_age_s"], 60.0)
        self.assertLessEqual(f["quote_time"], at(10, 30))
        self.assertEqual(f["minutes_open"], 60)

    def test_a_still_forming_bar_is_never_called_zero_seconds_old(self):
        bars = minute_bars(DAY, rising(61), volume=2000.0)          # the 10:30 bar has only just started
        f = scanner.features(bars, daily_bars(DAY), at(10, 30) + timedelta(seconds=37), "Tech")
        self.assertAlmostEqual(f["quote_age_s"], 37.0)

    def test_only_todays_regular_session_bars_count(self):
        y = minute_bars(date(2026, 11, 24), [50.0] * 30, volume=99999.0)
        pre = minute_bars(DAY, [80.0] * 30, start="08:00", volume=99999.0)
        today = minute_bars(DAY, rising(60), volume=2000.0)
        f = scanner.features(pd.concat([y, pre, today]), daily_bars(DAY), at(10, 30), "Tech")
        self.assertAlmostEqual(f["open"], 100.0)
        self.assertAlmostEqual(f["rvol"], 2.0, places=2)

    def test_no_bars_today_is_none(self):
        self.assertIsNone(scanner.features(minute_bars(date(2026, 11, 24), [50.0] * 5), daily_bars(DAY), at(10, 30), "Tech"))
        self.assertIsNone(scanner.features(None, daily_bars(DAY), at(10, 30), "Tech"))


class Buckets(unittest.TestCase):
    def feat(self, **kw):
        base = dict(price=50.0, day_pct=1.0, gap_pct=0.0, rvol=1.5, range_pos=0.8, mom_30=0.3, above_vwap=True,
                    range_pct=2.0, avg_dollar_volume=1e9, quote_age_s=10.0, minutes_open=90)
        base.update(kw)
        return base

    def test_strong_setup(self):
        self.assertEqual(scanner.bucket(self.feat(), CFG)[0], "STRONGER")

    def test_cheap_thin_or_wild_stocks_are_avoid(self):
        self.assertEqual(scanner.bucket(self.feat(price=3.0), CFG)[0], "AVOID")
        self.assertEqual(scanner.bucket(self.feat(avg_dollar_volume=1e6), CFG)[0], "AVOID")
        self.assertEqual(scanner.bucket(self.feat(day_pct=-12.0), CFG)[0], "AVOID")

    def test_stale_prices_are_avoid(self):
        b, why = scanner.bucket(self.feat(quote_age_s=900.0), CFG)
        self.assertEqual(b, "AVOID")
        self.assertIn("old", why)

    def test_big_movers_are_volatile(self):
        self.assertEqual(scanner.bucket(self.feat(day_pct=5.0), CFG)[0], "VOLATILE")
        self.assertEqual(scanner.bucket(self.feat(range_pct=6.0), CFG)[0], "VOLATILE")

    def test_anything_else_is_weak(self):
        self.assertEqual(scanner.bucket(self.feat(above_vwap=False), CFG)[0], "WEAK")
        self.assertEqual(scanner.bucket(self.feat(rvol=0.9), CFG)[0], "WEAK")

    def test_score_is_0_to_100_and_rewards_strength(self):
        weak = scanner.score(self.feat(day_pct=-2.0, rvol=0.7, range_pos=0.1, mom_30=-0.5))
        strong = scanner.score(self.feat(day_pct=2.5, rvol=2.5, range_pos=0.95, mom_30=0.6))
        self.assertLess(weak, strong)
        for s in (weak, strong, scanner.score(self.feat(day_pct=99, rvol=99, mom_30=99)),
                  scanner.score(self.feat(day_pct=-99, rvol=0, range_pos=0, mom_30=-99))):
            self.assertTrue(0 <= s <= 100)


class Scan(unittest.TestCase):
    def test_scan_makes_one_row_per_stock_and_factor_flags(self):
        md = {"bars": {"AAA": minute_bars(DAY, rising(60), volume=2000.0),
                       "SPY": minute_bars(DAY, rising(60, 600.0, 0.1), volume=5000.0)},
              "daily": {"AAA": daily_bars(DAY), "SPY": daily_bars(DAY, close=600.0)}}
        rows = scanner.scan(md, at(10, 30), CFG, universe={"AAA": ("Aaa Inc", "Tech"), "BBB": ("Bbb Inc", "Tech")})
        by = {r["symbol"]: r for r in rows}
        self.assertEqual(set(by), {"AAA", "BBB"})
        self.assertEqual(by["BBB"]["bucket"], "AVOID")                        # no data: never guessed
        self.assertEqual(by["AAA"]["bucket"], "STRONGER")
        flags = by["AAA"]["flags"]
        self.assertTrue(flags["spy_up"])
        self.assertTrue(flags["first_hour"] is False)                         # 60 minutes in: no longer the first hour
        self.assertTrue(flags["high_volume"])
        self.assertEqual(set(flags), set(scanner.FACTORS))


class News(unittest.TestCase):
    def test_in_news_flag_comes_from_the_scouts_counts(self):
        md = {"bars": {"AAA": minute_bars(DAY, rising(60), volume=2000.0), "BBB": minute_bars(DAY, rising(60), volume=2000.0)},
              "daily": {"AAA": daily_bars(DAY), "BBB": daily_bars(DAY)}}
        rows = scanner.scan(md, at(10, 30), CFG, universe={"AAA": ("A", "Tech"), "BBB": ("B", "Tech")}, news={"AAA": 2})
        by = {r["symbol"]: r["flags"]["in_news"] for r in rows}
        self.assertEqual(by, {"AAA": True, "BBB": False})


class NewsLabels(unittest.TestCase):
    def test_plan_news_with_tone_and_urgency_becomes_four_factors(self):
        md = {"bars": {s: minute_bars(DAY, rising(60), volume=2000.0) for s in ("AAA", "BBB", "CCC")},
              "daily": {s: daily_bars(DAY) for s in ("AAA", "BBB", "CCC")}}
        news = {"AAA": {"count": 2, "tone": 2, "urgent": 1}, "BBB": {"count": 1, "tone": -1, "urgent": 0},
                "CCC": {"count": 0, "tone": 0, "urgent": 0}}
        rows = scanner.scan(md, at(10, 30), CFG, universe={s: (s, "Tech") for s in ("AAA", "BBB", "CCC")}, news=news)
        f = {r["symbol"]: r["flags"] for r in rows}
        pick = lambda s: (f[s]["in_news"], f[s]["news_positive"], f[s]["news_negative"], f[s]["news_urgent"])
        self.assertEqual(pick("AAA"), (True, True, False, True))
        self.assertEqual(pick("BBB"), (True, False, True, False))
        self.assertEqual(pick("CCC"), (False, False, False, False))


class ParseYfinance(unittest.TestCase):
    def test_multi_ticker_frame_is_split_per_symbol_and_converted_to_utc(self):
        idx = pd.DatetimeIndex([datetime(2026, 11, 25, 9, 30, tzinfo=ET), datetime(2026, 11, 25, 9, 31, tzinfo=ET)])
        cols = pd.MultiIndex.from_product([["AAA", "BBB"], ["Open", "High", "Low", "Close", "Adj Close", "Volume"]])
        df = pd.DataFrame(np.arange(24, dtype=float).reshape(2, 12), index=idx, columns=cols)
        df[("BBB", "Close")] = np.nan                                         # a symbol with no data
        out = market_data.split_download(df, ["AAA", "BBB"])
        self.assertEqual(set(out), {"AAA"})
        self.assertEqual(list(out["AAA"].columns), ["open", "high", "low", "close", "volume"])
        self.assertEqual(str(out["AAA"].index.tz), "UTC")
        self.assertEqual(out["AAA"]["close"].iloc[0], 3.0)

    def test_empty_download(self):
        self.assertEqual(market_data.split_download(pd.DataFrame(), ["AAA"]), {})

    def test_the_universe_has_sectors_and_spy_is_context(self):
        self.assertGreaterEqual(len(market_data.UNIVERSE), 20)
        self.assertNotIn("SPY", market_data.UNIVERSE)
        for name, sector in market_data.UNIVERSE.values():
            self.assertTrue(name and sector)


if __name__ == "__main__":
    unittest.main()
