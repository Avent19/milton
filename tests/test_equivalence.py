"""Equivalence test: the analyst/fact-sheet refactor (and anything after it) must not change a single decision of
the current Milton. tests/golden/milton_before_analyst.json was recorded by running tests/equivalence_scenario.py on
the code BEFORE the refactor (8 market days: plans with news and focus lists, sprints every 3 minutes, reviews,
practice -> learning mode, vetoes, exit-plan choices). Every trade, ledger line, journal line, plan and observation
must come out identical.

RE-RECORDED ONCE, on purpose (Dec 11, outside review): paper_trader.last_price() no longer reads a bar that opens
exactly at the check time (same rule as the scanner). Checked before re-recording: all 13 trades kept the same stock,
times, exit plan, entry fill and reason; only one end-of-sprint sale price, the SPY comparison values (one bar earlier),
the lesson texts that quote them, and the cash balances after that sale changed. Never re-record to make a failing
test pass without that kind of check.

RE-RECORDED A SECOND TIME, on purpose (Dec 30, shadow version 4): vetoes and ranking now compare Strong setups with each
other (brain.buying_stats); before, "Strong setups hurt" blocked every possible buy. Checked before re-recording: with
only that one change switched off, all trades, ledger lines, journal lines, plans and observations were still identical
to the old recording (0 differences), so every other fix of that day left this scenario alone. With it on: 17 trades
instead of 13, 3 vetoes instead of 69, and plans and observations unchanged."""
import json
import math
import os
import re
import tempfile
import unittest
from pathlib import Path

from tests import equivalence_scenario as sc

GOLDEN = Path(__file__).resolve().parent / "golden" / "milton_before_analyst.json"
NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?")


def differences(a, b, where="", out=None):
    """Where two snapshots differ. Strict on everything (stocks, times, plans, wording, counts), with ONE allowance:
    the last digit of rounding. A value exactly halfway (4.895 -> "+4.89" or "+4.90") can print either way on
    different computers (GitHub runs Python 3.12, the build computer 3.13), so numbers inside text may differ by at
    most 0.01, and stored numbers must agree to 9 significant digits. Found Dec 11: GitHub's Tests run failed on one
    lesson text ("+4.90%" vs "+4.89%") although every decision was identical."""
    out = [] if out is None else out
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            out.append(f"{where}: different fields")
        for k in set(a) & set(b):
            differences(a[k], b[k], f"{where}.{k}", out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{where}: {len(a)} vs {len(b)} items")
        for i, (x, y) in enumerate(zip(a, b)):
            differences(x, y, f"{where}[{i}]", out)
    elif isinstance(a, float) and isinstance(b, float):
        if not (math.isnan(a) and math.isnan(b)) and not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9):
            out.append(f"{where}: {a} vs {b}")
    elif isinstance(a, str) and isinstance(b, str) and a != b:
        na, nb = NUMBER.findall(a), NUMBER.findall(b)
        if NUMBER.sub("#", a) != NUMBER.sub("#", b) or len(na) != len(nb) or any(
                abs(float(x) - float(y)) > 0.0100001 for x, y in zip(na, nb)):
            out.append(f"{where}: {a[:80]!r} vs {b[:80]!r}")
    elif a != b:
        out.append(f"{where}: {a!r} vs {b!r}")
    return out


@unittest.skipIf(os.environ.get("MILTON_QUICK_TESTS") == "1", "long scenario: runs on every code change (tests.yml)")
class SameDecisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            cls.now = json.loads(json.dumps(sc.run(tmp), sort_keys=True, default=str))
            import pandas as pd
            cls.shadow = pd.read_csv(Path(tmp) / "data" / "shadows" / "trades.csv")
        cls.golden = json.loads(GOLDEN.read_text())

    def test_the_scenario_is_rich_enough_to_mean_something(self):
        t = self.golden["trades"]
        self.assertGreaterEqual(len(t), 10)
        self.assertGreater(sum(x["mode"] == "learning" for x in t), 3)
        self.assertGreater(" ".join(j["text"] for j in self.golden["journal"]).count("learned says"), 1)

    def test_shadow_a_replays_exactly_what_milton_really_did(self):
        """Shadow A (the evening replay of Milton's rules) must open the same stocks at the same minutes as the real
        sprints did, or comparing other shadows with A would be meaningless."""
        a = self.shadow[self.shadow["shadow"] == "A"]
        real = sorted((t["symbol"], t["opened_at"], t["plan_key"]) for t in self.golden["trades"])
        self.assertEqual(sorted(zip(a["symbol"], a["entry_time"], a["plan_key"])), real)

    def test_the_comparison_allows_only_last_digit_rounding(self):
        lesson = "Take profit after 56 min with the Wide swing plan (+4.89% after costs)."
        self.assertEqual(differences(lesson, lesson.replace("4.89", "4.90")), [])
        self.assertNotEqual(differences(lesson, lesson.replace("4.89", "4.92")), [])
        self.assertNotEqual(differences(lesson, lesson.replace("Wide swing", "Patient")), [])
        self.assertNotEqual(differences({"symbol": "S1"}, {"symbol": "S2"}), [])
        self.assertNotEqual(differences([1.0, 2.0], [1.0, 2.0000001]), [])
        self.assertEqual(differences([float("nan")], [float("nan")]), [])

    def test_identical_trades(self):
        self.assertEqual(differences(self.now["trades"], self.golden["trades"], "trades"), [])

    def test_identical_ledger(self):
        self.assertEqual(differences(self.now["ledger"], self.golden["ledger"], "ledger"), [])

    def test_identical_journal(self):
        self.assertEqual(differences(self.now["journal"], self.golden["journal"], "journal"), [])

    def test_identical_plans(self):
        self.assertEqual(differences(self.now["plans"], self.golden["plans"], "plans"), [])

    def test_identical_observations(self):
        self.assertEqual(differences(self.now["observations"], self.golden["observations"], "observations"), [])


if __name__ == "__main__":
    unittest.main()
