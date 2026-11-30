"""Tests for the after-close review (replaying the day without peeking at the future) and the morning scout (news)."""
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from tests.fakes import FakeMarket, daily_bars, minute_bars
from trading import review, scout, settings

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 1)
CFG = dict(settings.DEFAULTS)
UNI = {"AAA": ("Aaa Inc", "Tech"), "BBB": ("Bbb Corp", "Health")}


def at(hh, mm, day=DAY):
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def day_market():
    """AAA drifts up gently all day, then JUMPS 5% at 14:00. BBB is flat. SPY rises slowly."""
    aaa = [100.0 + i * 0.004 for i in range(270)] + [106.0 + i * 0.001 for i in range(120)]   # 270 min = 14:00
    bbb = [50.0] * 390
    spy = [600.0 + i * 0.01 for i in range(390)]
    bars = {"AAA": minute_bars(DAY, aaa, volume=3000.0), "BBB": minute_bars(DAY, bbb, volume=3000.0),
            "SPY": minute_bars(DAY, spy, volume=9000.0)}
    daily = {"AAA": daily_bars(DAY, 100.0), "BBB": daily_bars(DAY, 50.0, volume=800000.0), "SPY": daily_bars(DAY, 600.0)}
    return FakeMarket(bars, daily)


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mk = day_market()
        cls.obs = pd.DataFrame(review.review_day(DAY, mk(list(UNI) + ["SPY"], at(16, 30)), CFG, universe=UNI, now=at(16, 30)))

    def test_checkpoints_every_3_minutes_from_935_to_1520(self):
        ts = sorted(set(self.obs["ts"]))
        self.assertEqual(ts[0], "2026-12-01 14:35:00")                    # 9:35 New York = 14:35 UTC
        self.assertLessEqual(ts[-1], "2026-12-01 20:20:00")               # never later than 15:20
        gaps = pd.to_datetime(pd.Series(ts)).diff().dropna().dt.total_seconds().unique()
        self.assertTrue(set(gaps) <= {180.0, 360.0, 540.0, 900.0, 1080.0}, gaps)  # multiples of 3 minutes

    def test_no_peeking_at_the_future(self):
        # At 11:00 the 2 p.m. jump has not happened: the recorded price must be the 11:00 price, not ~106.
        row = self.obs[(self.obs["symbol"] == "AAA") & (self.obs["ts"] <= "2026-12-01 16:00:00")].iloc[-1]
        self.assertLess(row["price"], 101.5)
        before = self.obs[(self.obs["symbol"] == "AAA") & (self.obs["ts"] < "2026-12-01 19:00:00")]
        self.assertTrue((before["price"] < 102.0).all())                  # nothing before 14:00 knows about 106

    def test_the_outcome_does_use_later_prices_that_is_what_an_outcome_is(self):
        row = self.obs[(self.obs["symbol"] == "AAA") & (self.obs["ts"] == "2026-12-01 18:50:00")]   # 13:50
        self.assertGreater(float(row["r_wide_swing"].iloc[0]), 4.0)        # the jump at 14:00 hits the +5% target

    def test_every_observation_is_finished_with_its_window(self):
        self.assertTrue((self.obs["status"] == "done").all())
        self.assertEqual(set(self.obs["kind"]), {"replay"})
        self.assertIn("open", set(self.obs["window"]))
        self.assertIn("close", set(self.obs["window"]))

    def test_the_same_stock_is_not_recorded_again_within_15_minutes(self):
        t = pd.to_datetime(self.obs[self.obs["symbol"] == "AAA"]["ts"]).sort_values()
        self.assertGreaterEqual(t.diff().dropna().min(), pd.Timedelta(minutes=15))


class ReviewFiles(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()

    def test_review_saves_observations_once_and_remembers_the_day(self):
        mk = day_market()
        res = review.run(at(16, 30), fetch=mk, universe=UNI, cfg=CFG)
        self.assertEqual(res["days"], ["2026-12-01"])
        first = pd.read_csv("data/observations/2026-12.csv")
        again = review.run(at(16, 40), fetch=mk, universe=UNI, cfg=CFG)          # a second run the same evening
        self.assertEqual(again["days"], [])
        self.assertEqual(len(pd.read_csv("data/observations/2026-12.csv")), len(first))
        self.assertIn("2026-12-01", review.reviewed_days())
        self.assertIn("Review", " ".join(pd.read_csv("data/journal.csv")["text"].astype(str)))

    def test_a_missed_evening_is_caught_up_the_next_time(self):
        mk = day_market()
        nxt = date(2026, 12, 2)
        for s in ("AAA", "BBB", "SPY"):
            mk.bars[s] = pd.concat([mk.bars[s], minute_bars(nxt, [float(mk.bars[s]["close"].iloc[-1])] * 390, volume=3000.0)])
        res = review.run(at(16, 30, nxt), fetch=mk, universe=UNI, cfg=CFG)
        self.assertEqual(res["days"], ["2026-12-01", "2026-12-02"])


class CaughtUpReviewKeepsItsNews(ReviewFiles):
    def test_a_missed_day_is_reviewed_with_that_days_own_news(self):
        getter = FakeNews({"AAA": [{"datetime": at(8, 0).timestamp(), "headline": "x"}]})
        scout.run(at(8, 40), news_getter=getter, universe=UNI, cfg=CFG)                  # Dec 1: AAA in the news
        nxt = date(2026, 12, 2)
        scout.run(at(8, 40, nxt), news_getter=FakeNews({}), universe=UNI, cfg=CFG)       # Dec 2 replaces day_plan
        mk = day_market()
        for s in ("AAA", "BBB", "SPY"):
            mk.bars[s] = pd.concat([mk.bars[s], minute_bars(nxt, [float(mk.bars[s]["close"].iloc[-1])] * 390, volume=3000.0)])
        review.run(at(16, 30, nxt), fetch=mk, universe=UNI, cfg=CFG)                     # Dec 1 was never reviewed
        obs = pd.read_csv("data/observations/2026-12.csv")
        dec1 = obs[(obs["date"] == "2026-12-01") & (obs["symbol"] == "AAA")]
        self.assertTrue((dec1["f_in_news"] == 1).all())


class FakeNews:
    def __init__(self, items, fail=()):
        self.items, self.fail, self.calls = items, set(fail), []

    def __call__(self, symbol, start, end):
        self.calls.append(symbol)
        if symbol in self.fail:
            raise ConnectionError("down")
        return self.items.get(symbol, [])


class Scout(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()

    def test_counts_only_headlines_from_the_last_24_hours(self):
        now = at(8, 40)
        t = lambda h: (now - timedelta(hours=h)).timestamp()
        news = FakeNews({"AAA": [{"datetime": t(1), "headline": "x"}, {"datetime": t(30), "headline": "old"}],
                         "BBB": [{"datetime": t(2) + 10 * 3600, "headline": "from the future"}]})
        counts = scout.count_news(list(UNI), now, news, pause=0)
        self.assertEqual(counts, {"AAA": 1, "BBB": 0})

    def test_a_failed_lookup_is_unknown_not_zero(self):
        counts = scout.count_news(list(UNI), at(8, 40), FakeNews({}, fail={"BBB"}), pause=0)
        self.assertNotIn("BBB", counts)

    def test_plan_file_and_journal(self):
        plan = scout.run(at(8, 40), news_getter=FakeNews({"AAA": [{"datetime": at(8, 0).timestamp(), "headline": "x"}]}),
                         universe=UNI, cfg=CFG)
        saved = json.loads(Path("data/day_plan.json").read_text())
        self.assertEqual(saved["date"], "2026-12-01")
        self.assertEqual(saved["window"], "open")
        self.assertIn("not enough evidence", saved["why"])
        self.assertEqual(saved["news"], {"AAA": 1, "BBB": 0})
        self.assertTrue(saved["news_ok"])
        self.assertIn("Scout", " ".join(pd.read_csv("data/journal.csv")["text"].astype(str)))
        self.assertEqual(plan, saved)

    def test_every_scouting_report_is_kept_in_its_own_dated_file(self):
        getter = FakeNews({"AAA": [{"datetime": at(8, 0).timestamp(), "headline": "x"}]})
        scout.run(at(8, 40), news_getter=getter, universe=UNI, cfg=CFG)
        nxt = date(2026, 12, 2)
        scout.run(at(8, 40, nxt), news_getter=FakeNews({}), universe=UNI, cfg=CFG)
        first = json.loads(Path("data/scout/2026-12-01.json").read_text())
        second = json.loads(Path("data/scout/2026-12-02.json").read_text())
        self.assertEqual(first["news"], {"AAA": 1, "BBB": 0})
        self.assertEqual(second["news"], {"AAA": 0, "BBB": 0})
        self.assertEqual(json.loads(Path("data/day_plan.json").read_text())["date"], "2026-12-02")

    def test_no_news_key_means_news_unknown_and_the_plan_says_so(self):
        plan = scout.run(at(8, 40), news_getter=None, universe=UNI, cfg=CFG, environ={})
        self.assertFalse(plan["news_ok"])
        self.assertEqual(plan["news"], {})

    def test_the_api_key_never_appears_in_saved_files(self):
        secret = "sekrit-key-123456"

        def leaky(symbol, start, end):
            raise ConnectionError(f"GET https://finnhub.io/api/v1/company-news?token={secret} failed")
        scout.run(at(8, 40), news_getter=leaky, universe=UNI, cfg=CFG, environ={"FINNHUB_KEY": secret})
        for p in Path("data").rglob("*"):
            if p.is_file():
                self.assertNotIn(secret, p.read_text(), p.name)


if __name__ == "__main__":
    unittest.main()
