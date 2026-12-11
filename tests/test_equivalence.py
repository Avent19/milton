"""Equivalence test: the analyst/fact-sheet refactor (and anything after it) must not change a single decision of
the current Milton. tests/golden/milton_before_analyst.json was recorded by running tests/equivalence_scenario.py on
the code BEFORE the refactor (8 market days: plans with news and focus lists, sprints every 3 minutes, reviews,
practice -> learning mode, vetoes, exit-plan choices). Every trade, ledger line, journal line, plan and observation
must come out identical.

RE-RECORDED ONCE, on purpose (Dec 11, outside review): paper_trader.last_price() no longer reads a bar that opens
exactly at the check time (same rule as the scanner). Checked before re-recording: all 13 trades kept the same stock,
times, exit plan, entry fill and reason; only one end-of-sprint sale price, the SPY comparison values (one bar earlier),
the lesson texts that quote them, and the cash balances after that sale changed. Never re-record to make a failing
test pass without that kind of check."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from tests import equivalence_scenario as sc

GOLDEN = Path(__file__).resolve().parent / "golden" / "milton_before_analyst.json"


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
        self.assertGreater(" ".join(j["text"] for j in self.golden["journal"]).count("learned says"), 10)

    def test_shadow_a_replays_exactly_what_milton_really_did(self):
        """Shadow A (the evening replay of Milton's rules) must open the same stocks at the same minutes as the real
        sprints did, or comparing other shadows with A would be meaningless."""
        a = self.shadow[self.shadow["shadow"] == "A"]
        real = sorted((t["symbol"], t["opened_at"], t["plan_key"]) for t in self.golden["trades"])
        self.assertEqual(sorted(zip(a["symbol"], a["entry_time"], a["plan_key"])), real)

    def test_identical_trades(self):
        self.assertEqual(self.now["trades"], self.golden["trades"])

    def test_identical_ledger(self):
        self.assertEqual(self.now["ledger"], self.golden["ledger"])

    def test_identical_journal(self):
        self.assertEqual(self.now["journal"], self.golden["journal"])

    def test_identical_plans(self):
        self.assertEqual(self.now["plans"], self.golden["plans"])

    def test_identical_observations(self):
        self.assertEqual(self.now["observations"], self.golden["observations"])


if __name__ == "__main__":
    unittest.main()
