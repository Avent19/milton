"""Tests for research/milton_regime_review.py (offline, read-only research; never used by live Milton)."""
import gzip
import hashlib
import json
import math
import random
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from research import milton_regime_review as rr

ROOT = Path(__file__).resolve().parent.parent
DAYS = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18",
        "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]          # real market days (Dec 25 closed)
COST = 0.001                                                              # 0.10% per side, like Milton


def sheet(sym, price, bucket="WEAK", spy=600.0, spy_up=True, rng=1.0, blockers=None):
    return {"symbol": sym, "bucket": bucket, "blockers": blockers or [], "flags": {"spy_up": spy_up},
            "facts": {"price": price, "range_pct": rng}, "spy_price": spy}


def day_checks(day, n=5, start=(16, 35)):
    """n check times (UTC) 3 minutes apart."""
    t0 = datetime.fromisoformat(f"{day}T{start[0]:02d}:{start[1]:02d}:00+00:00")
    return [t0 + timedelta(minutes=3 * i) for i in range(n)]


def write_data(root, days=DAYS, price_of=None, extra=None):
    """A small data/ folder: saved sheets, plans, sprint summaries, shadow logs, live trades."""
    root = Path(root)
    (root / "sprints" / "sheets").mkdir(parents=True)
    (root / "plans").mkdir()
    (root / "shadows").mkdir()
    price_of = price_of or (lambda d, i, s: 100.0 + DAYS.index(d))
    for d in days:
        with gzip.open(root / "sprints" / "sheets" / f"{d}.jsonl.gz", "wt", encoding="utf-8") as fh:
            for i, t in enumerate(day_checks(d)):
                sh = [sheet("AAA", price_of(d, i, "AAA"), "STRONGER" if i == 1 else "WEAK", spy=600 + DAYS.index(d)),
                      sheet("BBB", price_of(d, i, "BBB"), "WEAK", spy=600 + DAYS.index(d)),
                      sheet("FOC", price_of(d, i, "FOC"), "WEAK", spy=600 + DAYS.index(d), blockers=["not up on the day"]),
                      sheet("VOL", 50.0 * (3 if i else 1), "VOLATILE", spy=600 + DAYS.index(d)),
                      sheet("AVD", 50.0 * (3 if i else 1), "AVOID", spy=600 + DAYS.index(d))]
                fh.write(json.dumps({"t": t.isoformat(), "flatten": False, "confirms": {}, "sheets": sh}) + "\n")
        (root / "plans" / f"{d}.json").write_text(json.dumps({"focus": [{"symbol": "FOC"}, {"symbol": "AAA"}]}))
        (root / "sprints" / f"{d}.json").write_text(json.dumps(
            {"stocks": {"FOC": {"closest": {"time": day_checks(d)[2].strftime("%Y-%m-%d %H:%M:%S"),
                                            "missed": ["not up on the day"]}}}}))
    rows = []
    for d in days[:3]:
        t = day_checks(d)
        for sh, seed in (("A", -1), ("B", -1), ("E", 0), ("E", 1)):
            rows.append({"version": 3, "date": d, "shadow": sh, "seed": seed, "symbol": "AAA", "stake": 25.0,
                         "entry_time": t[1].strftime("%Y-%m-%d %H:%M:%S"),
                         "exit_time": t[3].strftime("%Y-%m-%d %H:%M:%S"), "pnl_usd": 0.10 if sh == "A" else -0.05})
    rows.append({"version": 1, "date": days[0], "shadow": "A", "seed": -1, "symbol": "AAA", "stake": 25.0,
                 "entry_time": "x", "exit_time": "x", "pnl_usd": 99.0})          # old version: must be ignored
    pd.DataFrame(rows).to_csv(root / "shadows" / "trades.csv", index=False)
    pd.DataFrame([{"opened_at": f"{days[0]} 16:38:00", "symbol": "AAA"}]).to_csv(root / "milton_trades.csv", index=False)
    if extra:
        extra(root)
    return root


def tree_hash(root):
    h = hashlib.sha256()
    for p in sorted(Path(root).rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(root)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


class Buckets(unittest.TestCase):
    def test_time_of_day_in_new_york(self):
        self.assertEqual(rr.tod_bucket(datetime(2026, 12, 14, 14, 40, tzinfo=timezone.utc)), "open 9:30-10:30")
        self.assertEqual(rr.tod_bucket(datetime(2026, 12, 14, 15, 45, tzinfo=timezone.utc)), "late morning 10:30-12:00")
        self.assertEqual(rr.tod_bucket(datetime(2026, 12, 14, 17, 0, tzinfo=timezone.utc)), "midday 12:00-14:00")
        self.assertEqual(rr.tod_bucket(datetime(2026, 12, 14, 19, 30, tzinfo=timezone.utc)), "afternoon 14:00-16:00")
        # summer time: 13:40 UTC in July is 9:40 New York
        self.assertEqual(rr.tod_bucket(datetime(2026, 7, 14, 13, 40, tzinfo=timezone.utc)), "open 9:30-10:30")

    def test_volatility_cuts_are_fixed(self):
        self.assertEqual([rr.vol_bucket(x) for x in (0.5, 0.75, 1.49, 1.5, 3.0, None)],
                         ["low", "normal", "normal", "high", "high", "unknown"])


class NoLookAhead(unittest.TestCase):
    def test_tags_never_change_when_the_future_is_scrambled(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheets = rr.load_sheets(write_data(Path(tmp) / "d"))
        for day in DAYS[5:7]:
            for t, _ in sheets[day]:
                before = rr.regime_at(sheets, day, t)
                rng = random.Random(f"{day}{t}")
                scrambled = {}
                for d, checks in sheets.items():
                    new = []
                    for ct, sh in checks:
                        if d > day or (d == day and ct > t):          # the future: scramble every number
                            sh = {s: {**x, "spy_price": rng.uniform(1, 9999), "flags": {"spy_up": rng.random() < .5},
                                      "facts": {"price": rng.uniform(1, 999), "range_pct": rng.uniform(0, 9)}}
                                  for s, x in sh.items()}
                        new.append((ct, sh))
                    scrambled[d] = new
                self.assertEqual(before, rr.regime_at(scrambled, day, t), f"{day} {t}")

    def test_sma_needs_five_earlier_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheets = rr.load_sheets(write_data(Path(tmp) / "d"))
        tags = {d: rr.regime_at(sheets, d, sheets[d][-1][0])["spy_sma"] for d in DAYS}
        self.assertEqual([tags[d] for d in DAYS[:5]], ["unknown"] * 5)
        self.assertEqual(tags[DAYS[5]], "above")                       # SPY rises every day in the fixture
        self.assertEqual(rr.regime_at(sheets, DAYS[0], day_checks(DAYS[0])[0] - timedelta(minutes=1))["spy_day"],
                         "no record")                                  # before the first check: nothing known


class Stats(unittest.TestCase):
    def test_trade_stats(self):
        s = rr.trade_stats([1.0, -0.5, 2.0], [25.0, 25.0, 25.0])
        self.assertEqual(s["trades"], 3)
        self.assertAlmostEqual(s["win_rate"], 2 / 3)
        self.assertAlmostEqual(s["profit_factor"], 6.0)
        self.assertAlmostEqual(s["net_return_pct"], 100 * 2.5 / 75)
        self.assertTrue(math.isinf(rr.trade_stats([1.0], [25.0])["profit_factor"]))
        self.assertIsNone(rr.trade_stats([], [])["win_rate"])

    def test_bootstrap_is_deterministic_and_brackets_the_estimate(self):
        days = [([0.1 * i - 0.3], [25.0]) for i in range(8)]
        a, b = rr.bootstrap_ci(days, rr._net_return), rr.bootstrap_ci(days, rr._net_return)
        self.assertEqual(a, b)
        self.assertLessEqual(a[0], rr._net_return(days))
        self.assertGreaterEqual(a[1], rr._net_return(days))
        self.assertLess(a[0], a[1])
        self.assertIsNone(rr.bootstrap_ci(days[:1], rr._net_return))
        self.assertEqual(rr.N_BOOT, 2000)


class Ruler(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = write_data(Path(self.tmp.name) / "d", price_of=lambda d, i, s: 100.0)   # flat prices
        self.sheets = rr.load_sheets(self.root)
        self.trades = rr.load_shadow_trades(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_costs_both_ways_on_a_flat_price(self):
        m = rr.matched(self.trades, self.sheets, COST, 0.0, seeds=5, focus=rr.focus_by_day(self.root))
        expect = 25.0 * (1 - COST) / (1 + COST) - 25.0
        for items in m.values():
            for _, own, rand, _ in items:
                self.assertAlmostEqual(own, expect)
                for x in rand:
                    self.assertAlmostEqual(x, expect)       # VOLATILE/AVOID tripled in price: never picked

    def test_random_pool_is_the_shadows_own_pool(self):
        picks = {}
        real = rr._timed_trade
        rr._timed_trade = lambda checks, i, j, sym, *a: picks.setdefault(sym, 0.0)
        try:
            focus = rr.focus_by_day(self.root)
            rr.matched(self.trades[self.trades.shadow == "A"], self.sheets, COST, 0.0, 20, focus, {"A"})
            self.assertTrue(set(picks) <= {"AAA", "FOC"}, picks)        # focus shadow: focus stocks only
            picks.clear()
            rr.matched(self.trades[self.trades.shadow == "B"], self.sheets, COST, 0.0, 20, focus, {"A"})
            self.assertTrue(set(picks) <= {"AAA", "BBB", "FOC"}, picks)  # whole eligible watchlist
            self.assertIn("BBB", picks)
        finally:
            rr._timed_trade = real

    def test_ruler_is_repeatable_and_reads_only_version_3(self):
        a = rr.ruler(self.trades, self.sheets, COST, 0.0, 5, rr.focus_by_day(self.root))
        b = rr.ruler(self.trades, self.sheets, COST, 0.0, 5, rr.focus_by_day(self.root))
        self.assertEqual(a, b)
        A = next(r for r in a if r["shadow"] == "A")
        self.assertEqual((A["trades"], A["unique_days"]), (3, 3))     # the version-1 row is ignored
        E = next(r for r in a if r["shadow"] == "E")
        self.assertEqual(E["seeds"], 2)
        self.assertAlmostEqual(E["edge_vs_R_pct"], 0.0)               # same stock price everywhere: no edge


class Rejects(unittest.TestCase):
    def test_forward_returns_from_later_saved_days(self):
        def price(d, i, s):
            return 100.0 * (1.01 ** DAYS.index(d)) if s == "FOC" else 100.0
        with tempfile.TemporaryDirectory() as tmp:
            root = write_data(Path(tmp) / "d", price_of=price)
            rows = rr.rejects(root, rr.load_sheets(root))
        foc = {r["date"]: r for r in rows if r["symbol"] == "FOC"}
        self.assertEqual(foc[DAYS[0]]["kind"], "focus, setup never appeared")
        self.assertEqual(foc[DAYS[0]]["why"], "not up on the day")
        self.assertAlmostEqual(foc[DAYS[0]]["fwd_1d_pct"], 1.0)
        self.assertAlmostEqual(foc[DAYS[0]]["fwd_5d_pct"], 100 * (1.01 ** 5 - 1))
        self.assertAlmostEqual(foc[DAYS[4]]["fwd_1d_pct"], 1.0)        # Fri Dec 18 -> Mon Dec 21
        self.assertIsNone(foc[DAYS[-1]]["fwd_1d_pct"])                 # Dec 28 not saved yet: pending
        spy = 100 * ((600 + 1) / 600 - 1)
        self.assertAlmostEqual(foc[DAYS[0]]["excess_1d_pct"], 1.0 - spy)
        kinds = {(r["date"], r["symbol"]): r["kind"] for r in rows}
        self.assertNotIn((DAYS[0], "AAA"), kinds)                      # Milton bought it that day
        self.assertEqual(kinds[(DAYS[1], "AAA")], "strong, focus, blocked at buy")
        self.assertNotIn((DAYS[1], "BBB"), kinds)                      # never strong, not focus: not a reject


class Report(unittest.TestCase):
    def test_report_is_read_only_and_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = write_data(Path(tmp) / "d")
            before = tree_hash(root)
            md, js = rr.write_report(rr.build(root, cfg={"half_spread_pct": 0.05, "slippage_pct": 0.05}, seeds=3),
                                     Path(tmp) / "out")
            self.assertEqual(before, tree_hash(root))                  # data/ untouched
            text = md.read_text()
            for part in ("## 1. Regimes", "## 2. Ruler", "## 3. Counterfactual reject audit", "Not a verdict",
                         "| A |", "| E |"):
                self.assertIn(part, text)
            rep = json.loads(js.read_text())
            self.assertEqual(rep["live_record_days"], DAYS)
            self.assertAlmostEqual(rep["cost_per_side_pct"], 0.10)

    def test_live_bot_never_imports_it(self):
        for p in [ROOT / "main.py", *(ROOT / "trading").glob("*.py"), *(ROOT / "strategy").glob("*.py"),
                  *(ROOT / "analyst").glob("*.py"), ROOT / "build_site.py"]:
            self.assertNotIn("milton_regime_review", p.read_text(encoding="utf-8"), p.name)

    @unittest.skipUnless((ROOT / "data" / "sprints" / "sheets").exists(), "no saved sheets in this checkout")
    def test_runs_on_the_real_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = tree_hash(ROOT / "data")
            md, _ = rr.write_report(rr.build(ROOT / "data", seeds=3), tmp)
            self.assertEqual(before, tree_hash(ROOT / "data"))
            self.assertIn("## 2. Ruler", md.read_text())


if __name__ == "__main__":
    unittest.main()
