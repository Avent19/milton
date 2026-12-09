"""The analyst (fact sheets) and the strategy rules that weigh them."""
import unittest
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from tests.fakes import daily_bars, minute_bars
from trading import analyst, rules, settings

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
        sheets = analyst.fact_sheets(md(), at(10, 30), CFG, UNI)
        self.assertEqual([s["symbol"] for s in sheets], ["UP", "DIP", "FLAT"])
        for s in sheets:
            self.assertEqual(set(analyst.FACTS) - set(s["facts"]), set(), s["symbol"])
        up = {s["symbol"]: s for s in sheets}["UP"]["facts"]
        self.assertEqual(up["bucket"], "STRONGER")
        self.assertAlmostEqual(up["price"], 102.95)
        self.assertTrue(up["factor_strong"])

    def test_the_sheet_is_the_scanner_row_plus_the_facts(self):
        from trading import scanner
        a = analyst.fact_sheets(md(), at(10, 30), CFG, UNI)
        b = scanner.scan(md(), at(10, 30), CFG, UNI)
        for x, y in zip(a, b):
            self.assertEqual({k: v for k, v in x.items() if k != "facts"}, y)


class Rules(unittest.TestCase):
    def setUp(self):
        self.sheets = analyst.fact_sheets(md(), at(10, 30), CFG, UNI)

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
