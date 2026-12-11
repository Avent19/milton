"""The shadow dry run (shadow_dryrun.py): replays recent real days in a COPY of data/, checks every account is
isolated, builds the website, and never touches the real data folder."""
import os
import tempfile
import unittest
from pathlib import Path

import shadow_dryrun
from tests.fakes import FakeMarket
from tests.test_shadow import DAY, PLAN, UNI, at, market
import json


class DryRun(unittest.TestCase):
    def test_replays_checks_and_builds_without_touching_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.getcwd()
            os.chdir(tmp)
            try:
                Path("data/plans").mkdir(parents=True)
                Path(f"data/plans/{DAY}.json").write_text(json.dumps(PLAN))
                before = sorted(str(p) for p in Path("data").rglob("*"))
                m = market()
                out = shadow_dryrun.run(at(18, 0), fetch=FakeMarket(m["bars"], m["daily"]), universe=UNI,
                                        work=Path(tmp) / "work")
                after = sorted(str(p) for p in Path("data").rglob("*"))
            finally:
                os.chdir(old)
        self.assertEqual(before, after)                                # the real data folder is untouched
        self.assertEqual(out["days"], [str(DAY)])
        self.assertEqual(out["problems"], [])
        self.assertTrue(out["site_built"])
        self.assertIn("A", out["summary"])
        self.assertEqual(out["summary"]["F"]["trades"], 0)


if __name__ == "__main__":
    unittest.main()
