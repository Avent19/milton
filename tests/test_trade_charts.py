"""Tests for the per-trade candlestick charts: the data files the runner writes (data/trades/trade_<id>.json) and the
Results page that opens them. Fake bars only; no network."""
import hashlib
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

import build_site
import sample_data
from datafeeds import market_data
from tests.fakes import FakeConfirm, minute_bars
from tests.test_paper_trader import UNI, market, path_from
from trading import charts, paper_trader, review, settings

ET = ZoneInfo("America/New_York")
DAY = date(2026, 11, 25)
CFG = dict(settings.DEFAULTS)


def at(hh, mm, day=DAY):
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def utc(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def trade(**kw):
    t = {"id": 7, "symbol": "AAA", "sector": "Tech", "status": "closed", "mode": "practice", "plan_key": "balanced",
         "plan": "Balanced", "tp": 2.0, "sl": 1.0, "limit_min": 120.0, "why_plan": "practice: trying every exit plan",
         "opened_at": utc(at(10, 30)), "quote": 100.0, "quote_source2": "finnhub", "quote2": 100.05, "entry_fill": 100.15,
         "qty": 0.2496, "qty_open": 0.0, "stake": 25.0, "flags": json.dumps({"strong": True, "in_news": False}),
         "closed_at": utc(at(11, 0)), "exit_level": 102.153, "exit_fill": 102.05, "proceeds": 25.47, "reason": "take profit",
         "return_pct": 1.88, "held_min": 30}
    t.update(kw)
    return pd.Series(t)


BARS = minute_bars(DAY, [100.0 + i * 0.01 for i in range(240)], volume=1500.0)        # 09:30 to 13:29


class TheFile(unittest.TestCase):
    def test_a_closed_trade_has_everything_the_chart_needs(self):
        c = charts.trade_chart(trade(), BARS, at(16, 0))
        self.assertEqual((c["id"], c["symbol"], c["status"], c["timeframe"]), (7, "AAA", "closed", "1m"))
        self.assertEqual(c["timeframe"], market_data.BAR_INTERVAL)            # the same bars Milton's logic uses
        self.assertEqual(c["entry"], {"time": utc(at(10, 30)), "price": 100.15, "quote": 100.0,
                                      "confirmed_by": "finnhub", "confirm_price": 100.05})
        self.assertEqual((c["exit"]["time"], c["exit"]["price"], c["exit"]["reason"]), (utc(at(11, 0)), 102.05, "take profit"))
        self.assertAlmostEqual(c["stop"], 100.15 * 0.99)                     # the levels simulate_exit really used
        self.assertAlmostEqual(c["target"], 100.15 * 1.02)
        self.assertEqual(c["trailing_stops"], [])                            # Milton has no trailing stops
        self.assertEqual(c["size"], {"stake_usd": 25.0, "shares": 0.2496})
        self.assertAlmostEqual(c["pnl"]["usd"], 0.47)
        self.assertAlmostEqual(c["pnl"]["pct"], 1.88)
        self.assertEqual(c["signal"]["plan"], "Balanced")
        self.assertTrue(c["signal"]["flags"]["strong"])

    def test_candles_run_from_30_minutes_before_the_entry_to_5_minutes_after_the_exit(self):
        c = charts.trade_chart(trade(), BARS, at(16, 0))
        first, last = c["candles"][0], c["candles"][-1]
        self.assertEqual(first["t"], int(at(10, 0).timestamp()))
        self.assertEqual(last["t"], int(at(11, 5).timestamp()))
        self.assertEqual(set(first), {"t", "o", "h", "l", "c", "v"})
        self.assertEqual(len(c["candles"]), 66)

    def test_an_open_trade_runs_to_the_latest_bar_and_shows_unrealized_pnl(self):
        t = trade(status="open", closed_at=None, exit_fill=None, exit_level=None, proceeds=0.0, reason=None,
                  return_pct=None, qty_open=0.2496)
        c = charts.trade_chart(t, BARS, at(11, 20))
        self.assertIsNone(c["exit"])
        self.assertEqual(c["candles"][-1]["t"], int(at(11, 19).timestamp()))        # nothing from the future
        last = c["candles"][-1]["c"]
        self.assertAlmostEqual(c["pnl"]["usd"], 0.2496 * last - 25.0)
        self.assertEqual(c["pnl"]["kind"], "unrealized")

    def test_no_bars_for_the_trade_means_no_file(self):
        self.assertIsNone(charts.trade_chart(trade(), BARS.iloc[0:0], at(16, 0)))
        self.assertIsNone(charts.trade_chart(trade(), None, at(16, 0)))


class Writing(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()

    def test_closed_files_are_written_once_open_files_are_refreshed(self):
        trades = pd.DataFrame([trade(), trade(id=8, status="open", closed_at=None, exit_fill=None, reason=None,
                                             return_pct=None, qty_open=0.2496)])
        self.assertEqual(sorted(charts.write_all(trades, {"AAA": BARS}, at(11, 20))), [7, 8])
        self.assertEqual(charts.write_all(trades, {"AAA": BARS}, at(11, 23)), [8])          # the closed one is final
        self.assertTrue(Path("data/trades/trade_7.json").exists())

    def test_a_trade_closed_moments_ago_is_completed_later_with_the_minutes_after_the_exit(self):
        trades = pd.DataFrame([trade()])                                       # closed at 11:00
        self.assertEqual(charts.write_all(trades, {"AAA": BARS}, at(11, 0)), [7])   # written at the exit itself
        first = json.loads(Path("data/trades/trade_7.json").read_text())
        self.assertFalse(first["complete"])
        self.assertEqual(charts.write_all(trades, {"AAA": BARS}, at(16, 30)), [7])  # e.g. the evening review
        done = json.loads(Path("data/trades/trade_7.json").read_text())
        self.assertTrue(done["complete"])
        self.assertEqual(done["candles"][-1]["t"], int(at(11, 5).timestamp()))
        self.assertEqual(charts.write_all(trades, {"AAA": BARS}, at(16, 40)), [])   # final from now on

    def test_the_paper_trader_writes_a_chart_file_for_every_trade(self):
        paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm(), universe=UNI)
        c = json.loads(Path("data/trades/trade_1.json").read_text())
        self.assertEqual((c["symbol"], c["status"]), ("AAA", "open"))
        jump = path_from(100.0, "10:30") + [106.0] * 30
        paper_trader.run(at(11, 0), fetch=market(aaa=jump), confirm=FakeConfirm(), universe=UNI)
        c = json.loads(Path("data/trades/trade_1.json").read_text())
        self.assertEqual((c["status"], c["exit"]["reason"]), ("closed", "take profit"))

    def test_the_review_fills_in_charts_for_older_trades(self):
        trades = pd.DataFrame([trade()])
        trades.to_csv("data/milton_trades.csv", index=False)
        daily = {s: None for s in ("AAA", "SPY")}
        from tests.fakes import FakeMarket, daily_bars
        mk = FakeMarket({"AAA": BARS, "SPY": minute_bars(DAY, [600.0] * 240, volume=9000.0)},
                        {"AAA": daily_bars(DAY), "SPY": daily_bars(DAY, 600.0)})
        review.run(at(16, 30), fetch=mk, universe={"AAA": ("Aaa", "Tech")}, cfg=CFG)
        self.assertTrue(Path("data/trades/trade_7.json").exists())


class TheWebsite(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        build_site.d = sample_data
        os.chdir(self._old)
        self._tmp.cleanup()

    def build(self):
        paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm(), universe=UNI)
        build_site.build(out=Path("site"), data_dir=Path("data"), now=at(10, 31))
        return Path("site/results.html").read_text()

    def test_trade_rows_open_a_chart_and_the_files_are_published(self):
        page = self.build()
        self.assertIn('data-trade="1"', page)
        self.assertTrue(Path("site/data/trades/trade_1.json").exists())
        self.assertIn('id="tchart"', page)
        for src in ("/assets/lightweight-charts.standalone.production.js", "/assets/trades.js"):
            self.assertIn(f'src="{src}"', page)
            self.assertTrue(Path("site" + src).exists(), src)
        self.assertTrue(Path("site/assets/LICENSE-lightweight-charts.txt").exists())

    def test_the_chart_says_it_can_be_up_to_15_minutes_behind(self):
        page = self.build()
        self.assertIn('id="tchart-delay"', page)
        self.assertIn("Delayed up to 15 min", page)
        js = Path("site/assets/trades.js").read_text()
        self.assertIn("Data as of", js)
        self.assertIn("up to 15 minutes behind", js)

    def test_every_table_links_the_same_trade(self):
        page = self.build()
        self.assertGreaterEqual(page.count('data-trade="1"'), 2)          # open positions + trade history (the buy)

    def test_security_policy_allows_only_our_own_files(self):
        self.build()
        headers = Path("site/_headers").read_text()
        self.assertIn("script-src 'self' 'sha256-", headers)
        self.assertIn("connect-src 'self'", headers)
        self.assertIn("default-src 'none'", headers)
        for page in Path("site").glob("*.html"):
            self.assertNotRegex(page.read_text(), r'<script[^>]+src="https?://', page.name)

    def test_the_bundled_library_is_exactly_the_reviewed_file(self):
        lib = Path(build_site.__file__).resolve().parent / "site_kit" / "vendor" / "lightweight-charts.standalone.production.js"
        self.assertEqual(hashlib.sha256(lib.read_bytes()).hexdigest(), build_site.CHART_LIB_SHA256)

    def test_the_sample_site_has_no_chart_links(self):
        build_site.build(out=Path("site"), data_dir=Path("data"), now=at(10, 31))
        self.assertNotIn("data-trade=", Path("site/results.html").read_text())


if __name__ == "__main__":
    unittest.main()
