"""Every time on the website is shown in Central Time (CT, America/Chicago: CST in winter, CDT in summer).
Milton's own schedule stays on the stock market's clock (New York); only what people SEE is CT."""
import html as htmllib
import json
import os
import re
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import build_site
import sample_data
from site_kit import kit
from tests.fakes import FakeConfirm
from tests.test_paper_trader import UNI, market, path_from
from trading import paper_trader, sprint
from ui import fmt

ET = ZoneInfo("America/New_York")
DAY = date(2026, 11, 25)


def at(hh, mm, day=DAY):
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def visible(page):
    page = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S)
    return htmllib.unescape(re.sub(r"<[^>]+>", " ", page))


class Helper(unittest.TestCase):
    def test_utc_to_ct_in_winter_and_summer(self):
        self.assertEqual(fmt.ct("2026-11-25 15:30:00"), "Nov 25, 09:30 CT")            # CST = UTC-6
        self.assertEqual(fmt.ct("2026-07-01 15:30:00"), "Jul 01, 10:30 CT")            # CDT = UTC-5
        self.assertEqual(fmt.ct(at(9, 35), "%H:%M"), "08:35 CT")                        # the market opens 8:30 CT

    def test_blank_stays_blank(self):
        self.assertEqual(fmt.ct(None), "")
        self.assertEqual(fmt.ct(""), "")


class EveryPage(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        build_site.d = sample_data
        os.chdir(self._old)
        self._tmp.cleanup()

    def build(self, now):
        build_site.build(out=Path("site"), data_dir=Path("data"), now=now)
        return {p.name: p.read_text() for p in Path("site").glob("*.html")}

    def test_no_page_shows_utc_or_new_york_time(self):
        paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm(), universe=UNI)
        paper_trader.run(at(11, 0), fetch=market(aaa=path_from(100.0, "10:30") + [106.0] * 30), confirm=FakeConfirm(), universe=UNI)
        Path("data/day_plan.json").write_text(json.dumps({"date": "2026-11-25", "window": "open", "label": sprint.LABELS["open"],
                                                          "start": "2026-11-25 14:35:00", "end": "2026-11-25 16:35:00",
                                                          "why": "test", "focus": [], "avoid": [], "news_ok": False}))
        for now in (at(10, 45), at(16, 30)):                                   # during and after the sprint
            for name, page in self.build(now).items():
                text = visible(page)
                for bad in (" UTC", "New York", "(NY)", " NY "):
                    self.assertNotIn(bad, text, f"{name}: {bad!r}")
                self.assertIn(" CT", text, name)

    def test_trade_history_is_in_ct(self):
        paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm(), universe=UNI)
        results = visible(self.build(at(10, 45))["results.html"])
        self.assertIn("Nov 25, 09:30 CT", results)                              # bought 10:30 NY = 09:30 CT

    def test_live_page_window_in_ct(self):
        paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm(), universe=UNI)
        Path("data/day_plan.json").write_text(json.dumps({"date": "2026-11-25", "window": "open", "label": sprint.LABELS["open"],
                                                          "start": "2026-11-25 14:35:00", "end": "2026-11-25 16:35:00"}))
        live = visible(self.build(at(10, 45))["live.html"])
        self.assertIn("08:35 to 10:35 CT", live)
        self.assertIn("Bought (CT)", live)


class OldRecords(unittest.TestCase):
    """Journal entries and plans written before Dec 1 name windows in New York time ("Open (9:35)"). The files are a
    permanent record and stay as they are; the website shows those names in CT."""

    def test_old_window_names_are_shown_in_ct(self):
        from site_data import ct_labels
        self.assertEqual(ct_labels("Today's best window on paper: Open (9:35) (+0.21%)."),
                         "Today's best window on paper: Open (8:35 CT) (+0.21%).")
        self.assertEqual(ct_labels("sprint in the Midday (11:35) window; Close (13:45)"),
                         "sprint in the Midday (10:35 CT) window; Close (12:45 CT)")
        self.assertEqual(ct_labels("Open (8:35 CT)"), "Open (8:35 CT)")

    def test_a_plan_saved_with_an_old_label_is_shown_with_the_ct_name(self):
        tmp = tempfile.TemporaryDirectory()
        old = os.getcwd()
        os.chdir(tmp.name)
        try:
            Path("data").mkdir()
            paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm(), universe=UNI)
            Path("data/day_plan.json").write_text(json.dumps({"date": "2026-11-25", "window": "midday", "label": "Midday (11:35)",
                                                              "start": "2026-11-25 16:35:00", "end": "2026-11-25 18:35:00"}))
            build_site.build(out=Path("site"), data_dir=Path("data"), now=at(12, 0))
            pages = {p.name: visible(p.read_text()) for p in Path("site").glob("*.html")}
        finally:
            build_site.d = sample_data
            os.chdir(old)
            tmp.cleanup()
        self.assertIn("Midday (10:35 CT)", pages["brain.html"])
        self.assertIn("Midday (10:35 CT)", pages["live.html"])
        for name, text in pages.items():
            self.assertNotIn("Midday (11:35)", text, name)


class Scripts(unittest.TestCase):
    def test_header_times_and_chart_times_use_central_time(self):
        self.assertIn("America/Chicago", kit.JS)
        js = (Path(build_site.__file__).resolve().parent / "site_kit" / "trades.js").read_text()
        self.assertIn("America/Chicago", js)
        self.assertNotIn("America/New_York", js)
        self.assertIn("' CT'", js)


class Labels(unittest.TestCase):
    def test_window_names_show_ct(self):
        self.assertEqual(sprint.LABELS, {"open": "Open (8:35 CT)", "midday": "Midday (10:35 CT)", "close": "Close (12:45 CT)"})

    def test_market_clock_settings_show_ct_and_the_et_value_you_would_type(self):
        self.assertEqual(build_site.fmt_setting("close_by", "15:50"), "14:50 CT (15:50 ET)")
        self.assertEqual(build_site.fmt_setting("no_new_buys_after", "15:00"), "14:00 CT (15:00 ET)")


if __name__ == "__main__":
    unittest.main()
