"""The website built from Milton's REAL files (after the paper trader has run), not the sample data.
Also the crash fixes: zero closed trades, factors with no uncertainty yet, and stock wording in the legend."""
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

import build_site
import sample_data
from tests.fakes import FakeConfirm
from tests.test_paper_trader import UNI, market, path_from
from tests.test_theme import Short
from trading import paper_trader

ET = ZoneInfo("America/New_York")


def at(hh, mm):
    return datetime(2026, 11, 25, hh, mm, tzinfo=ET).astimezone(timezone.utc)


class RealSite(Short):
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
        return {p.name: p.read_text(encoding="utf-8") for p in Path("site").glob("*.html")}

    def test_after_one_run_the_pages_use_real_data_and_drop_the_sample_tags(self):
        paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm(), universe=UNI)
        pages = self.build(at(10, 31))
        for name in ("index.html", "results.html", "brain.html"):
            self.lacks("Sample data", pages[name], name)
        self.has("AAA", pages["index.html"])
        self.has("Aaa Inc", pages["index.html"])
        self.has("Practice mode", pages["brain.html"])
        self.has("Price age", pages["results.html"])
        self.has("bought $25.00", pages["brain.html"])                       # the journal is real
        self.has("Active", pages["index.html"])

    def test_zero_closed_trades_does_not_crash_the_results_page(self):
        paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm({"AAA": ConnectionError("x")}), universe=UNI)
        pages = self.build(at(10, 31))
        self.has("Need 5+ trades", pages["results.html"])
        self.has("could not confirm", pages["brain.html"])

    def test_closed_trades_show_in_results_and_the_practice_log(self):
        paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm(), universe=UNI)
        jump = path_from(100.0, "10:30") + [106.0] * 30
        paper_trader.run(at(11, 0), fetch=market(aaa=jump), confirm=FakeConfirm(), universe=UNI)
        pages = self.build(at(11, 1))
        self.has("take profit", pages["results.html"])
        self.has("1 / 20 trades", pages["brain.html"])
        self.has("Lesson", pages["brain.html"])

    def test_results_page_has_the_spy_scoreboard_with_real_numbers(self):
        paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm(), universe=UNI)
        paper_trader.run(at(11, 30), fetch=market("11:30"), confirm=FakeConfirm(), universe=UNI)
        page = self.build(at(11, 31))["results.html"]
        self.has("Milton vs. just holding SPY", page)
        self.has("Too early to tell", page)
        self.has("Just holding SPY", page)
        self.matches(page, r"<polyline[^>]+stroke-dasharray")           # SPY drawn as a dashed second line

    def test_empty_folder_still_shows_labelled_sample_data(self):
        pages = self.build(at(10, 31))
        self.has("Sample data", pages["brain.html"])
        self.has("Milton vs. just holding SPY", pages["results.html"])
        self.matches(pages["results.html"], r"Milton vs\. just holding SPY<span class=\"pl n smp\">Sample data")


class Fixes(Short):
    def test_factor_with_no_uncertainty_yet_renders(self):
        fake = [("Stock signals", [("Rated a strong setup", 0.0, None)])]
        with mock.patch.object(sample_data, "FACTORS", fake):
            html = build_site.page_brain(dict(build_site.settings.DEFAULTS))
        self.has("Not sure yet", html)

    def test_results_page_with_no_closed_trades(self):
        with mock.patch.object(sample_data, "CLOSED", []):
            self.has("Need 5+ trades", build_site.page_results())

    def test_legend_uses_stock_words_not_memecoin_words(self):
        html = build_site.page_home()
        self.lacks("Possible scam", html)
        self.has("Avoid", html)

    def test_guardrails_show_the_renamed_per_stock_limit(self):
        html = build_site.page_brain(dict(build_site.settings.DEFAULTS))
        self.has("max_stock_exposure_usd", html)
        self.lacks("max_token_exposure_usd", html)


if __name__ == "__main__":
    unittest.main()


class SprintCard(RealSite):
    def test_brain_page_shows_the_plan_focus_stocks_and_window_evidence(self):
        Path("data/day_plan.json").write_text(json.dumps({
            "date": "2026-11-25", "window": "midday", "label": "Midday (10:35 CT)", "start": "2026-11-25 16:35:00",
            "end": "2026-11-25 18:35:00", "rule": "starting rule",
            "why": "urgent news for AAA: waiting for Midday so the first reaction can settle (a starting rule, not proven yet)",
            "news_ok": True, "focus_note": "", "inputs": {"headlines_considered": 3},
            "focus": [{"symbol": "AAA", "reason": "2 headlines since the last close, tone +1, 2 urgent",
                       "headlines": ["Aaa <b>FDA</b> approval"]}],
            "avoid": [{"symbol": "BBB", "tone": -1}], "news": {"AAA": {"count": 2, "tone": 1, "urgent": 2}}}))
        paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm(), universe=UNI)
        brain = self.build(at(10, 31))["brain.html"]
        self.has("Today's plan", brain)
        self.has("Midday (10:35 CT)", brain)
        self.has("Starting rule, not proven", brain)
        self.has("Focus stocks", brain)
        self.has("Aaa &lt;b&gt;FDA&lt;/b&gt; approval", brain)          # headlines are outside text: always escaped
        self.has("Avoid today", brain)
        self.has("Close (12:45 CT)", brain)

    def test_sample_site_labels_the_plan_card_as_sample(self):
        brain = self.build(at(10, 31))["brain.html"]
        self.matches(brain, r"Today's plan<span class=\"pl n smp\">Sample data")
