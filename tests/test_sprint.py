"""Tests for trading/sprint.py: the sprint windows, how Milton picks one, what phase of the day it is, and the loop."""
import unittest
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from trading import settings, sprint

ET = ZoneInfo("America/New_York")
CFG = dict(settings.DEFAULTS)


def et(y, m, d, hh, mm, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=ET).astimezone(timezone.utc)


def hm(dt):
    return dt.astimezone(ET).strftime("%H:%M")


class Windows(unittest.TestCase):
    def test_three_two_hour_windows_on_a_normal_day(self):
        b = {w: sprint.bounds(w, date(2026, 12, 1), CFG) for w in sprint.WINDOWS}
        self.assertEqual({w: (hm(s), hm(e)) for w, (s, e) in b.items()},
                         {"open": ("09:35", "11:35"), "midday": ("11:35", "13:35"), "close": ("13:45", "15:45")})

    def test_early_close_day_cuts_windows_before_the_deadline(self):
        d = date(2026, 11, 27)
        self.assertEqual(tuple(map(hm, sprint.bounds("open", d, CFG))), ("09:35", "11:35"))
        self.assertEqual(tuple(map(hm, sprint.bounds("midday", d, CFG))), ("11:35", "12:50"))
        self.assertIsNone(sprint.bounds("close", d, CFG))

    def test_closed_day_has_no_windows(self):
        self.assertIsNone(sprint.bounds("open", date(2026, 11, 26), CFG))

    def test_window_of_a_time(self):
        self.assertEqual(sprint.window_of(et(2026, 12, 1, 10, 0), CFG), "open")
        self.assertEqual(sprint.window_of(et(2026, 12, 1, 13, 40), CFG), None)       # the gap between windows
        self.assertEqual(sprint.window_of(et(2026, 12, 1, 15, 0), CFG), "close")


def obs(rows):
    """rows: (date, window, bucket, balanced return)."""
    return pd.DataFrame([{"date": d, "window": w, "bucket": b, "r_balanced": r} for d, w, b, r in rows])


class Choosing(unittest.TestCase):
    def days(self, n, open_r, close_r):
        rows = []
        for i in range(n):
            d = str(date(2026, 11, 2) + timedelta(days=i))
            for j in range(4):
                wig = 0.1 if (i + j) % 2 else -0.1
                rows += [(d, "open", "STRONGER", open_r + wig), (d, "close", "STRONGER", close_r + wig),
                         (d, "midday", "STRONGER", 0.0 + wig), (d, "close", "WEAK", 9.9)]     # WEAK never counts
        return obs(rows)

    def test_no_evidence_means_the_default_open_window(self):
        w, why = sprint.choose_window(sprint.window_stats(pd.DataFrame()), CFG)
        self.assertEqual(w, "open")
        self.assertIn("not enough evidence", why)

    def test_the_best_cautious_window_wins_once_there_is_evidence(self):
        stats = sprint.window_stats(self.days(8, open_r=-0.4, close_r=0.6))
        self.assertAlmostEqual(stats["close"]["mean"], 0.6, places=6)
        self.assertEqual(stats["close"]["days"], 8)
        w, why = sprint.choose_window(stats, CFG)
        self.assertEqual(w, "close")
        self.assertIn("best so far", why)

    def test_too_few_days_is_still_the_default(self):
        w, _ = sprint.choose_window(sprint.window_stats(self.days(3, -0.4, 0.6)), CFG)
        self.assertEqual(w, "open")

    def test_a_window_that_does_not_exist_today_is_never_chosen(self):
        stats = sprint.window_stats(self.days(8, open_r=-0.4, close_r=0.6))
        w, _ = sprint.choose_window(stats, CFG, day=date(2026, 11, 27))            # early close: no "close" window
        self.assertIn(w, ("open", "midday"))


class Phase(unittest.TestCase):
    PLAN = {"date": "2026-12-01", "window": "open"}

    def test_before_the_open_is_scouting(self):
        self.assertEqual(sprint.phase(et(2026, 12, 1, 8, 40), None, set(), CFG), "scout")

    def test_scouting_happens_once(self):
        self.assertEqual(sprint.phase(et(2026, 12, 1, 9, 5), self.PLAN, set(), CFG), "sprint")

    def test_sprint_starts_up_to_an_hour_early_and_waits(self):
        self.assertEqual(sprint.phase(et(2026, 12, 1, 8, 40), self.PLAN, set(), CFG), "sprint")
        self.assertEqual(sprint.phase(et(2026, 12, 1, 11, 0), self.PLAN, set(), CFG), "sprint")

    def test_after_the_window_it_is_idle_until_the_close(self):
        self.assertEqual(sprint.phase(et(2026, 12, 1, 12, 5), self.PLAN, set(), CFG), "idle")

    def test_after_the_close_is_review_once(self):
        self.assertEqual(sprint.phase(et(2026, 12, 1, 16, 20), self.PLAN, set(), CFG), "review")
        self.assertEqual(sprint.phase(et(2026, 12, 1, 16, 20), self.PLAN, {"2026-12-01"}, CFG), "idle")

    def test_no_plan_by_sprint_time_still_sprints_with_the_default(self):
        self.assertEqual(sprint.phase(et(2026, 12, 1, 9, 40), None, set(), CFG), "sprint")

    def test_closed_days_are_idle(self):
        self.assertEqual(sprint.phase(et(2026, 11, 26, 9, 40), None, set(), CFG), "idle")
        self.assertEqual(sprint.phase(et(2026, 11, 28, 16, 20), None, set(), CFG), "idle")


class Loop(unittest.TestCase):
    def fake(self, start_at):
        t = [start_at]
        calls, saves, sleeps = [], [], []

        def now():
            return t[0]

        def sleep(s):
            sleeps.append(s)
            t[0] += timedelta(seconds=s)

        def run(at, flatten=False):
            calls.append((hm(at), flatten))
            t[0] += timedelta(seconds=20)                  # each check takes 20 seconds

        return now, sleep, run, (lambda: saves.append(hm(t[0]))), calls, saves

    def test_waits_for_the_start_checks_every_3_minutes_then_closes_at_the_end(self):
        s, e = et(2026, 12, 1, 9, 35), et(2026, 12, 1, 11, 35)
        now, sleep, run, save, calls, saves = self.fake(et(2026, 12, 1, 9, 12))
        n = sprint.run_sprint(s, e, now=now, sleep=sleep, run=run, save=save, every_min=3, save_every_min=30)
        self.assertEqual(calls[0], ("09:35", False))
        self.assertEqual(calls[1], ("09:38", False))
        self.assertEqual(calls[-1], ("11:35", True))                        # the final check closes everything
        self.assertEqual(n, 41)                                              # 40 checks + the final one
        self.assertEqual(len(saves), 4)                                      # progress saved every 30 minutes

    def test_a_late_start_sprints_for_what_is_left(self):
        s, e = et(2026, 12, 1, 9, 35), et(2026, 12, 1, 11, 35)
        now, sleep, run, save, calls, _ = self.fake(et(2026, 12, 1, 11, 20))
        sprint.run_sprint(s, e, now=now, sleep=sleep, run=run, save=save, every_min=3, save_every_min=30)
        self.assertEqual(calls[0], ("11:20", False))
        self.assertEqual(calls[-1], ("11:35", True))

    def test_starting_after_the_end_only_closes_leftovers(self):
        s, e = et(2026, 12, 1, 9, 35), et(2026, 12, 1, 11, 35)
        now, sleep, run, save, calls, _ = self.fake(et(2026, 12, 1, 11, 50))
        sprint.run_sprint(s, e, now=now, sleep=sleep, run=run, save=save, every_min=3, save_every_min=30)
        self.assertEqual(calls, [("11:50", True)])

    def test_a_crash_in_one_check_does_not_stop_the_sprint(self):
        s, e = et(2026, 12, 1, 9, 35), et(2026, 12, 1, 9, 45)
        now, sleep, run, save, calls, _ = self.fake(s)
        boom = {"n": 0}

        def flaky(at, flatten=False):
            boom["n"] += 1
            if boom["n"] == 2:
                raise RuntimeError("yahoo hiccup")
            run(at, flatten)
        errors = []
        sprint.run_sprint(s, e, now=now, sleep=sleep, run=flaky, save=save, every_min=3, save_every_min=30,
                          on_error=errors.append)
        self.assertEqual(len(errors), 1)
        self.assertTrue(calls[-1][1])


if __name__ == "__main__":
    unittest.main()
