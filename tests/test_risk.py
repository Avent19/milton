"""Tests for trading/risk.py (stocks version): bet sizing caps and the circuit breaker.
Every test runs in an empty temp folder, so no real data file is ever touched."""
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from trading import risk, settings


def open_df(rows):
    return pd.DataFrame(rows, columns=["symbol", "sector", "stake", "qty", "qty_open"])


class InTempDir(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()
        self.cfg = dict(settings.DEFAULTS)

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()


class SizingBase(InTempDir):
    def test_base_is_the_fixed_capital_not_equity(self):
        self.assertEqual(risk.sizing_base(self.cfg, 900.0, 0.0, True), 500.0)

    def test_base_shrinks_with_verified_equity(self):
        self.assertEqual(risk.sizing_base(self.cfg, 420.0, -80.0, True), 420.0)

    def test_no_verified_books_means_no_bets(self):
        self.assertEqual(risk.sizing_base(self.cfg, 500.0, 0.0, False), 0.0)
        self.assertEqual(risk.sizing_base(self.cfg, None, 0.0, True), 0.0)


class AllowedSize(InTempDir):
    def test_dollar_cap_per_trade(self):
        size, why = risk.allowed_size(100.0, "AAPL", "Tech", open_df([]), 500.0, 0.0, 500.0, self.cfg)
        self.assertEqual((size, why), (25.0, "dollar cap per trade"))

    def test_a_small_bet_is_untouched(self):
        self.assertEqual(risk.allowed_size(10.0, "AAPL", "Tech", open_df([]), 500.0, 0.0, 500.0, self.cfg), (10.0, ""))

    def test_single_stock_limit_counts_what_is_already_held(self):
        held = open_df([("AAPL", "Tech", 25.0, 1.0, 1.0)])
        size, why = risk.allowed_size(25.0, "aapl", "Tech", held, 500.0, 0.0, 500.0, self.cfg)
        self.assertAlmostEqual(size, 15.0)                       # $40 per stock minus $25 held
        self.assertEqual(why, "single stock limit")

    def test_sector_limit(self):
        held = open_df([(s, "Tech", 25.0, 1.0, 1.0) for s in ("A", "B", "C", "D", "E", "F", "G")])   # $175 in Tech
        size, why = risk.allowed_size(25.0, "H", "Tech", held, 500.0, 0.0, 500.0, self.cfg)
        self.assertAlmostEqual(size, 25.0)                       # 40% of $500 = $200, so $25 still fits
        held = open_df([(s, "Tech", 25.0, 1.0, 1.0) for s in "ABCDEFGH"])                        # $200 in Tech
        size, why = risk.allowed_size(25.0, "I", "Tech", held, 500.0, 0.0, 500.0, self.cfg)
        self.assertEqual((size, why), (0.0, "same-sector limit"))

    def test_total_exposure_limit(self):
        held = open_df([(f"S{i}", f"Sec{i}", 25.0, 1.0, 1.0) for i in range(12)])               # $300 = 60%
        size, why = risk.allowed_size(25.0, "NEW", "Other", held, 500.0, 0.0, 500.0, self.cfg)
        self.assertEqual((size, why), (0.0, "total exposure limit"))

    def test_cash_reserve(self):
        size, why = risk.allowed_size(25.0, "AAPL", "Tech", open_df([]), 30.0, 10.0, 500.0, self.cfg)
        self.assertEqual((size, why), (20.0, "cash reserve"))

    def test_partly_sold_position_counts_only_what_is_left(self):
        held = open_df([("AAPL", "Tech", 40.0, 2.0, 1.0)])      # half sold: $20 at cost still held
        size, _ = risk.allowed_size(25.0, "AAPL", "Tech", held, 500.0, 0.0, 500.0, self.cfg)
        self.assertAlmostEqual(size, 20.0)

    def test_never_negative(self):
        size, _ = risk.allowed_size(25.0, "AAPL", "Tech", open_df([]), 0.0, 50.0, 500.0, self.cfg)
        self.assertEqual(size, 0.0)


def eq_log(rows):
    return pd.DataFrame(rows, columns=["ts", "equity"])


class Breaker(InTempDir):
    NOW = datetime(2026, 11, 25, 16, 0, tzinfo=timezone.utc)      # 11:00 ET

    def test_all_clear(self):
        log = eq_log([("2026-11-25 14:40:00", 500.0)])
        self.assertEqual(risk.check_breaker(self.cfg, 499.0, log, True, 500.0, now=self.NOW), (False, ""))

    def test_daily_loss_limit_is_not_latched(self):
        log = eq_log([("2026-11-25 14:40:00", 500.0)])
        halted, why = risk.check_breaker(self.cfg, 484.0, log, True, 500.0, now=self.NOW)    # down $16 > 3% of $500
        self.assertTrue(halted)
        self.assertIn("daily loss limit", why)
        self.assertFalse(Path("data/circuit_breaker.json").exists())

    def test_daily_loss_uses_the_market_date_not_utc(self):
        # 01:00 UTC on the 26th is still the evening of the 25th in New York: yesterday's rows are "today".
        late = datetime(2026, 11, 26, 1, 0, tzinfo=timezone.utc)
        log = eq_log([("2026-11-25 14:40:00", 500.0), ("2026-11-25 20:30:00", 499.0)])
        halted, why = risk.check_breaker(self.cfg, 484.0, log, True, 500.0, now=late)
        self.assertTrue(halted)
        self.assertIn("daily loss limit", why)

    def test_drawdown_latches(self):
        log = eq_log([("2026-11-20 15:00:00", 500.0), ("2026-11-24 15:00:00", 430.0)])
        halted, why = risk.check_breaker(self.cfg, 424.0, log, True, 500.0, now=self.NOW)     # 15.2% below the peak
        self.assertTrue(halted)
        self.assertIn("drawdown", why)
        halted, why = risk.check_breaker(self.cfg, 500.0, eq_log([]), True, 500.0, now=self.NOW)
        self.assertTrue(halted)
        self.assertIn("delete data/circuit_breaker.json", why)

    def test_abnormal_jump_latches(self):
        log = eq_log([("2026-11-25 14:40:00", 500.0)])
        halted, why = risk.check_breaker(self.cfg, 560.0, log, True, 500.0, now=self.NOW)
        self.assertTrue(halted)
        self.assertIn("abnormal", why)

    def test_books_that_disagree_latch(self):
        halted, why = risk.check_breaker(self.cfg, 500.0, eq_log([]), False, 500.0, now=self.NOW)
        self.assertTrue(halted)
        self.assertTrue(Path("data/circuit_breaker.json").exists())


if __name__ == "__main__":
    unittest.main()
