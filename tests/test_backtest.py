"""Tests for the swing-strategy backtester (research/). Fake daily bars only: no network.

The key guarantees:
  - no look-ahead: changing FUTURE prices never changes past decisions, fills or account values
  - a decision made at day T's close fills at day T+1's OPEN
  - costs are paid on every buy and every sell
  - cash never goes negative, and account value = cash + shares at the close
"""
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from research import data as bdata
from research import engine, report, strategies

COST = 0.001          # 0.05% half-spread + 0.05% slippage, each way (Milton's settings)


def panel(prices, start="2020-01-01", opens=None, lows=None, highs=None):
    """prices: {symbol: list of closes}. Opens default to the previous close (so a decision's fill price is known)."""
    n = len(next(iter(prices.values())))
    idx = pd.bdate_range(start, periods=n)
    close = pd.DataFrame(prices, index=idx, dtype=float)
    open_ = close.shift(1).fillna(close) if opens is None else pd.DataFrame(opens, index=idx, dtype=float)
    high = np.maximum(open_, close) if highs is None else pd.DataFrame(highs, index=idx, dtype=float)
    low = np.minimum(open_, close) if lows is None else pd.DataFrame(lows, index=idx, dtype=float)
    return {"open": open_, "high": high, "low": low, "close": close}


class Once(strategies.Strategy):
    """Test strategy: buy `sym` with `weight` at the close of day `on`, sell at the close of day `off`."""
    name = "once"

    def __init__(self, sym, on, off, weight=0.5, stop_pct=None):
        self.sym, self.on, self.off, self.weight, self.stop_pct = sym, on, off, weight, stop_pct

    def decide(self, i, p, held, equity):
        if i == self.on:
            return {}, [(self.sym, self.weight)]
        if i == self.off and self.sym in held:
            return {self.sym: "planned"}, []
        return {}, []


class Engine(unittest.TestCase):
    def test_a_decision_at_the_close_fills_at_the_next_open_with_costs(self):
        p = panel({"AAA": [10, 10, 11, 12, 13, 14]}, opens={"AAA": [10, 10, 10.5, 11.5, 12.5, 13.5]})
        res = engine.run(p, Once("AAA", on=1, off=3), start=0, cash=1000.0)
        t = res["trades"].iloc[0]
        self.assertEqual(t["entry_date"], p["open"].index[2])                     # decided day 1, filled day 2
        self.assertAlmostEqual(t["entry_fill"], 10.5 * (1 + COST))
        self.assertEqual(t["exit_date"], p["open"].index[4])                      # decided day 3, filled day 4
        self.assertAlmostEqual(t["exit_fill"], 12.5 * (1 - COST))

    def test_costs_are_paid_both_ways(self):
        p = panel({"AAA": [10.0] * 6})
        res = engine.run(p, Once("AAA", on=1, off=3, weight=1.0), start=0, cash=1000.0)
        t = res["trades"].iloc[0]
        self.assertAlmostEqual(t["return_pct"], ((1 - COST) / (1 + COST) - 1) * 100, places=9)
        self.assertLess(res["equity"].iloc[-1], 1000.0)

    def test_cash_never_negative_and_equity_adds_up(self):
        rng = np.random.default_rng(3)
        prices = {s: list(50 * np.cumprod(1 + rng.normal(0.0005, 0.02, 400))) for s in "ABCDEFGHIJKL"}
        prices["SPY"] = list(300 * np.cumprod(1 + rng.normal(0.0004, 0.01, 400)))
        p = panel(prices)
        for strat in (strategies.DipBuyer(), strategies.Momentum()):
            res = engine.run(p, strat, start=200, cash=10000.0)
            self.assertGreaterEqual(res["cash"].min(), -1e-9, strat.name)
            held_value = res["equity"] - res["cash"]
            self.assertTrue((held_value >= -1e-9).all(), strat.name)

    def test_a_stop_fills_at_the_stop_or_at_a_worse_opening_gap(self):
        p = panel({"AAA": [100, 100, 100, 100, 96, 90]},
                  opens={"AAA": [100, 100, 100, 100, 99, 95]},
                  lows={"AAA": [100, 100, 100, 99, 91.0, 90]})
        res = engine.run(p, Once("AAA", on=1, off=99, weight=0.5, stop_pct=8.0), start=0, cash=1000.0)
        t = res["trades"].iloc[0]
        stop = 100 * (1 + COST) * 0.92
        self.assertEqual(t["reason"], "stop loss")
        self.assertAlmostEqual(t["exit_fill"], stop * (1 - COST))                 # the low of 91 went through the stop
        gap = panel({"AAA": [100, 100, 100, 100, 85, 85]}, opens={"AAA": [100, 100, 100, 100, 80, 85]})
        res = engine.run(gap, Once("AAA", on=1, off=99, weight=0.5, stop_pct=8.0), start=0, cash=1000.0)
        self.assertAlmostEqual(res["trades"].iloc[0]["exit_fill"], 80 * (1 - COST))  # gapped below: the worse price

    def test_days_held_counts_trading_days_from_the_buy_to_the_sell(self):
        p = panel({"AAA": [10.0] * 8})
        t = engine.run(p, Once("AAA", on=1, off=4), start=0, cash=1000.0)["trades"].iloc[0]
        self.assertEqual(p["open"].index.get_loc(t["exit_date"]) - p["open"].index.get_loc(t["entry_date"]), 3)
        self.assertEqual(t["days_held"], 3)                                       # bought day 2, sold day 5

    def test_a_buy_with_no_opening_price_expires_instead_of_waiting_with_a_stale_size(self):
        p = panel({"AAA": [10.0] * 6})
        p["open"].iloc[2, 0] = np.nan                                             # no price that morning
        res = engine.run(p, Once("AAA", on=1, off=99), start=0, cash=1000.0)
        self.assertEqual(len(res["fills"]), 0)                                    # the order did NOT linger
        self.assertEqual(res["expired"]["symbol"].tolist(), ["AAA"])
        self.assertEqual(res["expired"]["date"].tolist(), [p["open"].index[2]])

    def test_an_expired_buy_is_placed_again_only_if_the_strategy_still_wants_it(self):
        class Twice(Once):
            def decide(self, i, p, held, equity):
                return ({}, [(self.sym, self.weight)]) if i in (1, 2) and self.sym not in held else ({}, [])
        p = panel({"AAA": [10.0] * 6})
        p["open"].iloc[2, 0] = np.nan
        res = engine.run(p, Twice("AAA", on=1, off=99), start=0, cash=1000.0)
        self.assertEqual(res["fills"]["date"].tolist(), [p["open"].index[3]])   # re-decided at day 2's close


class NoLookAhead(unittest.TestCase):
    def check(self, strat, cuts=None):
        rng = np.random.default_rng(9)
        prices = {s: list(40 * np.cumprod(1 + rng.normal(0.0006, 0.022, 520))) for s in "ABCDEFGH"}
        prices["SPY"] = list(300 * np.cumprod(1 + rng.normal(0.0005, 0.01, 520)))
        p = panel(prices)
        if cuts is None:   # many different "today"s, including every month's last day (when Strategy B decides)
            m = p["close"].index.to_period("M")
            cuts = sorted(set(range(260, 500, 20)) | {i for i in range(220, 510) if m[i + 1] != m[i]})
        a = engine.run(p, strat, start=210, cash=10000.0)
        for cut in cuts:
            q = {k: v.copy() for k, v in p.items()}
            for k in q:                                   # scramble EVERYTHING after day `cut`
                q[k].iloc[cut + 1:] = q[k].iloc[cut + 1:] * rng.uniform(0.3, 3.0, q[k].iloc[cut + 1:].shape)
            b = engine.run(q, strat, start=210, cash=10000.0)
            day = p["close"].index[cut]
            pd.testing.assert_series_equal(a["equity"][:day], b["equity"][:day])
            oa = a["orders"][a["orders"]["decided"] <= day].reset_index(drop=True)  # every DECISION up to the cut,
            ob = b["orders"][b["orders"]["decided"] <= day].reset_index(drop=True)  # including the one at its close
            pd.testing.assert_frame_equal(oa, ob)
            fa = a["fills"][a["fills"]["date"] <= day].reset_index(drop=True)      # every buy and sell up to the cut
            fb = b["fills"][b["fills"]["date"] <= day].reset_index(drop=True)
            pd.testing.assert_frame_equal(fa, fb)
        self.assertGreater((a["fills"]["side"] == "buy").sum(), 0, "the test needs some trades")

    def test_dip_buyer_never_sees_the_future(self):
        self.check(strategies.DipBuyer())

    def test_momentum_never_sees_the_future(self):
        self.check(strategies.Momentum())


class TheLookAheadTestHasTeeth(NoLookAhead):
    def test_a_strategy_that_peeks_one_day_ahead_is_caught(self):
        class Cheater(strategies.DipBuyer):
            name = "cheater"

            def prepare(self, p):
                super().prepare(p)
                self.rsi = strategies.rsi(p["close"][strategies.tradable(p)].shift(-1)).to_numpy()   # tomorrow's close
        with self.assertRaises(AssertionError):
            self.check(Cheater())


    def test_a_momentum_ranking_that_peeks_one_day_ahead_is_caught(self):
        class Cheater(strategies.Momentum):
            name = "cheater"

            def prepare(self, p):
                super().prepare(p)
                c = p["close"][strategies.tradable(p)]
                self.ret = (c.shift(-1) / c.shift(self.lookback) - 1).to_numpy()            # tomorrow's close
        with self.assertRaises(AssertionError):
            self.check(Cheater())


class FullRun(unittest.TestCase):
    def test_ten_years_of_33_stocks_runs_in_seconds_and_writes_the_report(self):
        import time
        from datafeeds.market_data import UNIVERSE
        from research import backtest
        rng = np.random.default_rng(5)
        syms = list(UNIVERSE) + ["SPY"]
        n = 2520
        prices = {s: list(50 * np.cumprod(1 + rng.normal(0.0004, 0.018, n))) for s in syms}
        p = panel(prices, start="2016-01-04")
        with tempfile.TemporaryDirectory() as tmp:
            t0 = time.time()
            text = backtest.main([], load=lambda symbols, years: p, out_dir=Path(tmp))
            took = time.time() - t0
            self.assertLess(took, 30.0)
            self.assertTrue((Path(tmp) / "report.md").exists())
            self.assertTrue((Path(tmp) / "trades_A.csv").exists())
        for must in ("A: Buying the dip", "B: Riding the winners", "Buy & hold SPY", "Equal-weight basket", "2020", "2022",
                     "Survivorship", "BOTH halves"):
            self.assertIn(must, text)


class DipBuyerRules(unittest.TestCase):
    def test_buys_an_oversold_dip_in_an_uptrend_and_sells_the_bounce(self):
        up = [100 + i * 0.2 for i in range(220)]                     # a long uptrend
        dip = up + [up[-1] * 0.97, up[-1] * 0.94, up[-1] * 0.95, up[-1] * 1.02, up[-1] * 1.03, up[-1] * 1.03]
        p = panel({"AAA": dip, "SPY": [300.0] * len(dip)})
        res = engine.run(p, strategies.DipBuyer(), start=210, cash=10000.0)
        t = res["trades"]
        self.assertEqual(list(t["symbol"]), ["AAA"])
        self.assertEqual(t.iloc[0]["reason"], "bounced above the 5-day average")

    def test_no_dip_buying_in_a_downtrend(self):
        down = [200 - i * 0.3 for i in range(220)]
        dip = down + [down[-1] * 0.95, down[-1] * 0.90, down[-1] * 0.92, down[-1] * 0.95]
        p = panel({"AAA": dip, "SPY": [300.0] * len(dip)})
        self.assertEqual(len(engine.run(p, strategies.DipBuyer(), start=210, cash=10000.0)["trades"]), 0)

    def test_max_hold_is_10_trading_days(self):
        up = [100 + i * 0.2 for i in range(220)]
        slide = up + [up[-1] * 0.97, up[-1] * 0.94] + [up[-1] * 0.94 * (1 - 0.001 * k) for k in range(1, 15)]
        p = panel({"AAA": slide, "SPY": [300.0] * len(slide)})
        t = engine.run(p, strategies.DipBuyer(), start=210, cash=10000.0)["trades"].iloc[0]
        self.assertEqual(t["reason"], "held 10 trading days")
        self.assertEqual(p["close"].index.get_loc(t["exit_date"]) - p["close"].index.get_loc(t["entry_date"]), 10)


class MomentumRules(unittest.TestCase):
    def prices(self, spy_up=True, n=300):
        out = {s: [50 * (1 + g) ** i for i in range(n)] for s, g in zip("ABCDEFG", (0.004, 0.003, 0.002, 0.001, 0.0005, 0.0, -0.001))}
        out["SPY"] = [300 * (1.0005 if spy_up else 0.999) ** i for i in range(n)]
        return out

    def test_holds_the_5_strongest_and_trades_only_at_month_turns(self):
        p = panel(self.prices(), start="2020-01-01")
        res = engine.run(p, strategies.Momentum(), start=200, cash=10000.0)
        t = res["fills"][res["fills"]["side"] == "buy"]
        self.assertEqual(set(t["symbol"]), {"A", "B", "C", "D", "E"})
        months = {d.to_period("M") for d in t["date"]}
        for d in t["date"]:                                   # every entry is the first trading day of a month
            first = p["open"].index[p["open"].index.to_period("M") == d.to_period("M")][0]
            self.assertEqual(d, first)
        self.assertEqual(len(months), 1)                            # same leaders all along: bought once, held

    def test_cash_when_spy_is_below_its_200_day_average(self):
        p = panel(self.prices(spy_up=False))
        res = engine.run(p, strategies.Momentum(), start=200, cash=10000.0)
        self.assertEqual(len(res["fills"]), 0)
        self.assertAlmostEqual(res["equity"].iloc[-1], 10000.0)


class Benchmarks(unittest.TestCase):
    def test_buy_and_hold_pays_the_buying_cost_once(self):
        p = panel({"SPY": [100.0, 100.0, 110.0, 121.0]}, opens={"SPY": [100.0, 100.0, 105.0, 115.0]})
        eq = engine.buy_and_hold(p, ["SPY"], start=0, cash=1000.0)
        self.assertAlmostEqual(eq.iloc[-1], 1000.0 / (100.0 * (1 + COST)) * 121.0)

    def test_equal_weight_basket_splits_the_money(self):
        p = panel({"A": [10.0, 10.0, 20.0], "B": [10.0, 10.0, 5.0]})
        eq = engine.buy_and_hold(p, ["A", "B"], start=0, cash=1000.0)
        self.assertAlmostEqual(eq.iloc[-1], 500 / (10 * (1 + COST)) * 20 + 500 / (10 * (1 + COST)) * 5)


class Metrics(unittest.TestCase):
    def test_cagr_drawdown_and_years(self):
        idx = pd.to_datetime(["2020-01-01", "2020-06-30", "2020-12-31", "2021-06-30", "2021-12-31"])
        eq = pd.Series([100.0, 150.0, 120.0, 60.0, 144.0], index=idx)
        m = report.metrics(eq)
        self.assertAlmostEqual(m["total_pct"], 44.0)
        self.assertAlmostEqual(m["max_drawdown_pct"], -60.0)                      # 150 -> 60
        self.assertAlmostEqual(m["cagr_pct"], (1.44 ** (1 / ((idx[-1] - idx[0]).days / 365.25)) - 1) * 100)
        self.assertAlmostEqual(m["years"][2020], 20.0)
        self.assertAlmostEqual(m["years"][2021], 20.0)

    def test_trade_stats(self):
        t = pd.DataFrame({"return_pct": [2.0, -1.0, 0.5, -0.5]})
        s = report.trade_stats(t)
        self.assertEqual((s["trades"], s["win_rate_pct"]), (4, 50.0))
        self.assertAlmostEqual(s["avg_trade_pct"], 0.25)

    def test_report_text_carries_the_honesty_warnings(self):
        idx = pd.bdate_range("2016-01-01", periods=600)
        eq = pd.Series(np.linspace(10000, 12000, 600), index=idx)
        results = {"A": {"equity": eq, "trades": pd.DataFrame({"return_pct": [1.0]}), "invested": pd.Series(1.0, index=idx)}}
        text = report.render(results, {"SPY": eq, "Equal-weight basket": eq}, split="2022-01-01")
        self.assertIn("survivorship", text.lower())
        self.assertIn("2016", text)
        self.assertIn("SPY", text)


class SameStocksForEveryone(unittest.TestCase):
    """Option B (chosen by the owner): a stock that was not trading on the first day of the test is left out of the
    strategies AND the equal-weight basket, so every contender picks from the same menu."""

    def late_panel(self, n=600, listing=400):
        rng = np.random.default_rng(4)
        prices = {s: list(40 * np.cumprod(1 + rng.normal(0.0006, 0.02, n))) for s in "ABCD"}
        late = list(20 * np.cumprod(1 + rng.normal(0.004, 0.03, n)))           # a late listing that soars
        prices["LATE"] = [np.nan] * listing + late[listing:]
        prices["SPY"] = list(300 * np.cumprod(1 + rng.normal(0.0005, 0.01, n)))
        return panel(prices, start="2016-01-04")

    def test_late_listings_are_left_out_and_spy_is_kept(self):
        from research import backtest
        kept, dropped = backtest.common_universe(self.late_panel(), ["A", "B", "C", "D", "LATE"], start=200)
        self.assertEqual((kept, dropped), (["A", "B", "C", "D"], ["LATE"]))

    def test_neither_the_strategies_nor_the_basket_ever_hold_the_late_listing(self):
        from research import backtest
        p = self.late_panel()
        with tempfile.TemporaryDirectory() as tmp:
            out = backtest.run_all(p, ["A", "B", "C", "D", "LATE"], start=200, out_dir=Path(tmp))
            for name, r in out["results"].items():
                self.assertNotIn("LATE", set(r["fills"]["symbol"]), name)
            basket = engine.buy_and_hold({k: v[["A", "B", "C", "D"]] for k, v in p.items()}, ["A", "B", "C", "D"], start=200)
            pd.testing.assert_series_equal(out["benchmarks"]["Equal-weight basket"], basket, check_names=False)
        self.assertIn("Left out", out["text"])
        self.assertIn("LATE", out["text"])
        self.assertIn("not trading on the first day", out["text"])

    def test_nothing_left_out_says_so(self):
        from research import backtest
        rng = np.random.default_rng(1)
        p = panel({s: list(40 * np.cumprod(1 + rng.normal(0.0005, 0.02, 400))) for s in ["A", "B", "SPY"]})
        with tempfile.TemporaryDirectory() as tmp:
            out = backtest.run_all(p, ["A", "B"], start=200, out_dir=Path(tmp))
        self.assertIn("every stock had a price on the first day", out["text"])


class Cache(unittest.TestCase):
    def test_downloads_once_then_reads_the_cache(self):
        calls = []

        def fake_download(symbols, years):
            calls.append(list(symbols))
            idx = pd.bdate_range("2020-01-01", periods=5)
            return {s: pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0}, index=idx)
                    for s in symbols}
        with tempfile.TemporaryDirectory() as tmp:
            a = bdata.load(["AAA", "SPY"], years=10, cache_dir=Path(tmp), download=fake_download)
            b = bdata.load(["AAA", "SPY"], years=10, cache_dir=Path(tmp), download=fake_download)
            self.assertEqual(len(calls), 1)
            self.assertEqual(list(b["close"].columns), ["AAA", "SPY"])
            pd.testing.assert_frame_equal(a["close"], b["close"], check_freq=False)

    def test_the_cache_folder_is_never_committed(self):
        lines = (Path(__file__).resolve().parent.parent / ".gitignore").read_text().split()
        self.assertIn("data/backtest_cache/", lines)


if __name__ == "__main__":
    unittest.main()
