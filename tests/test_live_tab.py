"""The "Live Trading" tab: today's (or the last sprint's) trades with their charts, a red dot while Milton is trading
and a gray dot when he is not, and a clear note that everything can be up to 15 minutes behind."""
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import build_site
import sample_data
from tests.fakes import FakeConfirm
from tests.test_paper_trader import UNI, market, path_from
from trading import paper_trader

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 1)
PLAN = {"date": "2026-12-01", "window": "open", "label": "Open (8:35 CT)", "start": "2026-12-01 14:35:00",
        "end": "2026-12-01 16:35:00", "why": "test", "focus": [], "avoid": [], "news_ok": False}


def at(hh, mm, day=DAY):
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)


class LiveTab(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        build_site.d = sample_data
        os.chdir(self._old)
        self._tmp.cleanup()

    def site(self, now):
        build_site.build(out=Path("site"), data_dir=Path("data"), now=now)
        return {p.name: p.read_text() for p in Path("site").glob("*.html")}

    def trade_today(self):
        paper_trader.run(at(10, 30), fetch=market(day=DAY), confirm=FakeConfirm(), universe=UNI)
        Path("data/day_plan.json").write_text(json.dumps(PLAN))

    def test_every_page_has_the_live_trading_tab(self):
        pages = self.site(at(16, 30))
        for name, html in pages.items():
            self.assertIn('href="/live.html"', html, name)
            self.assertIn("Live Trading", html, name)

    def test_red_dot_and_live_status_while_milton_is_trading(self):
        self.trade_today()
        pages = self.site(at(10, 45))
        self.assertIn('class="ldot on"', pages["index.html"])
        self.assertIn(f'data-live-until="{PLAN["end"].replace(" ", "T")}Z"', pages["index.html"])
        live = pages["live.html"]
        self.assertIn("Milton is trading", live)
        self.assertIn("Open (8:35 CT)", live)
        self.assertIn("up to 15 min", live)

    def test_gray_dot_when_he_is_not_trading(self):
        self.trade_today()
        pages = self.site(at(14, 0))
        self.assertIn('class="ldot off"', pages["index.html"])
        self.assertNotIn('class="ldot on"', pages["index.html"])
        self.assertIn("Not trading right now", pages["live.html"])

    def test_the_sprints_trades_are_listed_and_the_open_one_opens_by_itself(self):
        self.trade_today()
        live = self.site(at(10, 45))["live.html"]
        self.assertIn('data-trade="1"', live)
        self.assertIn('data-autoload="1"', live)
        self.assertIn('id="tchart-delay"', live)
        self.assertIn('src="/assets/trades.js"', live)

    def test_after_hours_it_shows_the_last_sprint_and_says_so(self):
        self.trade_today()
        live = self.site(at(10, 0, date(2026, 12, 2)))["live.html"]                # next morning, before the sprint
        self.assertIn("Last sprint", live)
        self.assertIn('data-trade="1"', live)

    def test_no_trades_yet_says_so(self):
        live = self.site(at(16, 30))["live.html"]
        self.assertIn("No trades yet", live)


if __name__ == "__main__":
    unittest.main()
