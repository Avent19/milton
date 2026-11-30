"""Tests for main.py: each GitHub run works out its phase (collect / plan / sprint / review / idle) and does only that."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import main
from trading import settings

ET = ZoneInfo("America/New_York")


def et(hh, mm, d=1):
    return datetime(2026, 12, d, hh, mm, tzinfo=ET).astimezone(timezone.utc)


class Fakes:
    def __init__(self):
        self.calls = []

    def collect(self, now, **kw):
        self.calls.append("collect")
        return {"status": "ok", "new": 3, "failed": 0}

    def plan(self, now, news_ok, **kw):
        self.calls.append(("plan", news_ok))
        plan = {"date": "2026-12-01", "window": "open", "focus": [{"symbol": "AAA"}], "news": {}, "news_ok": news_ok}
        Path("data/day_plan.json").write_text(json.dumps(plan))
        return plan

    def sprint(self, start, end, **kw):
        self.calls.append(("sprint", start.astimezone(ET).strftime("%H:%M"), end.astimezone(ET).strftime("%H:%M")))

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
        f = self.f
        return main.run_day(now, cfg=dict(settings.DEFAULTS), collect=f.collect, plan=f.plan, sprint=f.sprint,
                            review=f.review, trade_once=f.trade_once, output=self.out, manual=manual)

    def test_overnight_collects_news(self):
        self.assertEqual(self.go(et(0, 7)), "collect")
        self.assertEqual(self.f.calls, ["collect"])

    def test_plan_collects_the_latest_news_first(self):
        self.assertEqual(self.go(et(7, 2)), "plan")
        self.assertEqual(self.f.calls, ["collect", ("plan", True)])
        self.assertIn("phase=plan", self.out.read_text())

    def test_a_late_plan_goes_straight_into_the_sprint(self):
        self.assertEqual(self.go(et(9, 40)), "sprint")
        self.assertEqual(self.f.calls, ["collect", ("plan", True), ("sprint", "09:35", "11:35")])

    def test_review_then_evening_news(self):
        self.assertEqual(self.go(et(16, 20)), "review")
        self.assertEqual(self.f.calls, ["review", "collect"])

    def test_idle_does_nothing_on_a_schedule(self):
        Path("data/day_plan.json").write_text(json.dumps({"date": "2026-12-01", "window": "open"}))
        self.assertEqual(self.go(et(12, 30)), "idle")
        self.assertEqual(self.f.calls, [])

    def test_a_manual_run_while_idle_manages_open_positions_only(self):
        Path("data/day_plan.json").write_text(json.dumps({"date": "2026-12-01", "window": "open"}))
        self.assertEqual(self.go(et(12, 30), manual=True), "idle")
        self.assertEqual(self.f.calls, ["once"])


if __name__ == "__main__":
    unittest.main()
