"""Tests for trading/news.py: collecting headlines overnight, the simple tone and urgency labels, and summaries."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from trading import news

ET = ZoneInfo("America/New_York")
UNI = {"AAA": ("Aaa Inc", "Tech"), "BBB": ("Bbb Corp", "Health")}


def et(d, hh, mm):
    return datetime(2026, 12, d, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def item(i, when, headline, source="Reuters"):
    return {"id": i, "datetime": when.timestamp(), "headline": headline, "source": source, "url": f"https://x/{i}"}


class FakeNews:
    def __init__(self, items, fail=()):
        self.items, self.fail = items, set(fail)

    def __call__(self, symbol, start, end):
        if symbol in self.fail:
            raise ConnectionError("down")
        return self.items.get(symbol, [])


class Labels(unittest.TestCase):
    def test_tone_counts_plain_words(self):
        self.assertEqual(news.tone("Aaa beats estimates and raises guidance"), 2)
        self.assertEqual(news.tone("Bbb misses, analyst downgrade follows"), -2)
        self.assertEqual(news.tone("Aaa to present at a conference"), 0)

    def test_tone_ignores_case_and_partial_words(self):
        self.assertEqual(news.tone("UPGRADE for AAA"), 1)
        self.assertEqual(news.tone("Beatson Inc renames itself"), 0)          # "beats" is not inside "Beatson"

    def test_urgent_words(self):
        self.assertTrue(news.urgent("FDA approves Bbb's new drug"))
        self.assertTrue(news.urgent("Aaa shares halted pending news"))
        self.assertFalse(news.urgent("Aaa opens a new store in Ohio"))


class Collect(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()

    def test_headlines_are_stored_once_with_their_labels(self):
        getter = FakeNews({"AAA": [item(1, et(1, 20, 0), "Aaa wins a new contract"), item(2, et(1, 21, 0), "Aaa CEO interview")]})
        self.assertEqual(news.collect(et(1, 22, 0), getter, UNI, pause=0)["new"], 2)
        self.assertEqual(news.collect(et(2, 0, 0), getter, UNI, pause=0)["new"], 0)        # same headlines again
        df = pd.read_csv("data/news/2026-12.csv")
        self.assertEqual(len(df), 2)
        row = df[df["id"] == 1].iloc[0]
        self.assertEqual((row["symbol"], row["tone"], bool(row["urgent"])), ("AAA", 1, False))
        self.assertEqual(row["published_utc"], "2026-12-02 01:00:00")

    def test_ids_stored_as_decimals_still_match_new_whole_number_ids(self):
        # A blank id anywhere makes pandas read the whole column as decimals (1.0). The same headline must not be
        # stored a second time because 1 != "1.0".
        Path("data/news").mkdir(parents=True)
        pd.DataFrame([{"id": 1, "symbol": "AAA", "published_utc": "2026-12-02 01:00:00", "headline": "Aaa wins a new contract",
                       "source": "Reuters", "url": "", "tone": 1, "urgent": False, "collected_utc": ""},
                      {"id": None, "symbol": "AAA", "published_utc": "2026-12-02 01:30:00", "headline": "No id here",
                       "source": "x", "url": "", "tone": 0, "urgent": False, "collected_utc": ""}]).to_csv(
            "data/news/2026-12.csv", index=False)
        getter = FakeNews({"AAA": [item(1, et(1, 20, 0), "Aaa wins a new contract")]})
        self.assertEqual(news.collect(et(1, 22, 0), getter, UNI, pause=0)["new"], 0)
        self.assertEqual(len(pd.read_csv("data/news/2026-12.csv")), 2)

    def test_headlines_from_the_future_are_ignored(self):
        getter = FakeNews({"AAA": [item(9, et(2, 9, 0), "Aaa news")]})
        self.assertEqual(news.collect(et(1, 22, 0), getter, UNI, pause=0)["new"], 0)

    def test_a_failed_stock_is_counted_not_fatal(self):
        res = news.collect(et(1, 22, 0), FakeNews({"AAA": [item(1, et(1, 20, 0), "x")]}, fail={"BBB"}), UNI, pause=0)
        self.assertEqual((res["new"], res["failed"]), (1, 1))

    def test_no_key_means_nothing_collected_and_no_crash(self):
        self.assertEqual(news.collect(et(1, 22, 0), None, UNI, environ={})["status"], "no_key")

    def test_the_key_never_reaches_any_file(self):
        secret = "sekrit-key-987654"

        def leaky(symbol, start, end):
            raise ConnectionError(f"https://finnhub.io/api/v1/company-news?token={secret}")
        news.collect(et(1, 22, 0), leaky, UNI, pause=0, environ={"FINNHUB_KEY": secret})
        for p in Path("data").rglob("*"):
            if p.is_file():
                self.assertNotIn(secret, p.read_text())


class KeyInHeader(unittest.TestCase):
    def test_news_requests_send_the_key_in_a_header_not_the_address(self):
        from unittest import mock
        seen = {}

        def fake_get(url, timeout=10, headers=None):
            seen.update(url=url, headers=headers or {})
            return "[]"
        with mock.patch.object(news.probe, "http_get", fake_get):
            news.finnhub("sekrit-key-1")("AAA", "2026-12-01", "2026-12-02")
        self.assertNotIn("sekrit-key-1", seen["url"])
        self.assertEqual(seen["headers"].get("X-Finnhub-Token"), "sekrit-key-1")


class Summary(unittest.TestCase):
    def frame(self):
        rows = [("AAA", et(1, 15, 0), "Aaa beats estimates", 1, True),       # before the 4 p.m. close: not counted
                ("AAA", et(1, 20, 0), "Aaa raises guidance", 1, True),
                ("AAA", et(2, 5, 0), "Aaa upgrade at big bank", 1, False),
                ("AAA", et(2, 6, 0), "Aaa FDA news", 0, True),
                ("BBB", et(1, 23, 0), "Bbb lawsuit filed", -1, True)]
        return pd.DataFrame([{"symbol": s, "published_utc": w.strftime("%Y-%m-%d %H:%M:%S"), "headline": h, "tone": t,
                              "urgent": u} for s, w, h, t, u in rows])

    def test_counts_since_the_last_close(self):
        s = news.summarize(self.frame(), et(1, 16, 0), et(2, 7, 0))
        self.assertEqual(s["AAA"]["count"], 3)
        self.assertEqual(s["AAA"]["tone"], 2)
        self.assertEqual(s["AAA"]["urgent"], 2)
        self.assertEqual(s["AAA"]["fresh"], 2)                                # in the 3 hours before the plan
        self.assertEqual(s["AAA"]["headlines"][0], "Aaa FDA news")            # newest first
        self.assertEqual(s["BBB"]["tone"], -1)

    def test_empty(self):
        self.assertEqual(news.summarize(pd.DataFrame(), et(1, 16, 0), et(2, 7, 0)), {})


if __name__ == "__main__":
    unittest.main()
