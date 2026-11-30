"""Tests for trading/brain.py: exit simulation (stops, targets, time limits, gaps), observations, what Milton learns,
and the practice -> learning switch. All with fake bars; no network."""
import unittest
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from tests.fakes import minute_bars
from trading import brain, settings

ET = ZoneInfo("America/New_York")
DAY = date(2026, 11, 25)
CFG = dict(settings.DEFAULTS)
BAL = brain.plan("Balanced")


def at(hh, mm, day=DAY):
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)


DEADLINE = at(15, 50)


class Plans(unittest.TestCase):
    def test_balanced_is_the_settings_default(self):
        self.assertEqual((BAL["tp"], BAL["sl"]), (CFG["take_profit_pct"], CFG["stop_loss_pct"]))

    def test_five_distinct_plans(self):
        self.assertEqual(len({p["name"] for p in brain.EXIT_PLANS}), 5)


class SimulateExit(unittest.TestCase):
    def test_target_hit(self):
        bars = minute_bars(DAY, [100.0, 101.0, 102.5, 103.0], start="10:01")
        ex = brain.simulate_exit(bars, at(10, 0), 100.0, BAL, DEADLINE, at(10, 30))
        self.assertEqual(ex["reason"], "take profit")
        self.assertAlmostEqual(ex["price"], 102.0)                    # the target, never better
        self.assertEqual(ex["time"], at(10, 3))

    def test_stop_hit(self):
        bars = minute_bars(DAY, [100.0, 99.5, 98.0], start="10:01")
        ex = brain.simulate_exit(bars, at(10, 0), 100.0, BAL, DEADLINE, at(10, 30))
        self.assertEqual((ex["reason"], ex["price"]), ("stop loss", 99.0))

    def test_gap_through_the_stop_fills_at_the_worse_price(self):
        bars = minute_bars(DAY, [100.0, 97.0], opens=[100.0, 97.5], start="10:01")
        ex = brain.simulate_exit(bars, at(10, 0), 100.0, BAL, DEADLINE, at(10, 30))
        self.assertEqual((ex["reason"], ex["price"]), ("stop loss", 97.5))

    def test_both_in_one_minute_assumes_the_stop(self):
        bars = minute_bars(DAY, [100.0], highs=[103.0], lows=[98.0], start="10:01")
        ex = brain.simulate_exit(bars, at(10, 0), 100.0, BAL, DEADLINE, at(10, 30))
        self.assertEqual(ex["reason"], "stop loss")

    def test_bars_before_the_entry_are_ignored(self):
        bars = minute_bars(DAY, [90.0, 100.0, 100.5], start="09:58")      # the 90 bar is before the buy
        self.assertIsNone(brain.simulate_exit(bars, at(10, 0), 100.0, BAL, DEADLINE, at(10, 30)))

    def test_time_limit(self):
        bars = minute_bars(DAY, [100.2] * 130, start="10:00")
        quick = brain.plan("Tight and fast")                             # 30 minutes
        ex = brain.simulate_exit(bars, at(10, 0), 100.0, quick, DEADLINE, at(12, 30))
        self.assertEqual((ex["reason"], ex["time"]), ("time limit", at(10, 30)))

    def test_still_open_when_nothing_happened_yet(self):
        bars = minute_bars(DAY, [100.2] * 10, start="10:00")
        self.assertIsNone(brain.simulate_exit(bars, at(10, 0), 100.0, BAL, DEADLINE, at(10, 10)))

    def test_deadline_closes_until_the_close_plans(self):
        bars = minute_bars(DAY, [100.2] * 60, start="15:00")
        wide = brain.plan("Wide swing")
        ex = brain.simulate_exit(bars, at(15, 0), 100.0, wide, DEADLINE, at(16, 0))
        self.assertEqual((ex["reason"], ex["time"]), ("closed before the bell", DEADLINE))

    def test_missing_bars_after_the_deadline_closes_at_the_last_known_price(self):
        bars = minute_bars(DAY, [100.3] * 5, start="15:40")
        ex = brain.simulate_exit(bars, at(15, 40), 100.0, brain.plan("Wide swing"), DEADLINE, at(17, 0))
        self.assertEqual(ex["reason"], "closed before the bell")
        self.assertAlmostEqual(ex["price"], 100.3)


class TradeReturn(unittest.TestCase):
    def test_costs_are_counted_both_ways(self):
        self.assertLess(brain.trade_return(100.0, 100.0, CFG), 0)
        r = brain.trade_return(100.0, 102.0, CFG)
        self.assertAlmostEqual(r, ((1 - 0.001) * 102.0 / (100.0 * 1.001) - 1) * 100)


def obs_row(day, sym, flags, rets):
    row = {"id": f"{day}-{sym}", "date": str(day), "symbol": sym}
    row.update({f"f_{k}": int(v) for k, v in flags.items()})
    row.update({f"r_{p['key']}": rets.get(p["key"]) for p in brain.EXIT_PLANS})
    return row


class Learning(unittest.TestCase):
    def frame(self, n_days, effect, noise=0.2):
        rows = []
        for i in range(n_days):
            day = DAY - timedelta(days=i)
            for j in range(6):
                hv = j % 2 == 0
                wiggle = noise * (1 if (i + j) % 3 else -1)
                rows.append(obs_row(day, f"S{j}", {"high_volume": hv},
                                    {"balanced": (effect if hv else 0.0) + wiggle, "quick_scalp": 0.1 + wiggle}))
        return pd.DataFrame(rows)

    def test_a_clear_effect_over_many_days_is_learned(self):
        fx = brain.factor_stats(self.frame(16, effect=-1.5))["high_volume"]
        self.assertAlmostEqual(fx["effect"], -1.5, delta=0.2)
        self.assertEqual(fx["days"], 16)
        self.assertEqual(brain.verdict(fx, CFG), "Hurts")

    def test_one_day_is_never_enough(self):
        fx = brain.factor_stats(self.frame(1, effect=-5.0))["high_volume"]
        self.assertIsNone(fx["unc"])
        self.assertEqual(brain.verdict(fx, CFG), "Not sure yet")

    def test_too_few_days_is_not_sure_even_if_the_effect_is_big(self):
        fx = brain.factor_stats(self.frame(14, effect=-5.0))["high_volume"]
        self.assertEqual(brain.verdict(fx, CFG), "Not sure yet")            # learn_min_days = 15

    def test_unresolved_observations_are_ignored(self):
        df = self.frame(6, effect=1.0)
        df.loc[0:5, "r_balanced"] = None
        self.assertEqual(brain.factor_stats(df)["high_volume"]["n"], len(df) - 6)

    def test_plan_stats_and_choice(self):
        df = self.frame(16, effect=0.0, noise=0.05)
        ps = brain.plan_stats(df)
        self.assertEqual(ps["quick_scalp"]["days"], 16)
        plan, why = brain.choose_plan(trades_opened=30, closed=25, plan_summary=ps, cfg=CFG)
        self.assertEqual(plan["key"], "quick_scalp")                          # +0.1 beats ~0 for Balanced
        self.assertIn("best", why)

    def test_empty(self):
        self.assertEqual(brain.factor_stats(pd.DataFrame())["spy_up"]["n"], 0)
        self.assertEqual(brain.plan_stats(pd.DataFrame())["balanced"]["n"], 0)


class ProofRule(unittest.TestCase):
    """A lesson counts only beyond 3.5 standard errors and after 15 market days (approved Dec 1, after a simulation
    showed 2 SE / 5 days gave an 86% chance of a false lesson among 16 factors)."""

    def test_the_settings(self):
        self.assertEqual((CFG["proof_se"], CFG["learn_min_days"]), (3.5, 15))

    def test_uncertainty_is_3_5_standard_errors(self):
        vals = [1.0, 2.0, 3.0, 4.0]
        import statistics
        self.assertAlmostEqual(brain.uncertainty(vals, CFG), 3.5 * statistics.stdev(vals) / 2)
        self.assertIsNone(brain.uncertainty([1.0], CFG))

    def test_the_boundary(self):
        self.assertEqual(brain.verdict({"effect": 3.4, "unc": 3.5, "days": 15}, CFG), "Not sure yet")
        self.assertEqual(brain.verdict({"effect": 3.6, "unc": 3.5, "days": 15}, CFG), "Helps")
        self.assertEqual(brain.verdict({"effect": -9.0, "unc": 3.5, "days": 14}, CFG), "Not sure yet")

    def test_pure_noise_rarely_teaches_a_false_lesson(self):
        import numpy as np
        rng = np.random.default_rng(42)
        sims, false = 2000, 0
        for _ in range(sims):
            d = rng.normal(0, 1, (16, 15))                           # 16 factors, 15 days, no real effect at all
            hits = [brain.verdict({"effect": float(x.mean()), "unc": brain.uncertainty(list(x), CFG), "days": 15}, CFG)
                    != "Not sure yet" for x in d]
            false += any(hits)
        self.assertLess(false / sims, 0.10)                       # was ~86% with 2 SE / 5 days


class Switch(unittest.TestCase):
    def test_practice_until_the_goal_then_learning(self):
        self.assertEqual(brain.mode(0, CFG), "practice")
        self.assertEqual(brain.mode(19, CFG), "practice")
        self.assertEqual(brain.mode(20, CFG), "learning")

    def test_practice_rotates_through_every_plan(self):
        used = [brain.choose_plan(i, 0, {}, CFG)[0]["key"] for i in range(10)]
        self.assertEqual(set(used), {p["key"] for p in brain.EXIT_PLANS})

    def test_learning_without_enough_evidence_falls_back_to_balanced(self):
        plan, why = brain.choose_plan(30, 25, brain.plan_stats(pd.DataFrame()), CFG)
        self.assertEqual(plan["key"], "balanced")

    def test_learning_still_explores_every_fifth_trade(self):
        keys = [brain.choose_plan(i, 25, {}, CFG)[1] for i in range(20, 30)]
        self.assertEqual(sum("trying" in k for k in keys), 2)

    def test_veto_only_in_learning_mode_and_only_for_proven_harm(self):
        stats = {"high_volume": {"effect": -2.0, "unc": 0.5, "days": 16, "n": 50},
                 "spy_up": {"effect": -2.0, "unc": 3.0, "days": 16, "n": 50}}
        flags = {"high_volume": True, "spy_up": True}
        self.assertEqual(brain.veto(flags, stats, "learning", CFG), ["high_volume"])
        self.assertEqual(brain.veto(flags, stats, "practice", CFG), [])
        self.assertEqual(brain.veto({"high_volume": False}, stats, "learning", CFG), [])


class Observe(unittest.TestCase):
    def scan_rows(self):
        mk = lambda s, b, sc: {"symbol": s, "sector": "Tech", "bucket": b, "score": sc, "spy_price": 600.0,
                               "f": {"price": 50.0, "quote_age_s": 5.0}, "flags": {k: False for k in brain.FACTOR_KEYS}}
        return [mk("A", "STRONGER", 90), mk("B", "WEAK", 40), mk("C", "AVOID", 99), mk("D", "VOLATILE", 70)]

    def test_records_the_best_scores_but_never_avoid(self):
        obs = brain.observe(self.scan_rows(), at(10, 7), dict(CFG, max_observations_per_run=2))
        self.assertEqual([o["symbol"] for o in obs], ["A", "D"])
        self.assertTrue(all(o[f"r_{p['key']}"] is None for o in obs for p in brain.EXIT_PLANS))

    def test_resolve_fills_in_each_plan(self):
        obs = pd.DataFrame(brain.observe(self.scan_rows(), at(10, 0), dict(CFG, max_observations_per_run=1)))
        bars = {"A": minute_bars(DAY, [50.0, 50.3, 50.6, 50.7, 50.8], start="10:00")}
        out = brain.resolve(obs, bars, at(10, 30), CFG)
        r = out.iloc[0]
        self.assertGreater(r["r_tight_fast"], 0)                       # +1% target reached
        self.assertTrue(pd.isna(r["r_balanced"]))                      # +2% not yet, still open
        self.assertEqual(r["status"], "open")
        late = brain.resolve(out, bars, at(16, 30), CFG)
        self.assertEqual(late.iloc[0]["status"], "done")
        self.assertFalse(late[[f"r_{p['key']}" for p in brain.EXIT_PLANS]].isna().any(axis=None))


class Lesson(unittest.TestCase):
    def test_lesson_is_built_from_facts_and_stays_humble(self):
        t = {"symbol": "KO", "plan": "Balanced", "reason": "stop loss", "return_pct": -1.1, "held_min": 42,
             "flags": {"high_volume": True, "spy_up": False}, "spy_return_pct": -0.4}
        text = brain.lesson(t, {}, closed_so_far=3)
        self.assertIn("stop loss", text.lower())
        self.assertIn("42 min", text)
        self.assertIn("market", text.lower())
        self.assertIn("proves little", text)


if __name__ == "__main__":
    unittest.main()
