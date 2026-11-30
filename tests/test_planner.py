"""Tests for trading/planner.py: the morning plan (focus stocks, when to sprint, and every input it used)."""
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from trading import planner, settings

ET = ZoneInfo("America/New_York")
CFG = dict(settings.DEFAULTS)
UNI = {s: (s, "Tech") for s in ("AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG")}


def et(d, hh, mm):
    return datetime(2026, 12, d, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def write_news(rows):
    """rows: (symbol, published ET (day, hh, mm), headline, tone, urgent)."""
    Path("data/news").mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"id": i, "symbol": s, "published_utc": et(*w).strftime("%Y-%m-%d %H:%M:%S"), "headline": h,
                   "source": "x", "url": "", "tone": t, "urgent": u, "collected_utc": ""}
                  for i, (s, w, h, t, u) in enumerate(rows)]).to_csv("data/news/2026-12.csv", index=False)


class PlannerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()

    def plan(self, now=None):
        return planner.run(now or et(2, 7, 0), cfg=CFG, universe=UNI, news_ok=True)


class Focus(PlannerTest):
    def test_focus_is_news_stocks_that_do_not_sound_negative(self):
        write_news([("AAA", (1, 20, 0), "Aaa wins contract", 1, False),
                    ("AAA", (2, 5, 0), "Aaa expands", 1, False),
                    ("BBB", (1, 21, 0), "Bbb lawsuit", -1, True),
                    ("CCC", (2, 6, 0), "Ccc conference", 0, False)])
        p = self.plan()
        self.assertEqual([f["symbol"] for f in p["focus"]], ["AAA", "CCC"])
        self.assertEqual([a["symbol"] for a in p["avoid"]], ["BBB"])
        self.assertIn("Aaa expands", p["focus"][0]["headlines"])
        self.assertEqual(p["news"]["BBB"], {"count": 1, "tone": -1, "urgent": 1})

    def test_at_most_five_focus_stocks_ranked_by_urgency_then_count(self):
        rows = [(s, (2, 5, i), f"{s} news", 0, False) for i, s in enumerate(["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"])]
        rows += [("GGG", (2, 6, 0), "Ggg FDA approval", 1, True)]
        write_news(rows)
        p = self.plan()
        self.assertEqual(len(p["focus"]), CFG["plan_focus_max"])
        self.assertEqual(p["focus"][0]["symbol"], "GGG")

    def test_news_before_the_last_close_does_not_count(self):
        write_news([("AAA", (1, 15, 0), "Aaa old news", 1, False)])
        self.assertEqual(self.plan()["focus"], [])

    def test_a_monday_plan_counts_weekend_news(self):
        write_news([("AAA", (5, 12, 0), "Aaa weekend news", 1, False)])                    # Saturday Dec 5
        p = planner.run(et(7, 7, 0), cfg=CFG, universe=UNI, news_ok=True)                  # Monday Dec 7
        self.assertEqual([f["symbol"] for f in p["focus"]], ["AAA"])


class When(PlannerTest):
    def test_quiet_news_uses_the_default_window(self):
        write_news([("AAA", (2, 5, 0), "Aaa wins contract", 1, False)])
        p = self.plan()
        self.assertEqual((p["window"], p["rule"]), ("open", "default"))

    def test_urgent_news_waits_for_midday_under_the_starting_rule(self):
        write_news([("AAA", (2, 5, 0), "Aaa FDA approval", 1, True), ("AAA", (2, 6, 0), "Aaa earnings beat", 1, True)])
        p = self.plan()
        self.assertEqual((p["window"], p["rule"]), ("midday", "starting rule"))
        self.assertIn("not proven", p["why"])

    def test_learned_evidence_about_news_stocks_beats_the_starting_rule(self):
        write_news([("AAA", (2, 5, 0), "Aaa FDA approval", 1, True), ("AAA", (2, 6, 0), "Aaa earnings beat", 1, True)])
        rows = []
        for i in range(16):
            d = str(date(2026, 11, 2) + timedelta(days=i))
            for j in range(3):
                wig = 0.05 if (i + j) % 2 else -0.05
                rows += [{"date": d, "window": "open", "bucket": "STRONGER", "f_in_news": 1, "r_balanced": 0.8 + wig},
                         {"date": d, "window": "midday", "bucket": "STRONGER", "f_in_news": 1, "r_balanced": -0.5 + wig}]
        Path("data/observations").mkdir()
        pd.DataFrame(rows).to_csv("data/observations/2026-11.csv", index=False)
        p = self.plan()
        self.assertEqual((p["window"], p["rule"]), ("open", "evidence"))

    def test_no_news_at_all_trades_the_whole_watchlist(self):
        p = planner.run(et(2, 7, 0), cfg=CFG, universe=UNI, news_ok=False)
        self.assertEqual(p["focus"], [])
        self.assertFalse(p["news_ok"])
        self.assertIn("whole watchlist", p["focus_note"])


class OldObservations(PlannerTest):
    def test_observations_saved_before_the_news_features_existed_do_not_crash_the_plan(self):
        # Nov 30: the only observations on file came from the old hourly Milton and had no f_in_news column.
        # The plan crashed six times and Milton could not trade that day.
        Path("data/observations").mkdir()
        pd.DataFrame([{"date": "2026-11-27", "window": None, "bucket": "STRONGER", "r_balanced": 0.2, "f_spy_up": 1}]
                     ).to_csv("data/observations/2026-11.csv", index=False)
        write_news([("AAA", (2, 5, 0), "Aaa wins contract", 1, False)])
        p = self.plan()
        self.assertEqual(p["window"], "open")
        self.assertEqual(p["inputs"]["news_windows"]["open"]["days"], 0)


class Saved(PlannerTest):
    def test_plan_is_stored_by_date_and_as_todays_plan_with_its_inputs(self):
        write_news([("AAA", (2, 5, 0), "Aaa wins contract", 1, False)])
        p = self.plan()
        dated = json.loads(Path("data/plans/2026-12-02.json").read_text())
        today = json.loads(Path("data/day_plan.json").read_text())
        self.assertEqual(dated, today)
        self.assertEqual(dated, json.loads(json.dumps(p)))
        self.assertEqual(dated["inputs"]["headlines_considered"], 1)
        self.assertIn("news_since", dated["inputs"])
        self.assertIn("windows", dated["inputs"])
        self.assertIn("Plan", " ".join(pd.read_csv("data/journal.csv")["text"].astype(str)))


if __name__ == "__main__":
    unittest.main()
