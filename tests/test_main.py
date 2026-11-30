"""Tests for main.py: each GitHub run figures out its phase (scout / sprint / review / idle) and does only that."""
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import main
from trading import settings

ET = ZoneInfo("America/New_York")


def et(hh, mm):
    return datetime(2026, 12, 1, hh, mm, tzinfo=ET).astimezone(timezone.utc)


class Fakes:
    def __init__(self):
        self.calls = []

    def scout(self, now, **kw):
        self.calls.append("scout")
        plan = {"date": "2026-12-01", "window": "open", "news": {"AAA": 1}, "news_ok": True}
        Path("data/day_plan.json").write_text(__import__("json").dumps(plan))
        return plan

    def sprint(self, start, end, **kw):
        self.calls.append(("sprint", start.astimezone(ET).strftime("%H:%M"), end.astimezone(ET).strftime("%H:%M")))
        return 41

    def review(self, now, **kw):
        self.calls.append("review")
        return {"days": ["2026-12-01"]}

    def trade_once(self, now, **kw):
        self.calls.append("once")


class Phases(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()
        self.f = Fakes()
        self.out = Path("gh_output")

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()

    def go(self, now, manual=False):
        return main.run_day(now, cfg=dict(settings.DEFAULTS), scout=self.f.scout, sprint=self.f.sprint,
                            review=self.f.review, trade_once=self.f.trade_once, output=self.out, manual=manual)

    def test_scout_then_straight_into_the_sprint_when_it_is_close(self):
        self.assertEqual(self.go(et(8, 45)), "sprint")
        self.assertEqual(self.f.calls, ["scout", ("sprint", "09:35", "11:35")])
        self.assertIn("phase=sprint", self.out.read_text())

    def test_early_scout_only(self):
        self.assertEqual(self.go(et(7, 40)), "scout")
        self.assertEqual(self.f.calls, ["scout"])

    def test_review_after_the_close(self):
        self.assertEqual(self.go(et(16, 20)), "review")
        self.assertEqual(self.f.calls, ["review"])

    def test_idle_does_nothing_on_a_schedule(self):
        self.assertEqual(self.go(et(12, 30)), "idle")
        self.assertEqual(self.f.calls, [])

    def test_a_manual_run_while_idle_manages_open_positions_only(self):
        self.assertEqual(self.go(et(12, 30), manual=True), "idle")
        self.assertEqual(self.f.calls, ["once"])


if __name__ == "__main__":
    unittest.main()
