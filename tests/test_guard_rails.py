"""Tests for safety rules that were right but untested: 21 of 34 deliberate mistakes slipped past the suite (Dec 30
review). Each test here names the mistake it catches."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from tests.fakes import minute_bars
from tests.test_paper_trader import DAY, at
from tests.test_risk import InTempDir, eq_log, open_df
from tests.test_scanner import CFG as SCFG
from tests.test_shadow import daily_frame, trades_frame
from trading import brain, graduation, ledger, risk, scanner, settings

CFG = dict(settings.DEFAULTS)


class GraduationBar(unittest.TestCase):
    """30 days of differences alternating around `mean`: standard deviation about 1, standard error about 0.186."""
    def status(self, b, a=lambda i: 0.0, e=lambda i: -5.0, days=30):
        d = daily_frame(days, {"A": a, "B": b, "E": e})
        return graduation.status(d, trades_frame({"A": 40, "B": 40}), CFG)["B"]

    @staticmethod
    def around(mean):
        return lambda i: mean + (1.0 if i % 2 else -1.0)

    def test_one_and_a_half_standard_errors_is_not_enough(self):               # mistake: 1 SE instead of 2
        self.assertEqual(self.status(self.around(0.28))["status"], "not better")

    def test_two_and_a_half_standard_errors_is_enough(self):
        self.assertEqual(self.status(self.around(0.46))["status"], "ready")

    def test_the_margin_is_two_standard_errors_of_the_mean(self):              # mistake: dividing by n, not sqrt(n)
        x = [0.3 + (1.0 if i % 2 else -1.0) for i in range(30)]
        self.assertAlmostEqual(self.status(self.around(0.3))["vs_a"]["margin"], 2 * np.std(x, ddof=1) / np.sqrt(30))

    def test_beating_only_random_is_not_enough(self):                          # mistake: "must beat Milton" removed
        r = self.status(self.around(0.0))
        self.assertTrue(r["vs_e"]["better"])
        self.assertEqual(r["status"], "not better")
        self.assertIn("Milton (A)", r["text"])

    def test_random_entries_are_averaged_over_their_seeds(self):               # mistake: summed over the seeds
        r = self.status(lambda i: 1.01, e=lambda i: 0.4)                       # B earns 1.00; the seeds 0.40, 0.41, 0.42
        self.assertAlmostEqual(r["vs_e"]["mean"], 1.0 - 0.41)


class LedgerChecks(unittest.TestCase):
    """reconcile(): each check on its own, with everything else in order."""
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "ledger.csv"
        ledger.add("deposit", 500.0, path=self.path)
        ledger.add("buy", -25.0, 0.2, trade_id=1, path=self.path)
        ledger.add("sell", 26.0, -0.2, trade_id=1, path=self.path)
        ledger.add("buy", -10.0, 0.5, trade_id=2, path=self.path)

    def tearDown(self):
        self._tmp.cleanup()

    def problems(self, rows=None, **kw):
        rows = rows or [(1, 25.0, 26.0, 0.2, 0.0), (2, 10.0, 0.0, 0.5, 0.5)]
        return ledger.reconcile(pd.DataFrame(rows, columns=["id", "stake", "proceeds", "qty", "qty_open"]), self.path, **kw)["problems"]

    def only(self, text, problems):
        self.assertEqual(len(problems), 1, problems)
        self.assertIn(text, problems[0])

    def test_all_in_order(self):
        self.assertEqual(self.problems(), [])

    def test_a_wrong_running_balance(self):
        led = pd.read_csv(self.path)
        led.loc[len(led) - 1, "cash_after"] += 5
        led.to_csv(self.path, index=False)
        self.only("running balance", self.problems())

    def test_wrong_shares(self):
        self.only("shares", self.problems([(1, 25.0, 26.0, 0.2, 0.0), (2, 10.0, 0.0, 0.5, 0.4)]))

    def test_wrong_cash_in_total(self):
        self.assertTrue(any("cash differs" in p for p in self.problems([(1, 25.0, 27.0, 0.2, 0.0), (2, 10.0, 0.0, 0.5, 0.5)])))

    def test_sale_money_on_the_wrong_trade(self):
        """The totals agree; only the per-trade check can see it."""
        p = self.problems([(1, 25.0, 25.0, 0.2, 0.0), (2, 10.0, 1.0, 0.5, 0.5)])
        self.assertEqual(len(p), 2)
        self.assertTrue(all("sale proceeds" in x for x in p), p)

    def test_a_trade_missing_from_the_list(self):
        self.assertTrue(any("trade 2 which is not in the trade list" in p for p in self.problems([(1, 25.0, 26.0, 0.2, 0.0)])))

    def test_the_last_equity_record_must_match(self):
        eq = Path(self._tmp.name) / "eq.csv"
        pd.DataFrame({"cash": [491.0]}).to_csv(eq, index=False)
        self.assertEqual(self.problems(equity_path=eq), [])
        pd.DataFrame({"cash": [480.0]}).to_csv(eq, index=False)
        self.only("last equity record", self.problems(equity_path=eq))


class BreakerEdges(InTempDir):
    NOW = datetime(2026, 11, 25, 16, 0, tzinfo=timezone.utc)

    def check(self, equity, rows, **cfg):
        return risk.check_breaker(dict(self.cfg, **cfg), equity, eq_log(rows), True, 500.0, now=self.NOW)

    def test_a_sudden_drop_is_abnormal_too(self):                              # mistake: only jumps upward count
        drop = 500.0 * (1 - (self.cfg["abnormal_move_pct"] + 1) / 100)
        halted, why = self.check(drop, [("2026-11-24 14:40:00", 500.0)], max_drawdown_pct=99)
        self.assertTrue(halted)
        self.assertIn("abnormal", why)

    def test_drawdown_counts_from_the_peak_not_the_start(self):
        rows = [("2026-11-20 15:00:00", 500.0), ("2026-11-23 15:00:00", 600.0), ("2026-11-24 15:00:00", 515.0)]
        halted, why = self.check(505.0, rows)                                  # above the start, 15.8% below the peak
        self.assertTrue(halted)
        self.assertIn("drawdown", why)

    def test_daily_loss_counts_from_the_start_of_the_day_not_the_last_check(self):
        rows = [("2026-11-25 14:40:00", 500.0), ("2026-11-25 15:40:00", 488.0)]
        self.assertIn("daily loss limit", self.check(484.0, rows)[1])

    def test_exactly_at_the_daily_limit_stops(self):
        self.assertTrue(self.check(485.0, [("2026-11-25 14:40:00", 500.0)], daily_loss_limit_pct=3.0)[0])

    def test_exactly_at_the_drawdown_limit_stops(self):
        rows = [("2026-11-20 15:00:00", 500.0), ("2026-11-24 15:00:00", 430.0)]
        self.assertIn("drawdown", self.check(425.0, rows, max_drawdown_pct=15.0)[1])


class BetSizes(InTempDir):
    def test_percent_cap_on_a_small_account(self):
        base = 200.0
        want = base * self.cfg["max_trade_pct"] / 100
        self.assertLess(want, self.cfg["max_trade_usd"])
        self.assertEqual(risk.allowed_size(25.0, "A", "Tech", open_df([]), 200.0, 0.0, base, self.cfg), (want, "percent cap per trade"))

    def test_losses_never_count_as_profit_to_compound(self):
        cfg = dict(self.cfg, compound_realized_pct=50)
        self.assertEqual(risk.sizing_base(cfg, 900.0, -80.0, True), 500.0)
        self.assertEqual(risk.sizing_base(cfg, 900.0, 80.0, True), 540.0)


class ExitEdges(unittest.TestCase):
    P = {"tp": 2.0, "sl": 1.0, "limit_min": None}

    def exit(self, highs, lows):
        bars = minute_bars(DAY, [100.0] * len(highs), start="10:30", highs=highs, lows=lows)
        return brain.simulate_exit(bars, at(10, 30), 100.0, self.P, at(15, 50), at(10, 30) + timedelta(minutes=len(highs)))

    def test_a_stop_hit_in_the_very_first_minute_counts(self):
        self.assertEqual(self.exit([100.0, 100.0], [98.5, 100.0])["reason"], "stop loss")

    def test_touching_the_stop_exactly_is_enough(self):
        self.assertEqual(self.exit([100.0] * 3, [100.0, 99.0, 100.0])["reason"], "stop loss")

    def test_touching_the_target_exactly_is_enough(self):
        self.assertEqual(self.exit([100.0, 102.0, 100.0], [100.0] * 3)["reason"], "take profit")


class StrongSetupEdges(unittest.TestCase):
    F = dict(price=100.0, day_pct=1.5, rvol=1.5, avg_dollar_volume=5e8, quote_age_s=30.0, range_pct=2.0, range_pos=0.8,
             mom_30=0.4, above_vwap=True)

    def bucket(self, **kw):
        return scanner.bucket(dict(self.F, **kw), SCFG)[0]

    def test_each_rule_at_its_limit(self):
        self.assertEqual(self.bucket(), "STRONGER")
        for just_in, just_out in (({"range_pos": 0.6}, {"range_pos": 0.59}), ({"rvol": 1.2}, {"rvol": 1.19}),
                                  ({"day_pct": 0.01}, {"day_pct": 0.0}), ({"mom_30": 0.01}, {"mom_30": 0.0})):
            self.assertEqual(self.bucket(**just_in), "STRONGER", just_in)
            self.assertEqual(self.bucket(**just_out), "WEAK", just_out)

    def test_volatile_and_avoid_limits(self):
        self.assertEqual([self.bucket(day_pct=x) for x in (3.99, 4.0, -4.0, 9.99, 10.0, -10.0)],
                         ["STRONGER", "VOLATILE", "VOLATILE", "VOLATILE", "AVOID", "AVOID"])
        self.assertEqual([self.bucket(range_pct=x) for x in (4.99, 5.0)], ["STRONGER", "VOLATILE"])


if __name__ == "__main__":
    unittest.main()
