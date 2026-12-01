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
                            review=f.review, trade_once=f.trade_once, output=self.out, manual=manual,
                            time_now=lambda: now)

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


class GeminiReview(Phases):
    def test_the_sprint_check_uses_the_time_after_planning_not_the_start_time(self):
        Path("data/day_plan.json").unlink(missing_ok=True)
        later = et(8, 36)                                       # planning took 2 minutes: now inside "start - 60 min"
        f = self.f
        ph = main.run_day(et(8, 34), cfg=dict(settings.DEFAULTS), collect=f.collect, plan=f.plan, sprint=f.sprint,
                          review=f.review, trade_once=f.trade_once, output=self.out, time_now=lambda: later)
        self.assertEqual(ph, "sprint")
        self.assertEqual(f.calls[-1], ("sprint", "09:35", "11:35"))

    def test_a_failed_save_is_reported_in_the_journal(self):
        alerts = []

        class Done:
            returncode = 1
        ok = main.save_progress(run=lambda *a, **k: Done(), alert=lambda text, now: alerts.append(text),
                                environ={"MILTON_SAVE": "1"})
        self.assertFalse(ok)
        self.assertIn("could not save", alerts[0])

    def test_a_good_save_says_nothing(self):
        alerts = []

        class Done:
            returncode = 0
        self.assertTrue(main.save_progress(run=lambda *a, **k: Done(), alert=lambda t, n: alerts.append(t),
                                           environ={"MILTON_SAVE": "1"}))
        self.assertEqual(alerts, [])


class LivePublish(unittest.TestCase):
    ENV = {"CF_TOKEN": "tok-secret", "CF_ACCOUNT": "acct-1", "CF_PROJECT": "milton-trading", "PATH": "/usr/bin"}

    def setUp(self):
        self.calls, self.alerts, self.built = [], [], []

    def fake_run(self, code):
        class Done:
            returncode = code
            stdout, stderr = "Deployment complete", ""
        def run(cmd, **kw):
            self.calls.append((cmd, kw))
            return Done()
        return run

    def go(self, code=0, env=None, state=None):
        return main.publish_live(run=self.fake_run(code), build=lambda: self.built.append(1), environ=env or self.ENV,
                                 alert=lambda text, now: self.alerts.append(text), state=state if state is not None else {})

    def test_builds_then_deploys_with_the_pinned_wrangler_and_the_keys_only_in_the_environment(self):
        self.assertTrue(self.go())
        self.assertEqual(self.built, [1])
        cmd, kw = self.calls[0]
        self.assertEqual(cmd, ["npx", "--yes", "wrangler@4.163.0", "pages", "deploy", "site",
                               "--project-name=milton-trading", "--branch=main", "--commit-dirty=true"])
        self.assertNotIn("tok-secret", " ".join(cmd))                      # never on the command line
        self.assertEqual((kw["env"]["CLOUDFLARE_API_TOKEN"], kw["env"]["CLOUDFLARE_ACCOUNT_ID"]), ("tok-secret", "acct-1"))

    def test_no_cloudflare_secrets_means_no_live_publish(self):
        self.assertFalse(self.go(env={"PATH": "/usr/bin"}))
        self.assertEqual((self.calls, self.built, self.alerts), ([], [], []))

    def test_a_failed_publish_is_reported_once_per_sprint(self):
        state = {}
        self.assertFalse(self.go(code=1, state=state))
        self.assertFalse(self.go(code=1, state=state))
        self.assertEqual(len(self.alerts), 1)
        self.assertIn("live website update failed", self.alerts[0])
        self.assertNotIn("tok-secret", self.alerts[0])


class PlanCrashSafetyNet(Phases):
    def test_a_crashing_plan_falls_back_to_a_simple_plan_and_still_sprints(self):
        def broken_plan(now, news_ok, **kw):
            raise ValueError("planner bug")
        f = self.f
        ph = main.run_day(et(9, 40), cfg=dict(settings.DEFAULTS), collect=f.collect, plan=broken_plan, sprint=f.sprint,
                          review=f.review, trade_once=f.trade_once, output=self.out, time_now=lambda: et(9, 40))
        self.assertEqual(ph, "sprint")
        self.assertEqual(f.calls[-1], ("sprint", "09:35", "11:35"))             # default window, still trading
        saved = json.loads(Path("data/day_plan.json").read_text())
        self.assertEqual((saved["window"], saved["rule"], saved["focus"]), ("open", "backup plan", []))
        self.assertIn("planner bug", saved["why"])
        journal = Path("data/journal.csv").read_text()
        self.assertIn("could not write its plan", journal)


if __name__ == "__main__":
    unittest.main()
