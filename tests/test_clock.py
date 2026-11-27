"""Tests for trading/clock.py: when Milton may buy, and when he must close everything (no position held overnight)."""
import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from trading import clock, settings

ET = ZoneInfo("America/New_York")
CFG = dict(settings.DEFAULTS)


def et(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=ET).astimezone(timezone.utc)


class Deadline(unittest.TestCase):
    def test_normal_day_uses_close_by(self):
        self.assertEqual(clock.deadline(et(2026, 11, 25, 11, 0), CFG).astimezone(ET).strftime("%H:%M"), "15:50")

    def test_early_close_day_moves_the_deadline_before_the_1pm_close(self):
        self.assertEqual(clock.deadline(et(2026, 11, 27, 11, 0), CFG).astimezone(ET).strftime("%H:%M"), "12:50")

    def test_closed_day_has_no_deadline(self):
        self.assertIsNone(clock.deadline(et(2026, 11, 26, 11, 0), CFG))      # Thanksgiving
        self.assertIsNone(clock.deadline(et(2026, 11, 28, 11, 0), CFG))      # Saturday


class MustFlatten(unittest.TestCase):
    def test_the_last_scheduled_run_of_the_day_closes_everything(self):
        # The workflow runs hourly at :37 UTC; the last run inside the session is 15:37 ET in winter AND summer.
        self.assertTrue(clock.must_flatten(et(2026, 12, 1, 15, 37), CFG))     # winter (EST)
        self.assertTrue(clock.must_flatten(et(2026, 7, 1, 15, 37), CFG))      # summer (EDT)

    def test_the_run_before_it_does_not(self):
        self.assertFalse(clock.must_flatten(et(2026, 12, 1, 14, 37), CFG))

    def test_a_late_start_of_the_last_run_still_closes_everything(self):
        self.assertTrue(clock.must_flatten(et(2026, 12, 1, 15, 52), CFG))

    def test_early_close_last_run(self):
        self.assertTrue(clock.must_flatten(et(2026, 11, 27, 12, 37), CFG))
        self.assertFalse(clock.must_flatten(et(2026, 11, 27, 11, 37), CFG))

    def test_after_the_close_or_on_a_closed_day_anything_still_open_must_go(self):
        self.assertTrue(clock.must_flatten(et(2026, 11, 25, 17, 0), CFG))
        self.assertTrue(clock.must_flatten(et(2026, 11, 26, 11, 0), CFG))


class CanBuy(unittest.TestCase):
    def test_normal_morning(self):
        self.assertTrue(clock.can_buy(et(2026, 11, 25, 10, 7), CFG)[0])

    def test_not_in_the_first_minutes(self):
        ok, why = clock.can_buy(et(2026, 11, 25, 9, 31), CFG)
        self.assertFalse(ok)
        self.assertIn("open", why)

    def test_last_buying_run_is_1437_and_the_cutoff_is_the_flatten_time(self):
        self.assertTrue(clock.can_buy(et(2026, 11, 25, 14, 37), CFG)[0])
        ok, why = clock.can_buy(et(2026, 11, 25, 14, 51), CFG)
        self.assertFalse(ok)
        self.assertIn("14:50", why)

    def test_early_close_cutoff_is_the_flatten_time(self):
        self.assertTrue(clock.can_buy(et(2026, 11, 27, 11, 37), CFG)[0])
        self.assertFalse(clock.can_buy(et(2026, 11, 27, 11, 51), CFG)[0])

    def test_closed_days_and_uncovered_years(self):
        self.assertFalse(clock.can_buy(et(2026, 11, 26, 11, 0), CFG)[0])
        self.assertFalse(clock.can_buy(et(2030, 3, 5, 11, 0), CFG)[0])


if __name__ == "__main__":
    unittest.main()
