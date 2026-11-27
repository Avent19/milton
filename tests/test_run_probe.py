"""Tests for run_probe.py, the small script the GitHub workflow calls."""
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import run_probe
from datafeeds import probe


class RunProbeScriptTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_check_says_open_or_closed_and_writes_the_github_output_file(self):
        out = self.dir / "gh_output"
        self.assertTrue(run_probe.check(datetime(2026, 11, 25, 15, 0, tzinfo=timezone.utc), out))
        self.assertFalse(run_probe.check(datetime(2026, 11, 26, 15, 0, tzinfo=timezone.utc), out))
        self.assertEqual(out.read_text(), "open=true\ntrade=true\nprobe=true\nopen=false\ntrade=false\nprobe=false\n")

    def test_the_probe_runs_once_an_hour_to_save_free_minutes(self):
        out = self.dir / "gh_output"
        run_probe.check(datetime(2026, 11, 25, 15, 7, tzinfo=timezone.utc), out)     # the :07 run measures
        run_probe.check(datetime(2026, 11, 25, 15, 37, tzinfo=timezone.utc), out)    # the :37 run does not
        self.assertEqual(out.read_text(), "open=true\ntrade=true\nprobe=true\nopen=true\ntrade=true\nprobe=false\n")

    def test_trade_stays_true_after_the_close_so_a_late_run_can_still_close_positions(self):
        out = self.dir / "gh_output"
        self.assertFalse(run_probe.check(datetime(2026, 11, 25, 21, 20, tzinfo=timezone.utc), out))   # 4:20 p.m. ET
        self.assertEqual(out.read_text(), "open=false\ntrade=true\nprobe=false\n")

    def test_check_works_without_an_output_file(self):
        self.assertFalse(run_probe.check(datetime(2026, 11, 28, 15, 0, tzinfo=timezone.utc), None))

    def test_measure_when_closed_writes_nothing(self):
        log = self.dir / "data" / "quote_age_log.csv"
        ran = run_probe.measure(datetime(2026, 11, 26, 15, 0, tzinfo=timezone.utc), log, sources={})
        self.assertFalse(ran)
        self.assertFalse(log.exists())

    def test_measure_when_open_uses_the_given_sources(self):
        log = self.dir / "data" / "quote_age_log.csv"
        t = [1_800_000_000.0]
        src = {"s": probe.Source(lambda sym: (1.0, t[0] - 2), None)}
        ran = run_probe.measure(datetime(2026, 11, 25, 15, 0, tzinfo=timezone.utc), log, sources=src,
                                symbols=["AAA"], rounds=1, clock=lambda: t[0], sleep=lambda s: None, pause_s=0)
        self.assertTrue(ran)
        self.assertEqual(len(log.read_text().splitlines()), 2)       # header + one row


if __name__ == "__main__":
    unittest.main()
