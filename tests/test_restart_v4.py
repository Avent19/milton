"""The Dec 31 restart (shadow version 4): the held items of the Dec 30 review, fixed together so the 30-day count
restarts only once."""
import gzip
import json
import os
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import pandas as pd

import build_site
import main
from datafeeds import market_calendar, market_data
from strategy import decision_weigher as weigher
from tests import test_main, test_shadow
from tests.fakes import FakeConfirm, FakeMarket, daily_bars, minute_bars
from tests.test_planner import CFG as PCFG, UNI as PUNI, PlannerTest, et, write_news
from tests.test_paper_trader import DAY, UNI, TraderTest, at, market
from tests.test_shadow import CFG as SCFG, UNI as SUNI
from trading import brain, news, paper_trader, planner, review, scanner, settings, shadow, sprint

CFG = dict(settings.DEFAULTS)


def observations(days=20, strong_ret=-0.5, high_ret=0.0):
    """Every day: 2 Strong stocks (above VWAP, rising) and 2 Weak ones. Strong ones earn `strong_ret` more than Weak;
    a Strong stock near its high earns `high_ret` more than the other Strong one."""
    rows = []
    for i in range(days):
        d, wig = str(date(2026, 10, 1) + timedelta(days=i)), 0.02 * (i % 3)
        for j, (b, near) in enumerate((("STRONGER", 1), ("STRONGER", 0), ("WEAK", 0), ("WEAK", 0))):
            s = int(b == "STRONGER")
            r = {"id": f"{d}|{j}", "ts": f"{d} 15:00:00", "date": d, "symbol": "X", "bucket": b, "status": "done", "price": 1.0,
                 "r_balanced": wig + s * strong_ret + near * high_ret + (0.01 * (i % 2) if near else 0)}
            r.update({f"f_{k}": 0 for k in brain.FACTOR_KEYS})
            r.update(f_strong=s, f_above_vwap=s, f_rising_30m=s, f_near_high=near)
            rows.append(r)
    return pd.DataFrame(rows)


class LockOut(TraderTest):
    """He buys only Strong setups. "Strong stocks do worse than the others" must not block every possible buy; what may
    block one is a factor that does worse AMONG Strong setups."""
    def learning(self, obs):
        Path("data/observations").mkdir()
        obs.to_csv("data/observations/2026-10.csv", index=False)
        return dict(settings.DEFAULTS, practice_goal=0)

    def test_the_old_comparison_really_said_strong_hurts(self):
        st = brain.factor_stats(observations(), CFG)
        self.assertEqual([brain.verdict(st[k], CFG) for k in ("strong", "above_vwap", "rising_30m")], ["Hurts"] * 3)

    def test_he_can_buy_although_strong_setups_do_worse_than_others(self):
        res = self.run_at(at(10, 30), market(), cfg=self.learning(observations()))
        self.assertEqual((res["mode"], res["bought"]), ("learning", ["AAA"]))

    def test_a_factor_that_hurts_among_strong_setups_still_blocks(self):
        res = self.run_at(at(10, 30), market(), cfg=self.learning(observations(high_ret=-0.8)))
        self.assertEqual(res["bought"], [])
        self.assertIn("near the high", " ".join(self.journal()["text"].astype(str)))

    def test_buying_stats_can_never_judge_what_every_strong_setup_has(self):
        st = brain.buying_stats(observations(), CFG)
        for k in ("strong", "above_vwap", "rising_30m"):
            self.assertEqual(brain.verdict(st[k], CFG), "Not sure yet")

    def test_old_files_without_a_bucket_column(self):
        self.assertEqual(brain.buying_stats(observations().drop(columns="bucket"), CFG)["near_high"]["n"], 0)
        self.assertEqual(brain.buying_stats(pd.DataFrame(), CFG)["near_high"]["n"], 0)


def setUpModule():
    test_shadow.setUpModule()


def tearDownModule():
    test_shadow.tearDownModule()


class Shadows(test_shadow.Replay):
    """(also reruns the Replay tests)"""
    def live_trades(self, rows):
        pd.DataFrame([{"opened_at": a, "closed_at": b, "status": "closed"} for a, b in rows]).to_csv("data/milton_trades.csv", index=False)

    def counts(self, key, history=0, live=3, start=1):
        h = pd.DataFrame([{"shadow": key, "seed": -1}] * history, columns=["shadow", "seed"])
        return shadow._counts(h, key, -1, start, live and (live, live))

    def test_a_always_uses_live_miltons_own_count(self):
        self.assertEqual(self.counts("A", history=7, live=12, start=10), (12, 12))

    def test_the_others_rotate_on_their_own_trades_but_leave_practice_together(self):
        self.assertEqual(self.counts("B", history=7, live=12, start=10), (17, 12))

    def test_live_counts_only_look_at_earlier_days(self):
        self.live_trades([("2026-11-24 15:00:00", "2026-11-24 16:00:00"), ("2026-11-25 15:00:00", "2026-11-25 16:00:00")])
        self.assertEqual(shadow.live_counts("2026-11-25"), (1, 1))

    def test_the_veto_uses_buying_stats_like_live_milton(self):
        Path("data/observations").mkdir()
        observations().to_csv("data/observations/2026-10.csv", index=False)
        self.live_trades([("2026-11-01 15:00:00", "2026-11-01 16:00:00")] * 25)                # learning mode
        t, _ = self.run_day()
        self.assertGreater(len(t[t.shadow == "A"]), 0)

    def test_whole_seconds_like_live(self):
        """Checks are saved at 10:00:00.000284; live stores 10:00:00. The 30-minute limit must fire 30 minutes later."""
        cfg = dict(SCFG, start_cash=500.0)
        acc = shadow.Account("A", -1, cfg, "open", 0, 0)
        t0 = at(10, 0).replace(microsecond=284)
        plan = brain.plan("tight_fast")
        bars = minute_bars(DAY, [100.0] * 90)
        acc.buy({"symbol": "AAA", "sector": "Tech"}, plan, t0, 25.0, 100.0)
        shadow._exits(acc, {"bars": {"AAA": bars}}, at(10, 30).replace(microsecond=100), at(15, 50), False, {"AAA": 100.0})
        self.assertEqual([d["reason"] for d in acc.done], ["time limit"])

    def test_a_stop_in_the_entry_minute_counts_like_live(self):
        acc = shadow.Account("A", -1, SCFG, "open", 0, 0)
        lows = [100.0] * 90
        lows[30] = 90.0                                                                          # the 10:00 bar
        bars = minute_bars(DAY, [100.0] * 90, lows=lows)
        acc.buy({"symbol": "AAA", "sector": "Tech"}, brain.plan("balanced"), at(10, 0).replace(microsecond=284), 25.0, 100.0)
        shadow._exits(acc, {"bars": {"AAA": bars}}, at(10, 3), at(15, 50), False, {})
        self.assertEqual([d["reason"] for d in acc.done], ["stop loss"])


class CleanStart(unittest.TestCase):
    def test_version_4_starts_on_dec_31(self):
        self.assertEqual((shadow.VERSION, build_site.FREEZE[0]), (4, date(2026, 12, 31)))

    def test_days_before_the_start_are_never_scored(self):
        with mock.patch.object(shadow, "START", date(2026, 12, 31)), mock.patch.object(shadow, "replay", side_effect=AssertionError("must not run")):
            self.assertFalse(shadow.run_day(date(2026, 12, 30), {}, CFG, {}))

    def test_the_freeze_is_exactly_30_market_days_and_begins_with_the_scores(self):
        self.assertEqual(build_site.FREEZE, (date(2026, 12, 31), date(2027, 2, 12)))
        self.assertEqual(build_site.freeze_progress(datetime(2026, 12, 31, 18, tzinfo=timezone.utc)), (1, 30))


class DipAtTheLow(unittest.TestCase):
    def sheet(self, pos):
        from types import SimpleNamespace
        return SimpleNamespace(bucket="WEAK", facts={"day_pct": 1.0, "range_pos": pos, "mom_30": -0.5, "rvol": 1.5})

    def test_a_stock_exactly_at_its_low_is_the_deepest_dip(self):
        self.assertEqual([weigher.DIP.wants(self.sheet(p)) for p in (0.0, 0.4, 0.41, None)], [True, True, False, False])


class YesterdaysClose(unittest.TestCase):
    """Dec 23: Yahoo's daily history lacked Dec 22, so Dec 21's close was used as "yesterday" for all 33 stocks."""
    TODAY, YDAY = date(2026, 12, 23), date(2026, 12, 22)

    def t(self, hh, mm):
        return at(hh, mm, self.TODAY)

    def md(self, yday_minutes=390):
        yday = minute_bars(self.YDAY, [110.0] * (yday_minutes - 1) + [111.0], volume=1000.0)
        today = minute_bars(self.TODAY, [111.0 + i * 0.02 for i in range(60)], volume=3000.0)
        return {"bars": {"AAA": pd.concat([yday, today])}, "daily": {"AAA": daily_bars(self.YDAY, 100.0)}}  # ends Dec 21

    def test_previous_session_skips_weekends_and_holidays(self):
        self.assertEqual(market_calendar.previous_session(date(2026, 12, 28)), date(2026, 12, 24))
        self.assertEqual(market_calendar.previous_session(date(2027, 1, 4)), date(2026, 12, 31))
        self.assertIsNone(market_calendar.previous_session(date(2026, 1, 2)))                    # 2025 is not covered

    def test_a_missing_day_is_rebuilt_from_the_minute_bars(self):
        md = market_data.fill_missing_days(self.md(), self.t(10, 30))
        last = md["daily"]["AAA"].iloc[-1]
        self.assertEqual((md["daily"]["AAA"].index[-1].date(), last["close"], last["volume"]), (self.YDAY, 111.0, 390000.0))
        f = scanner.features(md["bars"]["AAA"], md["daily"]["AAA"], self.t(10, 30), "Tech")
        self.assertEqual(f["prev_close"], 111.0)

    def test_today_is_never_added_as_a_finished_day(self):
        md = market_data.fill_missing_days(self.md(), self.t(10, 30))
        self.assertNotIn(self.TODAY, [x.date() for x in md["daily"]["AAA"].index])

    def test_half_a_day_of_minute_bars_is_not_trusted(self):
        md = market_data.fill_missing_days(self.md(yday_minutes=200), self.t(10, 30))
        self.assertEqual(len(md["daily"]["AAA"]), 20)

    def test_an_old_close_is_never_called_yesterdays(self):
        md = self.md()
        f = scanner.features(md["bars"]["AAA"], md["daily"]["AAA"], self.t(10, 30), "Tech")
        self.assertIsNone(f["prev_close"])
        self.assertEqual(scanner.bucket(f, CFG)[0], "AVOID")

    def test_the_real_download_repairs_itself(self):
        import sys
        import types
        md = self.md()
        fake = types.SimpleNamespace(download=lambda *a, **k: k["interval"])
        with mock.patch.dict(sys.modules, {"yfinance": fake}), \
                mock.patch.object(market_data, "split_download", lambda df, s, intraday=True: md["bars"] if df == "1m" else md["daily"]):
            got = market_data.fetch(["AAA"], self.t(10, 30))
        self.assertEqual(got["daily"]["AAA"].index[-1].date(), self.YDAY)


class LatePlan(PlannerTest):
    def test_a_window_that_is_over_is_not_chosen(self):
        for hh, mm, want in ((7, 0, "open"), (10, 45, "open"), (11, 10, "midday"), (11, 45, "midday"), (13, 10, "close")):
            self.assertEqual(self.plan(et(2, hh, mm))["window"], want, (hh, mm))

    def test_the_starting_rule_does_not_pick_a_finished_midday(self):
        write_news([("AAA", (2, 6, 0), "Aaa FDA approval", 1, True), ("AAA", (2, 6, 5), "Aaa merger", 1, True)])
        self.assertEqual(self.plan(et(2, 7, 0))["window"], "midday")
        self.assertEqual(self.plan(et(2, 13, 20))["window"], "close")

    def test_the_backup_plan_too(self):
        self.assertEqual(planner.backup(et(2, 11, 45), PCFG, "x")["window"], "midday")

    def test_nothing_left_today_says_so(self):
        p = self.plan(et(2, 15, 40))
        self.assertIn("too late", p["why"])
        self.assertEqual(sprint.phase(et(2, 15, 46), p, set(), PCFG), "idle")


class NewsOutage(test_main.Phases):
    def collect_with(self, bad):
        def fetch(symbol, start, end):
            if symbol in bad:
                raise ConnectionError("HTTP 429")
            return []
        return news.collect(test_main.et(7, 0), fetch, PUNI, pause=0, environ={"FINNHUB_KEY": "k"})

    def test_a_full_outage_is_not_called_ok(self):
        self.assertEqual(self.collect_with(set(PUNI))["status"], "failed")

    def test_mostly_failed_is_not_ok_either(self):
        self.assertEqual(self.collect_with({"AAA", "BBB", "CCC", "DDD"})["status"], "failed")

    def test_one_failed_stock_is_fine(self):
        self.assertEqual(self.collect_with({"AAA"})["status"], "ok")

    def test_a_crash_while_collecting_does_not_cost_the_plan(self):
        def boom(now, **kw):
            raise ValueError("bad headline time")
        self.f.collect = boom
        self.assertEqual(self.go(test_main.et(7, 2)), "plan")
        self.assertEqual(self.f.calls, [("plan", False)])


if __name__ == "__main__":
    unittest.main()
