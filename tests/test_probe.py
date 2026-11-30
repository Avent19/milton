"""Probe tests. Every test runs in an empty temp folder with FAKE sources and a FAKE clock: no internet, no waiting."""
import csv
import os
import sys
import tempfile
import types
import unittest
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from datafeeds import probe


class YFRateLimitError(Exception):          # same class name the real yfinance uses
    pass


class Env:
    """Temp folder + fake clock that moves forward when the code 'sleeps'."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.log = self.dir / "data" / "quote_age_log.csv"
        self.t = [1_800_000_000.0]
        self.sleeps = []

    def tearDown(self):
        self._tmp.cleanup()

    def clock(self):
        return self.t[0]

    def sleep(self, s):
        self.sleeps.append(s)
        self.t[0] += s

    def run_probe(self, sources, symbols=("AAA", "BBB"), rounds=2, every_s=45, environ=None):
        return probe.run_probe(sources, list(symbols), rounds, every_s, self.log, clock=self.clock, sleep=self.sleep,
                               pause_s=0, environ=environ if environ is not None else {})

    def read(self):
        with open(self.log, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))


class RunProbeTests(Env, unittest.TestCase):
    def test_rows_are_logged_with_age_and_the_expected_columns(self):
        src = {"fast": probe.Source(lambda s: (100.0, self.clock() - 2.0), None)}
        self.run_probe(src)
        rows = self.read()
        self.assertEqual(len(rows), 4)                                     # 2 symbols x 2 rounds
        self.assertEqual(list(rows[0].keys()), probe.FIELDS)
        self.assertTrue(all(r["kind"] == "ok" and float(r["age_seconds"]) == 2.0 for r in rows))
        self.assertTrue(all(r["run_at"] == rows[0]["run_at"] for r in rows))   # one run, one run_at

    def test_second_run_appends_and_header_is_written_once(self):
        src = {"fast": probe.Source(lambda s: (1.0, self.clock() - 1), None)}
        self.run_probe(src)
        self.t[0] += 1800
        self.run_probe(src)
        self.assertEqual(len(self.read()), 8)
        self.assertEqual(self.log.read_text(encoding="utf-8").count("run_at,round"), 1)
        self.assertEqual(len({r["run_at"] for r in self.read()}), 2)

    def test_rate_limits_are_told_apart_from_other_failures(self):
        def raises(e):
            def f(sym):
                raise e
            return f
        src = {
            "http429": probe.Source(raises(urllib.error.HTTPError("u", 429, "x", {}, None)), None),
            "custom": probe.Source(raises(probe.RateLimited("credits")), None),
            "yf": probe.Source(raises(YFRateLimitError("Too Many Requests. Rate limited.")), None),
            "text": probe.Source(raises(Exception("HTTP Error: too many requests")), None),
            "http500": probe.Source(raises(urllib.error.HTTPError("u", 500, "x", {}, None)), None),
            "boom": probe.Source(raises(ValueError("boom")), None),
        }
        self.run_probe(src, symbols=("AAA",), rounds=1)
        kinds = {r["source"]: r["kind"] for r in self.read()}
        self.assertEqual(kinds, {"http429": "rate_limited", "custom": "rate_limited", "yf": "rate_limited",
                                 "text": "rate_limited", "http500": "failed", "boom": "failed"})

    def test_each_request_is_made_exactly_once_no_hidden_retries(self):
        calls = []
        def f(sym):
            calls.append(sym)
            raise ValueError("down")
        self.run_probe({"s": probe.Source(f, None)})
        self.assertEqual(len(calls), 4)

    def test_a_failing_source_never_stops_the_others(self):
        def bad(sym):
            raise RuntimeError("down")
        src = {"bad": probe.Source(bad, None), "good": probe.Source(lambda s: (5.0, self.clock() - 1), None)}
        self.run_probe(src, rounds=1)
        rows = self.read()
        self.assertEqual(sum(r["kind"] == "ok" for r in rows), 2)
        self.assertEqual(sum(r["kind"] == "failed" for r in rows), 2)

    def test_missing_key_is_logged_once_per_run_and_the_source_is_not_called(self):
        called = []
        src = {"keyed": probe.Source(lambda s: called.append(s) or (1.0, None), "FAKE_KEY")}
        self.run_probe(src, environ={})
        rows = self.read()
        self.assertEqual(called, [])
        self.assertEqual([(r["source"], r["kind"]) for r in rows], [("keyed", "not_configured")])
        self.assertIn("FAKE_KEY", rows[0]["error"])

    def test_empty_key_counts_as_missing(self):
        src = {"keyed": probe.Source(lambda s: (1.0, None), "FAKE_KEY")}
        self.run_probe(src, environ={"FAKE_KEY": ""})
        self.assertEqual(self.read()[0]["kind"], "not_configured")

    def test_key_present_means_the_source_runs(self):
        src = {"keyed": probe.Source(lambda s: (1.0, self.clock() - 3), "FAKE_KEY")}
        self.run_probe(src, environ={"FAKE_KEY": "abc"}, rounds=1)
        self.assertTrue(all(r["kind"] == "ok" for r in self.read()))

    def test_secret_values_never_reach_the_log(self):
        def leaky(sym):
            raise ValueError("bad request https://x/quote?token=SEKRET123&symbol=AAA")
        src = {"keyed": probe.Source(leaky, "FAKE_KEY")}
        self.run_probe(src, environ={"FAKE_KEY": "SEKRET123"}, rounds=1)
        text = self.log.read_text(encoding="utf-8")
        self.assertNotIn("SEKRET123", text)
        self.assertIn("***", text)

    def test_a_cut_off_line_from_a_cancelled_run_does_not_damage_the_next_run(self):
        src = {"s": probe.Source(lambda s: (1.0, self.clock() - 1), None)}
        self.run_probe(src, rounds=1)
        with open(self.log, "a", encoding="utf-8") as f:
            f.write("2026-11-25 15:00:00,1,AAA,yfin")          # no newline: the runner was killed mid-write
        self.run_probe(src, rounds=1)
        self.assertEqual(sum(r["kind"] == "ok" for r in self.read()), 4)

    def test_waits_between_rounds_but_not_after_the_last(self):
        src = {"s": probe.Source(lambda s: (1.0, self.clock()), None)}
        self.run_probe(src, rounds=3, every_s=45)
        self.assertEqual(self.sleeps.count(45), 2)

    def test_price_and_timestamp_missing_is_a_failure_not_a_crash(self):
        src = {"s": probe.Source(lambda s: (None, None), None)}
        self.run_probe(src, rounds=1)
        self.assertTrue(all(r["kind"] == "failed" for r in self.read()))

    def test_source_with_no_timestamp_is_ok_but_has_no_age(self):
        src = {"s": probe.Source(lambda s: (9.5, None), None)}
        self.run_probe(src, rounds=1)
        r = self.read()[0]
        self.assertEqual((r["kind"], r["age_seconds"], r["price"]), ("ok", "", "9.5"))


class GateTests(Env, unittest.TestCase):
    SRC = None

    def setUp(self):
        super().setUp()
        self.src = {"s": probe.Source(lambda s: (1.0, self.clock() - 1), None)}

    def gate(self, now):
        return probe.run_if_open(now, self.src, ["AAA"], 1, 45, self.log, clock=self.clock, sleep=self.sleep,
                                 pause_s=0, environ={})

    def test_holiday_runs_nothing_and_creates_no_file(self):
        ran, why = self.gate(datetime(2026, 11, 26, 15, 0, tzinfo=timezone.utc))
        self.assertFalse(ran)
        self.assertIn("closed", why.lower())
        self.assertFalse(self.log.exists())

    def test_open_market_runs_and_writes(self):
        ran, _ = self.gate(datetime(2026, 11, 25, 15, 0, tzinfo=timezone.utc))
        self.assertTrue(ran)
        self.assertEqual(len(self.read()), 1)

    def test_unknown_year_runs_nothing(self):
        ran, why = self.gate(datetime(2028, 3, 1, 15, 0, tzinfo=timezone.utc))
        self.assertFalse(ran)
        self.assertIn("calendar", why.lower())
        self.assertFalse(self.log.exists())


class DefaultSourcesTests(unittest.TestCase):
    def test_four_sources_in_display_order_with_the_right_key_names(self):
        s = probe.default_sources()
        self.assertEqual(list(s), ["yfinance", "finnhub", "twelvedata", "stooq"])
        self.assertEqual([s[k].env for k in s], [None, "FINNHUB_KEY", "TWELVEDATA_KEY", None])
        self.assertTrue(all(callable(v.fn) for v in s.values()))


class ParserTests(unittest.TestCase):
    """The real source functions, fed canned replies, so a changed reply format is caught here."""

    def test_finnhub_reply(self):
        with mock.patch.dict(os.environ, {"FINNHUB_KEY": "k"}), \
             mock.patch.object(probe, "http_get", return_value='{"c":190.5,"t":1700000000}'):
            self.assertEqual(probe.src_finnhub("AAPL"), (190.5, 1700000000.0))

    def test_finnhub_empty_quote_is_an_error(self):
        with mock.patch.dict(os.environ, {"FINNHUB_KEY": "k"}), \
             mock.patch.object(probe, "http_get", return_value='{"c":0,"d":null,"t":0}'):
            with self.assertRaises(ValueError):
                probe.src_finnhub("AAPL")

    def test_twelvedata_reply(self):
        with mock.patch.dict(os.environ, {"TWELVEDATA_KEY": "k"}), \
             mock.patch.object(probe, "http_get", return_value='{"close":"190.10","timestamp":1700000000}'):
            self.assertEqual(probe.src_twelvedata("AAPL"), (190.10, 1700000000.0))

    def test_twelvedata_credit_limit_reply_is_a_rate_limit(self):
        body = '{"code":429,"message":"You have run out of API credits for the current minute.","status":"error"}'
        with mock.patch.dict(os.environ, {"TWELVEDATA_KEY": "k"}), mock.patch.object(probe, "http_get", return_value=body):
            with self.assertRaises(probe.RateLimited):
                probe.src_twelvedata("AAPL")

    def test_twelvedata_other_error_reply(self):
        body = '{"code":401,"message":"apikey is incorrect","status":"error"}'
        with mock.patch.dict(os.environ, {"TWELVEDATA_KEY": "k"}), mock.patch.object(probe, "http_get", return_value=body):
            with self.assertRaises(ValueError):
                probe.src_twelvedata("AAPL")

    def test_stooq_reply_uses_the_assumed_time_zone(self):
        csv_text = "Symbol,Date,Time,Close\nAAPL.US,2026-11-25,16:15:30,190.2\n"
        with mock.patch.object(probe, "http_get", return_value=csv_text):
            price, qt = probe.src_stooq("AAPL")
        self.assertEqual(price, 190.2)
        expected = datetime(2026, 11, 25, 15, 15, 30, tzinfo=timezone.utc).timestamp()   # 16:15 Warsaw = 15:15 UTC in winter
        self.assertEqual(qt, expected)

    def test_stooq_no_data_and_not_csv(self):
        with mock.patch.object(probe, "http_get", return_value="Symbol,Date,Time,Close\nAAPL.US,N/D,N/D,N/D\n"):
            with self.assertRaises(ValueError):
                probe.src_stooq("AAPL")
        with mock.patch.object(probe, "http_get", return_value="<html>please solve the captcha</html>"):
            with self.assertRaises(ValueError):
                probe.src_stooq("AAPL")

    def _fake_yfinance(self, market_time):
        class Ticker:
            def __init__(self, sym):
                self.history_metadata = {"regularMarketPrice": 190.25, "regularMarketTime": market_time}

            def history(self, **kw):
                return None
        mod = types.ModuleType("yfinance")
        mod.Ticker = Ticker
        return mod

    def test_yfinance_with_epoch_and_with_datetime_timestamps(self):
        with mock.patch.dict(sys.modules, {"yfinance": self._fake_yfinance(1700000000)}):
            self.assertEqual(probe.src_yfinance("AAPL"), (190.25, 1700000000.0))
        dt = datetime.fromtimestamp(1700000000, timezone.utc)
        with mock.patch.dict(sys.modules, {"yfinance": self._fake_yfinance(dt)}):
            self.assertEqual(probe.src_yfinance("AAPL"), (190.25, 1700000000.0))


class ScrubTests(unittest.TestCase):
    def test_scrub_hides_every_secret_and_ignores_empty_ones(self):
        self.assertEqual(probe.scrub("a SEK b TOK c", ["SEK", "TOK", ""]), "a *** b *** c")


if __name__ == "__main__":
    unittest.main()


class FinnhubKeyInHeader(unittest.TestCase):
    def test_quote_requests_send_the_key_in_a_header_not_the_address(self):
        import os
        from unittest import mock
        from datafeeds import probe as pr
        seen = {}

        def fake_get(url, timeout=10, headers=None):
            seen.update(url=url, headers=headers or {})
            return '{"c": 101.5, "t": 1800000000}'
        with mock.patch.object(pr, "http_get", fake_get), mock.patch.dict(os.environ, {"FINNHUB_KEY": "sekrit-key-2"}):
            self.assertEqual(pr.src_finnhub("AAA"), (101.5, 1800000000.0))
        self.assertNotIn("sekrit-key-2", seen["url"])
        self.assertEqual(seen["headers"].get("X-Finnhub-Token"), "sekrit-key-2")


class GitIgnore(unittest.TestCase):
    def test_env_files_are_never_committed(self):
        from pathlib import Path
        lines = (Path(__file__).resolve().parent.parent / ".gitignore").read_text().split()
        self.assertIn(".env", lines)
