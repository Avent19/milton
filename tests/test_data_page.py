"""Tests for the 'Data sources' page. Builds the real site into an empty temp folder from a fake log file."""
import re
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import build_site
from tests.test_stats import SAMPLE, make_row, write_log

NOW = datetime(2026, 11, 25, 15, 10, 10, tzinfo=timezone.utc)      # exactly 10 minutes after the sample rows


def cells(html, label):
    """The text of every cell in the table row that starts with `label`."""
    for row in re.findall(r"<tr>(.*?)</tr>", html, re.S):
        c = [re.sub(r"<[^>]+>", "", x).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if c and c[0] == label:
            return c
    raise AssertionError(f"no table row for {label}")


class DataPageTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.out = self.dir / "site"
        self.data = self.dir / "data"

    def tearDown(self):
        self._tmp.cleanup()

    def build(self, rows=None):
        if rows is not None:
            write_log(self.data / "quote_age_log.csv", rows)
        build_site.build(out=self.out, data_dir=self.data, now=NOW)
        return (self.out / "data.html").read_text(encoding="utf-8")

    def test_page_shows_every_number_for_every_source(self):
        html = self.build(SAMPLE)
        # columns: Source, Status, Requests, Succeeded, Rate-limited, Failed, Avg age, Worst age, Gap vs yfinance, Last ran
        self.assertEqual(cells(html, "yfinance"),
                         ["yfinance", "Unreliable", "5", "3", "1", "1", "4.0 s", "6.0 s", "-", "Nov 25, 15:00 UTC · 10 min ago"])
        self.assertEqual(cells(html, "Stooq"),
                         ["Stooq", "Delayed", "2", "2", "0", "0", "3m 20s", "5m 00s", "0.50%", "Nov 25, 15:00 UTC · 10 min ago"])
        self.assertEqual(cells(html, "Finnhub")[:2], ["Finnhub", "Not set up"])
        self.assertEqual(cells(html, "Twelve Data")[:2], ["Twelve Data", "No data yet"])
        self.assertEqual(cells(html, "Twelve Data")[2:], ["0", "0", "0", "0", "-", "-", "-", "never"])

    def test_not_set_up_source_tells_the_user_which_secret_to_add(self):
        html = self.build(SAMPLE)
        self.assertIn("FINNHUB_KEY", html)

    def test_page_explains_what_age_means(self):
        html = self.build(SAMPLE)
        self.assertIn("last trade", html)
        self.assertIn("GitHub", html)

    def test_run_count_wording(self):
        html = self.build([make_row("yfinance", "ok", age=1, price=1)])
        self.assertIn("1 measurement run ", html)
        two = [make_row("yfinance", "ok", age=1, price=1),
               make_row("yfinance", "ok", age=1, price=1, run_at="2026-11-25 15:30:00", fetched="2026-11-25 15:30:05")]
        self.assertIn("2 measurement runs ", self.build(two))

    def test_empty_state_with_no_log_file(self):
        html = self.build(None)                                    # data folder does not even exist
        self.assertIn("No measurements yet", html)
        self.assertEqual(cells(html, "yfinance")[1], "No data yet")

    def test_tab_appears_on_every_page_and_other_pages_still_build(self):
        self.build(SAMPLE)
        for name in ("index.html", "results.html", "strategy.html", "data.html"):
            page = (self.out / name).read_text(encoding="utf-8")
            self.assertIn('href="/data.html"', page, name)
            self.assertIn("Data sources", page, name)
        self.assertIn("class=on", (self.out / "data.html").read_text(encoding="utf-8"))
        self.assertTrue((self.out / "_headers").exists() and (self.out / "robots.txt").exists())

    def test_page_uses_only_the_existing_site_look(self):
        html = self.build(SAMPLE)
        self.assertNotIn("<link rel=\"stylesheet\"", html)
        self.assertIsNone(re.search(r"""(src|href)=["']https?://""", html))    # loads nothing from outside
        self.assertNotIn("<script src", html)
        self.assertEqual(html.count("<style>"), html.count("</style>"))


class AgeTextTests(unittest.TestCase):
    def test_age_text(self):
        f = build_site.age_text
        self.assertEqual(f(4.0), "4.0 s")
        self.assertEqual(f(59.94), "59.9 s")
        self.assertEqual(f(900), "15m 00s")
        self.assertEqual(f(3725), "62m 05s")
        self.assertEqual(f(None), "-")


if __name__ == "__main__":
    unittest.main()
