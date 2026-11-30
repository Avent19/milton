"""Tests for the 'Milton vs. just holding SPY' scoreboard (trading/benchmark.py)."""
import unittest

import pandas as pd

from trading import benchmark, settings

CFG = dict(settings.DEFAULTS)
COST = 1 + (CFG["half_spread_pct"] + CFG["slippage_pct"]) / 100


def eq(rows):
    return pd.DataFrame(rows, columns=["ts", "equity", "spy"])


def trades(excess_pairs):
    rows = [{"status": "closed", "return_pct": r, "spy_return_pct": s} for r, s in excess_pairs]
    return pd.DataFrame(rows, columns=["status", "return_pct", "spy_return_pct"])


class Account(unittest.TestCase):
    def test_milton_and_spy_returns_over_the_same_period(self):
        sb = benchmark.scoreboard(eq([("t1", 500.0, 600.0), ("t2", 505.0, 630.0)]), trades([]), CFG)
        self.assertTrue(sb["available"])
        self.assertAlmostEqual(sb["milton_pct"], 1.0)
        self.assertAlmostEqual(sb["spy_pct"], (630.0 / (600.0 * COST) - 1) * 100)      # SPY pays the buying cost too
        self.assertAlmostEqual(sb["diff_pts"], sb["milton_pct"] - sb["spy_pct"])
        self.assertEqual(len(sb["milton_line"]), 2)
        self.assertAlmostEqual(sb["spy_line"][-1], 500.0 * 630.0 / (600.0 * COST))

    def test_starts_at_the_first_row_that_has_a_spy_price(self):
        sb = benchmark.scoreboard(eq([("t0", 480.0, None), ("t1", 500.0, 600.0), ("t2", 510.0, 600.0)]), trades([]), CFG)
        self.assertAlmostEqual(sb["milton_pct"], 2.0)
        self.assertEqual(sb["since"], "t1")

    def test_no_spy_prices_yet(self):
        self.assertFalse(benchmark.scoreboard(eq([("t1", 500.0, None)]), trades([]), CFG)["available"])
        self.assertFalse(benchmark.scoreboard(pd.DataFrame(), pd.DataFrame(), CFG)["available"])


class PerTrade(unittest.TestCase):
    def test_counts_and_average_edge(self):
        sb = benchmark.scoreboard(eq([]), trades([(1.0, 0.5), (-1.0, 0.0), (0.2, 0.4)]), CFG)
        self.assertEqual((sb["trades"], sb["beat"]), (3, 1))
        self.assertAlmostEqual(sb["edge"], (0.5 - 1.0 - 0.2) / 3)

    def test_under_30_trades_is_too_early_whatever_the_numbers(self):
        sb = benchmark.scoreboard(eq([]), trades([(5.0, 0.0)] * 29), CFG)
        self.assertEqual(sb["verdict"], "Too early to tell")

    def test_clearly_ahead_or_behind_only_beyond_the_uncertainty(self):
        ahead = [(1.0 + 0.1 * (i % 3), 0.0) for i in range(40)]
        behind = [(-1.0 - 0.1 * (i % 3), 0.0) for i in range(40)]
        noisy = [((3.0 if i % 2 else -3.0) + 0.05, 0.0) for i in range(40)]
        self.assertEqual(benchmark.scoreboard(eq([]), trades(ahead), CFG)["verdict"], "Ahead of SPY")
        self.assertEqual(benchmark.scoreboard(eq([]), trades(behind), CFG)["verdict"], "Behind SPY")
        self.assertEqual(benchmark.scoreboard(eq([]), trades(noisy), CFG)["verdict"], "No clear difference")

    def test_uncertainty_uses_the_same_3_5_standard_error_rule(self):
        import statistics
        ex = [1.0, -0.5, 0.25, 2.0]
        sb = benchmark.scoreboard(eq([]), trades([(x, 0.0) for x in ex]), CFG)
        self.assertAlmostEqual(sb["unc"], 3.5 * statistics.stdev(ex) / 2)

    def test_open_trades_and_trades_without_spy_are_left_out(self):
        t = pd.DataFrame([{"status": "open", "return_pct": None, "spy_return_pct": None},
                          {"status": "closed", "return_pct": 1.0, "spy_return_pct": None}])
        self.assertEqual(benchmark.scoreboard(eq([]), t, CFG)["trades"], 0)


if __name__ == "__main__":
    unittest.main()
