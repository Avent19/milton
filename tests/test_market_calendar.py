"""Calendar tests. Holiday and early-close dates come from the NYSE Group announcement (Dec 23, 2025)."""
import unittest
from datetime import date, datetime, timezone

from datafeeds import market_calendar as mc


def utc(y, m, d, h, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=timezone.utc)


HOLIDAYS_2026 = [date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3), date(2026, 5, 25),
                 date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25)]
HOLIDAYS_2027 = [date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26), date(2027, 5, 31),
                 date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6), date(2027, 11, 25), date(2027, 12, 24)]


class SessionTests(unittest.TestCase):
    def test_normal_day_is_930_to_1600_eastern(self):
        o, c = mc.session(date(2026, 11, 25))            # a Wednesday
        self.assertEqual((o.hour, o.minute, c.hour, c.minute), (9, 30, 16, 0))

    def test_thanksgiving_2026_is_closed(self):
        self.assertIsNone(mc.session(date(2026, 11, 26)))

    def test_day_after_thanksgiving_closes_at_1pm(self):
        o, c = mc.session(date(2026, 11, 27))
        self.assertEqual((c.hour, c.minute), (13, 0))
        self.assertEqual((o.hour, o.minute), (9, 30))

    def test_christmas_eve_2026_and_day_after_thanksgiving_2027_close_early(self):
        self.assertEqual(mc.session(date(2026, 12, 24))[1].hour, 13)
        self.assertEqual(mc.session(date(2027, 11, 26))[1].hour, 13)

    def test_weekends_are_closed(self):
        self.assertIsNone(mc.session(date(2026, 11, 28)))   # Saturday
        self.assertIsNone(mc.session(date(2026, 11, 29)))   # Sunday

    def test_every_2026_and_2027_holiday_is_closed(self):
        for d in HOLIDAYS_2026 + HOLIDAYS_2027:
            self.assertIsNone(mc.session(d), d)

    def test_open_time_converts_correctly_in_winter_and_summer(self):
        winter = mc.session(date(2026, 11, 25))[0].astimezone(timezone.utc)
        summer = mc.session(date(2026, 7, 1))[0].astimezone(timezone.utc)
        self.assertEqual((winter.hour, winter.minute), (14, 30))   # EST = UTC-5
        self.assertEqual((summer.hour, summer.minute), (13, 30))   # EDT = UTC-4

    def test_year_outside_the_calendar_raises_instead_of_guessing(self):
        with self.assertRaises(mc.CalendarNotCovered):
            mc.session(date(2028, 3, 1))
        with self.assertRaises(mc.CalendarNotCovered):
            mc.session(date(2025, 3, 3))


class ProbeWindowTests(unittest.TestCase):
    """The probe only runs from 2 minutes after the open until 4 minutes before the close."""

    def test_mid_morning_is_allowed(self):
        ok, _ = mc.probe_window(utc(2026, 11, 25, 15, 0))
        self.assertTrue(ok)

    def test_first_two_minutes_are_skipped(self):
        self.assertFalse(mc.probe_window(utc(2026, 11, 25, 14, 31))[0])
        self.assertTrue(mc.probe_window(utc(2026, 11, 25, 14, 32))[0])

    def test_last_four_minutes_are_skipped(self):
        self.assertTrue(mc.probe_window(utc(2026, 11, 25, 20, 56))[0])
        self.assertFalse(mc.probe_window(utc(2026, 11, 25, 20, 57))[0])

    def test_early_close_day_uses_the_early_close(self):
        self.assertTrue(mc.probe_window(utc(2026, 11, 27, 17, 30))[0])    # 12:30 ET
        self.assertFalse(mc.probe_window(utc(2026, 11, 27, 17, 57))[0])   # 12:57 ET
        self.assertFalse(mc.probe_window(utc(2026, 11, 27, 19, 0))[0])    # 14:00 ET, already closed

    def test_holiday_and_weekend_are_refused(self):
        ok, why = mc.probe_window(utc(2026, 11, 26, 15, 0))
        self.assertFalse(ok)
        self.assertIn("closed", why.lower())
        self.assertFalse(mc.probe_window(utc(2026, 11, 28, 15, 0))[0])

    def test_summer_time(self):
        self.assertTrue(mc.probe_window(utc(2026, 7, 1, 13, 35))[0])      # 9:35 EDT
        self.assertFalse(mc.probe_window(utc(2026, 7, 1, 13, 31))[0])

    def test_unknown_year_is_refused_with_a_clear_reason(self):
        ok, why = mc.probe_window(utc(2028, 3, 1, 15, 0))
        self.assertFalse(ok)
        self.assertIn("calendar", why.lower())

    def test_naive_datetime_is_rejected(self):
        with self.assertRaises(ValueError):
            mc.probe_window(datetime(2026, 11, 25, 15, 0))



class TradeWindow(unittest.TestCase):
    def utc(self, *a):
        return datetime(*a, tzinfo=timezone.utc)

    def test_open_day_from_the_open_until_45_minutes_after_the_close(self):
        self.assertFalse(mc.trade_window(self.utc(2026, 11, 25, 14, 31))[0])   # 9:31 ET
        self.assertTrue(mc.trade_window(self.utc(2026, 11, 25, 14, 33))[0])
        self.assertTrue(mc.trade_window(self.utc(2026, 11, 25, 21, 40))[0])    # 4:40 p.m. ET
        self.assertFalse(mc.trade_window(self.utc(2026, 11, 25, 21, 50))[0])

    def test_closed_days_and_unknown_years(self):
        self.assertFalse(mc.trade_window(self.utc(2026, 11, 26, 16, 0))[0])
        self.assertFalse(mc.trade_window(self.utc(2031, 3, 4, 16, 0))[0])


if __name__ == "__main__":
    unittest.main()
