"""The website's "data is old" alarm. The site is only republished after a plan, a sprint or a review, so a fixed
4-hour alarm fired during every normal sprint day (Dec 1). Each page now knows when its NEXT update is due, and the
alarm shows only if that time has passed by more than the grace period (GitHub often starts jobs 45+ minutes late)."""
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import build_site
import sample_data
from site_kit import kit
from trading import settings

ET = ZoneInfo("America/New_York")
CFG = dict(settings.DEFAULTS)
PLAN = {"date": "2026-12-01", "window": "midday", "end": "2026-12-01 18:35:00"}       # 13:35 New York time


def et(m, d, hh, mm):
    return datetime(2026, m, d, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def hm(dt):
    return dt.astimezone(ET).strftime("%a %m-%d %H:%M")


class ExpectedNext(unittest.TestCase):
    def test_after_the_plan_the_next_update_is_the_end_of_the_sprint(self):
        self.assertEqual(hm(build_site.next_update(et(12, 1, 7, 51), PLAN, CFG)), "Tue 12-01 13:35")

    def test_after_the_sprint_it_is_the_evening_review(self):
        self.assertEqual(hm(build_site.next_update(et(12, 1, 13, 40), PLAN, CFG)), "Tue 12-01 16:20")

    def test_after_the_review_it_is_tomorrows_plan(self):
        self.assertEqual(hm(build_site.next_update(et(12, 1, 16, 25), PLAN, CFG)), "Wed 12-02 07:02")

    def test_friday_evening_waits_for_monday(self):
        self.assertEqual(hm(build_site.next_update(et(12, 4, 16, 25), None, CFG)), "Mon 12-07 07:02")

    def test_holidays_are_skipped(self):
        self.assertEqual(hm(build_site.next_update(et(11, 25, 16, 25), None, CFG)), "Fri 11-27 07:02")   # Thanksgiving

    def test_no_plan_yet_on_a_market_morning(self):
        self.assertEqual(hm(build_site.next_update(et(12, 1, 5, 0), None, CFG)), "Tue 12-01 07:02")


class DuringTheSprint(unittest.TestCase):
    PLAN = {"date": "2026-12-01", "window": "midday", "start": "2026-12-01 16:35:00", "end": "2026-12-01 18:35:00"}

    def test_while_milton_trades_the_next_update_is_15_minutes_away(self):
        self.assertEqual(hm(build_site.next_update(et(12, 1, 12, 0), self.PLAN, CFG)), "Tue 12-01 12:15")

    def test_never_later_than_the_end_of_the_sprint(self):
        self.assertEqual(hm(build_site.next_update(et(12, 1, 13, 30), self.PLAN, CFG)), "Tue 12-01 13:35")

    def test_the_header_says_live_only_during_the_sprint(self):
        import json, os
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            data.mkdir()
            from tests.fakes import FakeConfirm
            from tests.test_paper_trader import UNI, market
            from trading import paper_trader
            old = os.getcwd()
            os.chdir(tmp)
            try:
                paper_trader.run(et(12, 1, 10, 30), fetch=market(day=datetime(2026, 12, 1).date()), confirm=FakeConfirm(), universe=UNI)
                Path("data/day_plan.json").write_text(json.dumps(self.PLAN))
                build_site.build(out=Path("site"), data_dir=Path("data"), now=et(12, 1, 12, 0))
                live = Path("site/results.html").read_text()
                build_site.build(out=Path("site"), data_dir=Path("data"), now=et(12, 1, 14, 0))
                after = Path("site/results.html").read_text()
            finally:
                build_site.d = sample_data
                os.chdir(old)
        self.assertIn("LIVE", live)
        self.assertIn("Milton is trading", live)
        self.assertIn("updates every 15 min", live)
        self.assertNotIn("Milton is trading", after)


class OnThePage(unittest.TestCase):
    def test_every_page_carries_the_expected_time_and_the_alarm_uses_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            build_site.build(out=Path(tmp) / "site", data_dir=Path(tmp) / "data", now=et(12, 1, 16, 25))
            page = (Path(tmp) / "site" / "brain.html").read_text()
        due = build_site.next_update(et(12, 1, 16, 25), getattr(sample_data, "PLAN", None), CFG)
        self.assertIn(f'data-next="{(due + build_site.LATE_GRACE).strftime("%Y-%m-%dT%H:%M:%SZ")}"', page)
        self.assertIn("next update expected by", page)
        self.assertIn("update is late", page)
        self.assertIn("data-next", kit.JS)
        self.assertNotIn("4*3600*1000", kit.JS)                    # the old fixed 4-hour alarm is gone

    def test_the_updated_time_is_the_build_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            build_site.build(out=Path(tmp) / "site", data_dir=Path(tmp) / "data", now=et(12, 1, 16, 25))
            page = (Path(tmp) / "site" / "index.html").read_text()
        self.assertIn('data-t="2026-12-01T21:25:00Z"', page)


if __name__ == "__main__":
    unittest.main()
