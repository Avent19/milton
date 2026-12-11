"""The Fact Sheet Builder (analyst/fact_sheet.py) and the Decision Weigher (strategy/decision_weigher.py)."""
import unittest
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from tests.fakes import daily_bars, minute_bars
from analyst import fact_sheet
from strategy import decision_weigher as rules
from trading import settings

ET = ZoneInfo("America/New_York")
DAY = date(2026, 11, 25)
CFG = dict(settings.DEFAULTS)


def at(hh, mm):
    return datetime(2026, 11, 25, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def md():
    up = [100.0 + i * 0.05 for i in range(60)]
    dip = [100.0 + i * 0.08 for i in range(45)] + [103.52 - i * 0.18 for i in range(1, 16)]  # up on the day, pulled back
    flat = [50.0] * 60
    return {"bars": {"UP": minute_bars(DAY, up, volume=2000.0), "DIP": minute_bars(DAY, dip, volume=2000.0),
                     "FLAT": minute_bars(DAY, flat, volume=2000.0), "SPY": minute_bars(DAY, [600.0] * 60, volume=9000.0)},
            "daily": {"UP": daily_bars(DAY), "DIP": daily_bars(DAY), "FLAT": daily_bars(DAY, 50.0, volume=800000.0),
                      "SPY": daily_bars(DAY, 600.0)}}


UNI = {"UP": ("Up", "Tech"), "DIP": ("Dip", "Health"), "FLAT": ("Flat", "Energy")}


class FactSheets(unittest.TestCase):
    def test_every_stock_gets_a_complete_fact_sheet(self):
        sheets = fact_sheet.build(md(), at(10, 30), CFG, UNI)
        self.assertEqual([s["symbol"] for s in sheets], ["UP", "DIP", "FLAT"])
        for s in sheets:
            self.assertEqual(set(fact_sheet.FACTS) - set(s["facts"]), set(), s["symbol"])
        up = {s["symbol"]: s for s in sheets}["UP"]["facts"]
        self.assertEqual({s.symbol: s for s in sheets}["UP"].bucket, "STRONGER")
        self.assertAlmostEqual(up["price"], 102.95)
        self.assertTrue({s["symbol"]: s for s in sheets}["UP"]["flags"]["strong"])

    def test_the_sheet_is_the_scanner_row_plus_the_facts(self):
        from trading import scanner
        a = fact_sheet.build(md(), at(10, 30), CFG, UNI)
        b = scanner.scan(md(), at(10, 30), CFG, UNI)
        for x, y in zip(a, b):
            self.assertEqual({k: x[k] for k in y}, y)


    def test_opening_range_levels(self):
        up = {s.symbol: s for s in fact_sheet.build(md(), at(10, 30), CFG, UNI)}["UP"].facts
        self.assertAlmostEqual(up["orb_high"], 100.0 + 14 * 0.05)          # first 15 one-minute bars
        self.assertAlmostEqual(up["orb_low"], 100.0)
        self.assertTrue(up["orb_break"])
        early = {s.symbol: s for s in fact_sheet.build(md(), at(9, 40), CFG, UNI)}["UP"].facts
        self.assertIsNone(early["orb_high"])                                 # the range is not finished yet

    def test_a_sheet_survives_saving_as_json(self):
        import json
        for s in fact_sheet.build(md(), at(10, 30), CFG, UNI):
            back = fact_sheet.FactSheet.from_dict(json.loads(json.dumps(s.to_dict())))
            self.assertEqual((back.symbol, back.bucket, back.score, back.flags, back.facts), (s.symbol, s.bucket, s.score, s.flags, s.facts))
            self.assertEqual(back["f"]["price"], s["f"]["price"])

    def test_sheets_are_frozen(self):
        s = fact_sheet.build(md(), at(10, 30), CFG, UNI)[0]
        with self.assertRaises(Exception):
            s.bucket = "STRONGER"


class Rules(unittest.TestCase):
    def setUp(self):
        self.sheets = fact_sheet.build(md(), at(10, 30), CFG, UNI)

    def test_milton_wants_strong_setups_ranked_by_score(self):
        c = rules.candidates(self.sheets, rules.MILTON, held=set(), focus=None, stats={}, cfg=CFG)
        self.assertEqual([s["symbol"] for s in c], ["UP"])

    def test_focus_and_held_are_respected(self):
        self.assertEqual(rules.candidates(self.sheets, rules.MILTON, set(), ["DIP"], {}, CFG), [])
        self.assertEqual(rules.candidates(self.sheets, rules.MILTON, {"UP"}, None, {}, CFG), [])

    def test_the_dip_buyer_wants_a_pullback_in_a_stock_that_is_up_on_the_day(self):
        c = rules.candidates(self.sheets, rules.DIP, set(), None, {}, CFG)
        self.assertEqual([s["symbol"] for s in c], ["DIP"])


if __name__ == "__main__":
    unittest.main()


class Decide(unittest.TestCase):
    def test_enter_or_pass_with_a_reason(self):
        sheets = {s.symbol: s for s in fact_sheet.build(md(), at(10, 30), CFG, UNI)}
        self.assertEqual(rules.decide(sheets["UP"], rules.MILTON, set(), None).action, "ENTER")
        self.assertEqual(rules.decide(sheets["UP"], rules.MILTON, {"UP"}, None).reason, "already held")
        self.assertEqual(rules.decide(sheets["UP"], rules.MILTON, set(), ["FLAT"]).reason, "not a focus stock today")
        flat = rules.decide(sheets["FLAT"], rules.MILTON, set(), None)
        self.assertEqual(flat.action, "PASS")
        self.assertIn("not up on the day", flat.reason)

    def test_stop_and_target_prices(self):
        stop, target = rules.stop_and_target(100.0, {"sl": 1.0, "tp": 2.0})
        self.assertAlmostEqual(stop, 99.0)
        self.assertAlmostEqual(target, 102.0)
