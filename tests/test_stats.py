"""Stats tests: hand-made log files in an empty temp folder, expected numbers worked out by hand."""
import csv
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from datafeeds import probe, stats


def make_row(source, kind, symbol="AAA", rnd=1, age=None, price=None, run_at="2026-11-25 15:00:00",
             fetched="2026-11-25 15:00:10"):
    r = dict.fromkeys(probe.FIELDS, "")
    r.update(run_at=run_at, round=rnd, symbol=symbol, source=source, kind=kind, fetched_at_utc=fetched,
             age_seconds="" if age is None else age, price="" if price is None else price)
    return r


def write_log(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=probe.FIELDS)
        w.writeheader()
        w.writerows(rows)


SAMPLE = [
    make_row("yfinance", "ok", "AAA", 1, age=2, price=100),
    make_row("yfinance", "ok", "BBB", 1, age=4, price=200),
    make_row("yfinance", "ok", "AAA", 2, age=6, price=100),
    make_row("yfinance", "failed", "BBB", 2),
    make_row("yfinance", "rate_limited", "AAA", 3),
    make_row("stooq", "ok", "AAA", 1, age=100, price=101),
    make_row("stooq", "ok", "BBB", 1, age=300, price=200),
    make_row("finnhub", "not_configured"),
]


class StatsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "data" / "quote_age_log.csv"

    def tearDown(self):
        self._tmp.cleanup()

    def by_name(self, rows):
        return {s["name"]: s for s in stats.per_source(rows)}

    def test_missing_file_and_header_only_file_give_no_rows(self):
        self.assertEqual(stats.load_log(self.path), [])
        write_log(self.path, [])
        self.assertEqual(stats.load_log(self.path), [])

    def test_damaged_lines_are_skipped_not_fatal(self):
        write_log(self.path, [make_row("yfinance", "ok", age=2, price=1)])
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("2026-11-25 15:00:00,1,AAA,yfin")             # half-written line from a cancelled run
        rows = stats.load_log(self.path)
        self.assertEqual(len(rows), 1)

    def test_all_four_sources_always_listed_in_display_order(self):
        s = stats.per_source([])
        self.assertEqual([x["name"] for x in s], ["yfinance", "finnhub", "twelvedata", "stooq"])
        self.assertEqual([x["label"] for x in s], ["yfinance", "Finnhub", "Twelve Data", "Stooq"])
        self.assertTrue(all(x["requests"] == 0 and x["last_run"] is None for x in s))

    def test_counts_average_and_worst_age(self):
        write_log(self.path, SAMPLE)
        s = self.by_name(stats.load_log(self.path))
        y = s["yfinance"]
        self.assertEqual((y["requests"], y["ok"], y["rate_limited"], y["failed"]), (5, 3, 1, 1))
        self.assertAlmostEqual(y["avg_age"], 4.0)
        self.assertEqual(y["worst_age"], 6.0)
        st = s["stooq"]
        self.assertEqual((st["requests"], st["ok"]), (2, 2))
        self.assertAlmostEqual(st["avg_age"], 200.0)
        self.assertEqual(st["worst_age"], 300.0)

    def test_failed_requests_do_not_pollute_the_age_numbers(self):
        write_log(self.path, [make_row("yfinance", "ok", age=10), make_row("yfinance", "failed", age=9999)])
        self.assertAlmostEqual(self.by_name(stats.load_log(self.path))["yfinance"]["avg_age"], 10.0)

    def test_untouched_source_has_no_numbers(self):
        write_log(self.path, SAMPLE)
        t = self.by_name(stats.load_log(self.path))["twelvedata"]
        self.assertEqual((t["requests"], t["avg_age"], t["worst_age"], t["last_run"]), (0, None, None, None))

    def test_not_configured_is_flagged_and_is_not_counted_as_a_request(self):
        write_log(self.path, SAMPLE)
        f = self.by_name(stats.load_log(self.path))["finnhub"]
        self.assertTrue(f["not_configured"])
        self.assertEqual(f["requests"], 0)

    def test_not_configured_clears_once_the_source_really_runs(self):
        rows = [make_row("finnhub", "not_configured"), make_row("finnhub", "ok", age=1, price=1)]
        write_log(self.path, rows)
        self.assertFalse(self.by_name(stats.load_log(self.path))["finnhub"]["not_configured"])

    def test_last_run_is_the_latest_real_request(self):
        rows = [make_row("yfinance", "ok", age=1, fetched="2026-11-25 15:00:10"),
                make_row("yfinance", "failed", fetched="2026-11-25 15:30:45")]
        write_log(self.path, rows)
        last = self.by_name(stats.load_log(self.path))["yfinance"]["last_run"]
        self.assertEqual(last, datetime(2026, 11, 25, 15, 30, 45, tzinfo=timezone.utc))

    def test_price_gap_versus_yfinance(self):
        write_log(self.path, SAMPLE)
        s = self.by_name(stats.load_log(self.path))
        self.assertIsNone(s["yfinance"]["gap_median_pct"])
        self.assertAlmostEqual(s["stooq"]["gap_median_pct"], 0.5)      # gaps of 1.0% and 0.0%

    def test_overview_counts_runs(self):
        rows = SAMPLE + [make_row("yfinance", "ok", age=1, price=1, run_at="2026-11-25 15:30:00",
                                  fetched="2026-11-25 15:30:05")]
        write_log(self.path, rows)
        o = stats.overview(stats.load_log(self.path))
        self.assertEqual(o["runs"], 2)
        self.assertEqual(o["first"], datetime(2026, 11, 25, 15, 0, 10, tzinfo=timezone.utc))
        self.assertEqual(o["last"], datetime(2026, 11, 25, 15, 30, 5, tzinfo=timezone.utc))
        self.assertEqual(stats.overview([]), {"runs": 0, "first": None, "last": None})


class VerdictTests(unittest.TestCase):
    def row(self, **kw):
        base = dict(requests=10, ok=10, aged=10, avg_age=5.0, not_configured=False)
        base.update(kw)
        return base

    def test_labels(self):
        self.assertEqual(stats.verdict(self.row()), "usable")
        self.assertEqual(stats.verdict(self.row(avg_age=61.0)), "delayed")
        self.assertEqual(stats.verdict(self.row(avg_age=60.0)), "usable")
        self.assertEqual(stats.verdict(self.row(ok=7)), "unreliable")           # 70% succeeded
        self.assertEqual(stats.verdict(self.row(ok=8)), "usable")               # 80% is enough
        self.assertEqual(stats.verdict(self.row(aged=0, avg_age=None)), "no_timestamp")
        self.assertEqual(stats.verdict(self.row(requests=0, ok=0, aged=0, avg_age=None)), "no_data")
        self.assertEqual(stats.verdict(self.row(requests=0, ok=0, aged=0, avg_age=None, not_configured=True)),
                         "not_set_up")


if __name__ == "__main__":
    unittest.main()
