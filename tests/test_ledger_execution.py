"""Tests for the ledger (append-only record of pretend money) and the pretend fills (spread, slippage, commission)."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from trading import execution, ledger, settings


class Ledger(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "data" / "milton_ledger.csv"

    def tearDown(self):
        self._tmp.cleanup()

    def trades(self, rows):
        return pd.DataFrame(rows, columns=["id", "stake", "proceeds", "qty", "qty_open"])

    def test_default_file_is_miltons_not_gerberts(self):
        self.assertEqual(ledger.LEDGER, Path("data/milton_ledger.csv"))

    def test_running_balance_and_refusal_to_go_negative(self):
        self.assertEqual(ledger.add("deposit", 500.0, path=self.path), 500.0)
        self.assertEqual(ledger.add("buy", -25.0, 0.2, trade_id=1, symbol="AAPL", path=self.path), 475.0)
        with self.assertRaises(ValueError):
            ledger.add("buy", -476.0, 1.0, trade_id=2, path=self.path)
        self.assertEqual(len(ledger.read(self.path)), 2)          # the refused row was never written

    def test_reconcile_ok(self):
        ledger.add("deposit", 500.0, path=self.path)
        ledger.add("buy", -25.0, 0.2, trade_id=1, path=self.path)
        ledger.add("sell", 26.0, -0.2, trade_id=1, path=self.path)
        ledger.add("buy", -10.0, 0.5, trade_id=2, path=self.path)
        res = ledger.reconcile(self.trades([(1, 25.0, 26.0, 0.2, 0.0), (2, 10.0, 0.0, 0.5, 0.5)]), self.path)
        self.assertTrue(res["ok"], res["problems"])
        self.assertAlmostEqual(res["ledger_cash"], 491.0)

    def test_reconcile_catches_a_double_count(self):
        ledger.add("deposit", 500.0, path=self.path)
        ledger.add("buy", -25.0, 0.2, trade_id=1, path=self.path)
        res = ledger.reconcile(self.trades([(1, 25.0, 0.0, 0.2, 0.2), (2, 25.0, 0.0, 0.2, 0.2)]), self.path)
        self.assertFalse(res["ok"])
        self.assertTrue(any("trade 2 has no ledger entries" in p for p in res["problems"]))

    def test_reconcile_with_no_trades_yet(self):
        ledger.add("deposit", 500.0, path=self.path)
        self.assertTrue(ledger.reconcile(self.trades([]), self.path)["ok"])


class Fills(unittest.TestCase):
    cfg = dict(settings.DEFAULTS)

    def test_buy_pays_spread_and_slippage(self):
        b = execution.sim_buy(25.0, 100.0, self.cfg)
        self.assertAlmostEqual(b["fill_price"], 100.10)            # 0.05% + 0.05%
        self.assertAlmostEqual(b["shares"], 25.0 / 100.10)

    def test_sell_receives_less(self):
        s = execution.sim_sell(1.0, 100.0, self.cfg)
        self.assertAlmostEqual(s["proceeds"], 99.90)

    def test_round_trip_at_the_same_price_loses_money(self):
        b = execution.sim_buy(25.0, 50.0, self.cfg)
        s = execution.sim_sell(b["shares"], 50.0, self.cfg)
        self.assertLess(s["proceeds"], 25.0)

    def test_commission_is_charged_both_ways(self):
        cfg = dict(self.cfg, commission_usd=1.0)
        self.assertAlmostEqual(execution.sim_buy(25.0, 100.0, cfg)["shares"], 24.0 / 100.10)
        self.assertAlmostEqual(execution.sim_sell(1.0, 100.0, cfg)["proceeds"], 98.90)


if __name__ == "__main__":
    unittest.main()
