"""'Why no trade': for every stock Milton watches in a sprint, which buying rule failed at each check (or what stopped
the buy), tallied over the sprint, summarised in the journal at the end and shown on the Live Trading tab.
It only EXPLAINS Milton's decisions; it never changes them."""
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

import build_site
import sample_data
from tests.fakes import FakeConfirm
from tests.test_paper_trader import UNI, market, path_from
from trading import paper_trader, scanner, settings, whynot

ET = ZoneInfo("America/New_York")
DAY = date(2026, 11, 25)
CFG = dict(settings.DEFAULTS)
WIN = (datetime(2026, 11, 25, 9, 35, tzinfo=ET).astimezone(timezone.utc), datetime(2026, 11, 25, 11, 35, tzinfo=ET).astimezone(timezone.utc))


def at(hh, mm):
    return datetime(2026, 11, 25, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def feat(**kw):
    f = dict(price=50.0, day_pct=1.0, gap_pct=0.0, rvol=1.5, range_pos=0.8, mom_30=0.3, above_vwap=True, range_pct=2.0,
             avg_dollar_volume=1e9, quote_age_s=10.0, minutes_open=90)
    f.update(kw)
    return f


class WhichRuleFailed(unittest.TestCase):
    def test_a_strong_setup_has_no_blockers(self):
        f = feat()
        self.assertEqual(scanner.blockers(f, *scanner.bucket(f, CFG)), [])

    def test_each_failed_rule_is_named(self):
        f = feat(day_pct=-1.2, above_vwap=False, range_pos=0.3, mom_30=-0.2, rvol=0.9)
        self.assertEqual(scanner.blockers(f, *scanner.bucket(f, CFG)),
                         ["not up on the day", "below today's average price (VWAP)", "not near the top of today's range",
                          "not rising in the last 30 minutes", "trading less than usual"])

    def test_only_the_rules_that_failed(self):
        f = feat(mom_30=-0.1)
        self.assertEqual(scanner.blockers(f, *scanner.bucket(f, CFG)), ["not rising in the last 30 minutes"])

    def test_volatile_and_avoid(self):
        f = feat(day_pct=5.0)
        self.assertEqual(scanner.blockers(f, *scanner.bucket(f, CFG)), ["moving too much today (Volatile)"])
        f = feat(quote_age_s=900.0)
        self.assertEqual(scanner.blockers(f, *scanner.bucket(f, CFG)), ["Avoid: price is 900 s old"])

    def test_the_watchlist_file_records_the_blockers(self):
        md = {"bars": {}, "daily": {}}
        rows = scanner.scan(md, at(10, 30), CFG, universe={"AAA": ("Aaa", "Tech")})
        self.assertEqual(scanner.watchlist_frame(rows, at(10, 30)).iloc[0]["blockers"], "Avoid: no price data from today")


class Tally(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        build_site.d = sample_data
        os.chdir(self._old)
        self._tmp.cleanup()

    def go(self, now, mk, focus, flatten=False, confirm=None):
        return paper_trader.run(now, fetch=mk, confirm=confirm or FakeConfirm(), universe=UNI, window=WIN, flatten=flatten,
                                observe=False, focus=focus)

    def state(self):
        return json.loads(Path("data/sprints/2026-11-25.json").read_text())

    def test_every_check_counts_the_reasons_and_keeps_the_closest_moment(self):
        self.go(at(10, 30), market(), focus=["BBB"])                         # BBB is flat all day: not a strong setup
        self.go(at(10, 33), market("10:33"), focus=["BBB"])
        s = self.state()["stocks"]["BBB"]
        self.assertEqual(s["checks"], 2)
        self.assertEqual(s["reasons"]["not up on the day"], 2)
        self.assertFalse(s["bought"])
        self.assertEqual(s["closest"]["time"], "2026-11-25 15:30:00")
        self.assertIn("not up on the day", s["closest"]["missed"])
        self.assertNotIn("AAA", self.state()["stocks"])                     # only the focus stocks are tracked

    def test_a_strong_setup_stopped_at_buying_time_says_why(self):
        self.go(at(10, 30), market(), focus=["AAA"], confirm=FakeConfirm(default_gap=0.9))
        self.assertEqual(self.state()["stocks"]["AAA"]["reasons"], {"the two prices disagree": 1})

    def test_a_bought_stock_is_marked_bought(self):
        self.go(at(10, 30), market(), focus=["AAA"])
        self.assertTrue(self.state()["stocks"]["AAA"]["bought"])

    def test_no_focus_list_tracks_every_stock(self):
        self.go(at(10, 30), market(), focus=[])
        self.assertEqual(set(self.state()["stocks"]), set(UNI))

    def test_the_end_of_the_sprint_writes_the_summary_to_the_journal(self):
        self.go(at(10, 30), market(), focus=["BBB"])
        self.go(at(11, 35), market("11:35"), focus=["BBB"], flatten=True)
        text = " ".join(pd.read_csv("data/journal.csv")["text"].astype(str))
        self.assertIn("Why no trade", text)
        self.assertIn("BBB: not up on the day (2 of 2 checks)", text)
        self.assertIn("closest at 09:30 CT", text)

    def test_the_live_tab_shows_the_why_no_trade_card(self):
        self.go(at(10, 30), market(), focus=["BBB"])
        Path("data/day_plan.json").write_text(json.dumps({"date": "2026-11-25", "window": "open", "start": "2026-11-25 14:35:00",
                                                          "end": "2026-11-25 16:35:00", "focus": [{"symbol": "BBB"}]}))
        build_site.build(out=Path("site"), data_dir=Path("data"), now=at(10, 45))
        live = Path("site/live.html").read_text()
        self.assertIn("Why no trade", live)
        self.assertIn("not up on the day", live)
        self.assertIn("1 of 1", live)


class Summary(unittest.TestCase):
    def test_wording(self):
        state = {"date": "2026-12-04", "label": "Midday (10:35 CT)", "checks": 40, "stocks": {
            "GOOGL": {"checks": 40, "bought": False, "reasons": {"not up on the day": 40, "not rising in the last 30 minutes": 31,
                                                                  "trading less than usual": 2},
                      "closest": {"time": "2026-12-04 17:05:00", "missed": ["not up on the day"]}},
            "TSLA": {"checks": 40, "bought": True, "reasons": {}, "closest": None}}}
        text = whynot.summary(state)
        self.assertIn("Midday (10:35 CT)", text)
        self.assertIn("Bought: TSLA", text)
        self.assertIn("GOOGL: not up on the day (40 of 40 checks), not rising in the last 30 minutes (31 of 40 checks)", text)
        self.assertNotIn("trading less than usual", text)                   # the top 2 reasons only
        self.assertIn("closest at 11:05 CT (missed only: not up on the day)", text)

    def test_missed_only_when_it_was_close(self):
        self.assertEqual(whynot.missed_text(["a", "b"]), "missed only: a, b")
        self.assertEqual(whynot.missed_text(["a", "b", "c"]), "missed: a, b, c")


if __name__ == "__main__":
    unittest.main()
