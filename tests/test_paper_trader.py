"""Scenario tests for the paper trader. Every test runs in an EMPTY temp folder with FAKE price feeds.
After every scenario the money invariants are checked:
  - cash is never negative
  - the ledger and the trade list agree (reconcile)
  - equity - start == realized + unrealized
"""
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from tests.fakes import FakeConfirm, FakeMarket, daily_bars, minute_bars
from trading import ledger, paper_trader, settings

ET = ZoneInfo("America/New_York")
DAY = date(2026, 11, 25)
UNI = {"AAA": ("Aaa Inc", "Tech"), "BBB": ("Bbb Corp", "Health")}


def at(hh, mm, day=DAY):
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def path_from(start_price, until, step=0.05, day=DAY, start="09:30"):
    """Steadily rising 1-minute closes from 09:30 up to (not including) `until` (HH:MM)."""
    h, m = (int(x) for x in until.split(":"))
    n = (h * 60 + m) - (9 * 60 + 30)
    return [round(start_price + i * step, 4) for i in range(n)]


def market(until="10:30", aaa=None, bbb=None, day=DAY, extra_days=None):
    aaa = aaa if aaa is not None else path_from(100.0, until)
    bbb = bbb if bbb is not None else [50.0] * len(aaa)               # flat: a Weak stock, never bought
    bars = {"AAA": minute_bars(day, aaa, volume=2000.0), "BBB": minute_bars(day, bbb, volume=2000.0),
            "SPY": minute_bars(day, path_from(600.0, until, 0.01)[: len(aaa)], volume=9000.0)}
    for d, extra in (extra_days or {}).items():
        for s in bars:
            bars[s] = pd.concat([extra[s], bars[s]]).sort_index()
    daily = {"AAA": daily_bars(day, 100.0), "BBB": daily_bars(day, 50.0, volume=800000.0), "SPY": daily_bars(day, 600.0)}
    return FakeMarket(bars, daily)


class TraderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()

    def run_at(self, now, mk, confirm=None, cfg=None):
        res = paper_trader.run(now, fetch=mk, confirm=confirm or FakeConfirm(), universe=UNI, cfg=cfg)
        self.check_books()
        return res

    def trades(self):
        p = Path("data/milton_trades.csv")
        return pd.read_csv(p) if p.exists() else pd.DataFrame()

    def journal(self):
        return pd.read_csv("data/journal.csv")

    def check_books(self):
        if not Path("data/milton_ledger.csv").exists():
            return
        led = ledger.read()
        self.assertGreaterEqual(led["cash_after"].min(), -0.01, "cash went negative")
        t = self.trades()
        if t.empty:
            t = pd.DataFrame(columns=["id", "stake", "proceeds", "qty", "qty_open"])
        rec = ledger.reconcile(t)
        self.assertTrue(rec["ok"], rec["problems"])
        if not Path("data/equity_log.csv").exists():
            return
        eq = pd.read_csv("data/equity_log.csv").iloc[-1]
        start = settings.DEFAULTS["start_cash"]
        self.assertAlmostEqual(eq["equity"] - start, eq["realized"] + eq["unrealized"], delta=0.0001)   # 6-decimal rounding


class Basics(TraderTest):
    def test_first_run_opens_the_account_and_buys_a_confirmed_strong_setup(self):
        res = self.run_at(at(10, 30), market())
        led = ledger.read()
        self.assertEqual(led.iloc[0]["kind"], "deposit")
        t = self.trades()
        self.assertEqual(list(t["symbol"]), ["AAA"])                      # BBB is flat: Weak, not bought
        self.assertEqual(t.iloc[0]["status"], "open")
        self.assertAlmostEqual(t.iloc[0]["stake"], 25.0)
        self.assertAlmostEqual(led.iloc[-1]["cash_after"], 475.0)
        self.assertEqual(res["bought"], ["AAA"])
        self.assertTrue(Path("data/watchlist.csv").exists())

    def test_a_held_stock_is_not_bought_twice(self):
        self.run_at(at(10, 30), market())
        self.run_at(at(10, 37), market("10:37"))
        self.assertEqual(len(self.trades()), 1)

    def test_market_closed_today_writes_nothing(self):
        res = self.run_at(at(11, 0, date(2026, 11, 26)), market())         # Thanksgiving
        self.assertEqual(res["status"], "closed")
        self.assertFalse(Path("data/milton_ledger.csv").exists())

    def test_disabled_does_nothing(self):
        res = self.run_at(at(10, 30), market(), cfg=dict(settings.DEFAULTS, enabled=False))
        self.assertEqual(res["status"], "disabled")
        self.assertEqual(self.trades().shape[0], 0)


class DataQuality(TraderTest):
    def test_sources_that_disagree_mean_no_buy(self):
        self.run_at(at(10, 30), market(), confirm=FakeConfirm(default_gap=0.9))
        self.assertTrue(self.trades().empty)
        self.assertIn("disagree", " ".join(self.journal()["text"].astype(str)))

    def test_no_second_source_means_no_buy(self):
        self.run_at(at(10, 30), market(), confirm=FakeConfirm({"AAA": ConnectionError("down")}))
        self.assertTrue(self.trades().empty)
        self.assertIn("could not confirm", " ".join(self.journal()["text"].astype(str)))

    def test_stale_prices_mean_no_buy(self):
        mk = market("10:30")
        self.run_at(at(10, 45), mk)                                         # newest bar is 15 minutes old
        self.assertTrue(self.trades().empty)

    def test_a_download_failure_is_logged_not_a_crash(self):
        res = self.run_at(at(10, 30), FakeMarket(fail=True))
        self.assertEqual(res["status"], "no_data")
        self.assertIn("could not download prices", " ".join(self.journal()["text"].astype(str)))


class Honesty(TraderTest):
    def test_a_trade_is_never_stamped_in_the_future(self):
        now = at(10, 30) + timedelta(seconds=37)
        self.run_at(now, market("10:31"))                                 # the 10:30 bar is still forming
        t = self.trades().iloc[0]
        self.assertLessEqual(pd.Timestamp(t["opened_at"], tz="UTC"), pd.Timestamp(now))
        self.assertNotIn("Price 0 s old", " ".join(self.journal()["sub"].fillna("").astype(str)))

    def test_no_sale_after_the_market_has_closed_it_waits_for_the_next_open(self):
        self.run_at(at(10, 30), market())
        day_path = [103.0] * 390                                             # sideways all day, no stop or target
        self.run_at(at(16, 20), market("16:00", aaa=day_path))            # the closing run came 50 minutes late
        t = self.trades().iloc[0]
        self.assertEqual(t["status"], "open")
        self.assertIn("market had already closed", " ".join(self.journal()["text"].astype(str)))
        nxt = date(2026, 11, 27)
        mk = market("10:00", aaa=[103.5] * 30, day=nxt)
        mk.bars["AAA"] = pd.concat([minute_bars(DAY, [103.0] * 390, volume=2000.0), mk.bars["AAA"]])
        self.run_at(at(10, 0, nxt), mk)
        t = self.trades().iloc[0]
        self.assertEqual(t["status"], "closed")
        self.assertIn("held overnight", t["reason"])

    def test_stale_second_source_is_not_a_confirmation(self):
        self.run_at(at(10, 30), market(), confirm=FakeConfirm(age=4000.0))
        self.assertTrue(self.trades().empty)
        self.assertIn("too old to confirm", " ".join(self.journal()["text"].astype(str)))

    def test_second_source_without_a_timestamp_is_not_a_confirmation(self):
        self.run_at(at(10, 30), market(), confirm=FakeConfirm(age=None))
        self.assertTrue(self.trades().empty)

    def test_spy_is_compared_over_the_same_minutes_as_the_trade(self):
        self.run_at(at(10, 30), market())
        aaa = path_from(100.0, "10:30") + [95.0] * 60                      # stop hit at 10:30
        mk = market("11:30", aaa=aaa)
        base = path_from(600.0, "10:30", 0.01)
        spy = base + [base[-1]] + [700.0] * 59                               # SPY jumps one minute AFTER the stop
        mk.bars["SPY"] = minute_bars(DAY, spy, volume=9000.0)
        self.run_at(at(11, 30), mk)
        t = self.trades().iloc[0]
        self.assertEqual(t["reason"], "stop loss")
        self.assertLess(abs(t["spy_return_pct"]), 1.0)                     # not the +16% jump that came later


class Exits(TraderTest):
    def test_take_profit_between_runs(self):
        self.run_at(at(10, 30), market())
        entry = self.trades().iloc[0]
        target = entry["entry_fill"] * (1 + entry["tp"] / 100)
        path = path_from(100.0, "10:30") + [round(106.0 + i * 0.01, 4) for i in range(30)]   # jumps 3% at 10:30
        self.run_at(at(11, 0), market(aaa=path))
        t = self.trades().iloc[0]
        self.assertEqual(t["status"], "closed")
        self.assertEqual(t["reason"], "take profit")
        self.assertGreater(t["return_pct"], 0)
        self.assertIsInstance(t["lesson"], str)
        self.assertAlmostEqual(t["exit_level"], target, places=6)

    def test_stop_loss_between_runs(self):
        self.run_at(at(10, 30), market())
        path = path_from(100.0, "10:30") + [95.0] * 30
        self.run_at(at(11, 0), market(aaa=path))
        t = self.trades().iloc[0]
        self.assertEqual(t["reason"], "stop loss")
        self.assertLess(t["return_pct"], 0)

    def test_last_run_of_the_day_closes_everything(self):
        self.run_at(at(10, 30), market())
        flat_after = path_from(100.0, "10:30") + [103.0] * (5 * 60 + 7)        # drifts sideways until 15:37
        self.run_at(at(15, 37), market(aaa=flat_after))
        t = self.trades().iloc[0]
        self.assertEqual(t["status"], "closed")
        self.assertIn(t["reason"], {"closed before the bell", "time limit"})
        self.assertTrue(self.trades()["status"].eq("closed").all())

    def test_no_new_buys_late_in_the_day(self):
        self.run_at(at(15, 7), market("15:07"))
        self.assertTrue(self.trades().empty)


class Breaker(TraderTest):
    def test_daily_loss_limit_stops_buying(self):
        self.run_at(at(10, 30), market())
        eq = pd.read_csv("data/equity_log.csv")
        eq.loc[0, "equity"] = 520.0                                        # pretend we started the day $20 higher
        eq.to_csv("data/equity_log.csv", index=False)
        self.run_at(at(11, 0), market("11:00", bbb=path_from(50.0, "11:00", 0.015)))   # BBB is now a strong setup
        self.assertNotIn("BBB", list(self.trades()["symbol"]))
        self.assertIn("daily loss limit", " ".join(self.journal()["text"].astype(str)))


class Learning(TraderTest):
    def test_observations_are_recorded_and_resolved(self):
        self.run_at(at(10, 30), market())
        files = list(Path("data/observations").glob("*.csv"))
        self.assertEqual(len(files), 1)
        obs = pd.read_csv(files[0])
        self.assertEqual(set(obs["symbol"]), {"AAA", "BBB"})
        self.assertTrue(obs["status"].eq("open").all())
        self.run_at(at(16, 30), market("16:00"))                           # after the close: everything resolves
        obs = pd.read_csv(files[0])
        self.assertTrue(obs["status"].isin(["done"]).all(), obs["status"].tolist())

    def test_the_first_log_line_is_taken_after_the_buys(self):
        self.run_at(at(10, 30), market())
        eq = pd.read_csv("data/equity_log.csv").iloc[0]
        self.assertEqual(eq["open_positions"], 1)
        self.assertAlmostEqual(eq["cash"], 475.0)
        self.assertGreater(eq["market_value"], 24.0)

    def test_spy_price_is_logged_every_run_for_the_scoreboard(self):
        self.run_at(at(10, 30), market())
        eq = pd.read_csv("data/equity_log.csv")
        self.assertAlmostEqual(eq["spy"].iloc[-1], path_from(600.0, "10:30", 0.01)[-1])

    def test_mode_is_counted_from_closed_trades(self):
        res = self.run_at(at(10, 30), market())
        self.assertEqual(res["mode"], "practice")


if __name__ == "__main__":
    unittest.main()


class SprintMode(TraderTest):
    """Trading inside a sprint window (trading/sprint.py drives these calls every 3 minutes)."""
    WIN = (at(9, 35), at(11, 35))

    def go(self, now, mk, **kw):
        res = paper_trader.run(now, fetch=mk, confirm=FakeConfirm(), universe=UNI, window=self.WIN, observe=False, **kw)
        self.check_books()
        return res

    def test_buys_inside_the_window(self):
        self.assertEqual(self.go(at(10, 30), market())["bought"], ["AAA"])

    def test_no_new_buys_in_the_last_15_minutes(self):
        self.assertEqual(self.go(at(11, 25), market("11:25", aaa=path_from(100.0, "11:25", 0.02)))["bought"], [])

    def test_no_buys_outside_the_window(self):
        self.assertEqual(self.go(at(12, 30), market("12:30", aaa=path_from(100.0, "12:30", 0.015)))["bought"], [])

    def test_the_final_check_closes_everything(self):
        self.go(at(10, 30), market())
        self.go(at(11, 35), market("11:35", aaa=path_from(100.0, "10:30") + [103.0] * 65), flatten=True)
        t = self.trades().iloc[0]
        self.assertEqual(t["status"], "closed")
        self.assertIn(t["reason"], {"end of the sprint", "time limit"})

    def test_sprints_do_not_write_observations(self):
        self.go(at(10, 30), market())
        self.assertFalse(Path("data/observations").exists())

    def test_only_focus_stocks_are_bought_when_the_plan_has_some(self):
        both = market(bbb=path_from(60.0, "10:30", 0.02))                   # AAA and BBB are both strong setups
        both.daily["BBB"] = daily_bars(DAY, 60.0, volume=390000.0)          # BBB twice as busy as usual today
        self.assertEqual(self.go(at(10, 30), both, focus=["BBB"])["bought"], ["BBB"])

    def test_a_focus_stock_without_a_setup_means_no_trade(self):
        self.assertEqual(self.go(at(10, 30), market(), focus=["BBB"])["bought"], [])       # BBB is flat: no setup

    def test_news_from_the_scout_is_recorded_with_the_trade(self):
        self.go(at(10, 30), market(), news={"AAA": 3})
        flags = json.loads(self.trades().iloc[0]["flags"])
        self.assertTrue(flags["in_news"])


class GeminiReview(TraderTest):
    """Bugs found by an outside review (Gemini), checked and confirmed before fixing."""

    def test_a_full_sector_does_not_stop_buying_in_other_sectors(self):
        uni = {"AAA": ("Aaa", "Tech"), "CCC": ("Ccc", "Tech"), "BBB": ("Bbb", "Health")}
        cfg = dict(settings.DEFAULTS, max_group_exposure_pct=5.5)          # $27.50 per sector: room for one $25 bet
        flat_then_up = lambda step: [100.0] * 60 + [round(100.0 + i * step, 4) for i in range(1, 31)]
        def mk(until, ccc, bbb):
            n = len(path_from(100.0, until))
            aaa = (path_from(100.0, "10:30") + [102.95] * 60)[:n]           # AAA goes sideways after the buy: stays open
            bars = {"AAA": minute_bars(DAY, aaa, volume=3000.0),
                    "CCC": minute_bars(DAY, ccc[:n], volume=3000.0), "BBB": minute_bars(DAY, bbb[:n], volume=3000.0),
                    "SPY": minute_bars(DAY, path_from(600.0, until, 0.01), volume=9000.0)}
            return FakeMarket(bars, {s: daily_bars(DAY, 600.0 if s == "SPY" else 100.0) for s in bars})
        paper_trader.run(at(10, 30), fetch=mk("10:30", [100.0] * 60, [100.0] * 60), confirm=FakeConfirm(), universe=uni, cfg=cfg)
        self.assertEqual(list(self.trades()["symbol"]), ["AAA"])
        # 10:55: CCC (Tech, the higher score) no longer fits next to AAA; BBB (Health) must still be bought
        res = paper_trader.run(at(10, 55), fetch=mk("10:55", flat_then_up(0.12), flat_then_up(0.08)), confirm=FakeConfirm(),
                               universe=uni, cfg=cfg)
        self.check_books()
        self.assertEqual(res["bought"], ["BBB"])

    def test_the_trader_learns_from_every_month_like_the_planner_and_site_do(self):
        Path("data/observations").mkdir(parents=True)
        for m in ("2026-08", "2026-09", "2026-10", "2026-11"):
            pd.DataFrame([{"id": f"{m}|X", "date": f"{m}-10", "symbol": "X", "r_balanced": 0.1}]).to_csv(
                f"data/observations/{m}.csv", index=False)
        r = paper_trader.Run(at(10, 30), dict(settings.DEFAULTS), market(), FakeConfirm(), UNI)
        self.assertEqual(len(r.load_obs()), 4)

    def test_buys_at_the_worse_of_the_two_confirmed_prices(self):
        self.run_at(at(10, 30), market(), confirm=FakeConfirm(default_gap=0.3))       # Finnhub 0.3% higher
        t = self.trades().iloc[0]
        cost = 1 + (settings.DEFAULTS["half_spread_pct"] + settings.DEFAULTS["slippage_pct"]) / 100
        self.assertAlmostEqual(t["entry_fill"], t["quote2"] * cost, places=6)

    def test_a_lower_second_price_does_not_make_the_entry_cheaper(self):
        self.run_at(at(10, 30), market(), confirm=FakeConfirm(default_gap=-0.3))      # Finnhub 0.3% lower
        t = self.trades().iloc[0]
        cost = 1 + (settings.DEFAULTS["half_spread_pct"] + settings.DEFAULTS["slippage_pct"]) / 100
        self.assertAlmostEqual(t["entry_fill"], t["quote"] * cost, places=6)


class BarBoundary(unittest.TestCase):
    """Outside review (Dec 11): a check that lands exactly on a minute mark must not read the bar that opens at that
    same instant (the scanner never does: idx < now). last_price() follows the same rule."""
    def test_a_bar_opening_exactly_now_is_not_used(self):
        day = date(2026, 11, 25)
        bars = minute_bars(day, [100.0, 101.0, 150.0])                  # 9:30, 9:31, 9:32
        r = paper_trader.Run(None, dict(settings.DEFAULTS), None, None, {})
        r.md = {"bars": {"X": bars}}
        at_932 = datetime(2026, 11, 25, 9, 32, tzinfo=ET).astimezone(timezone.utc)
        r.now = at_932
        self.assertEqual(r.last_price("X")[0], 101.0)                    # not 150.0: that bar opens at 9:32:00
        r.now = at_932 + timedelta(seconds=20)
        self.assertEqual(r.last_price("X")[0], 150.0)                    # 20 s later the 9:32 bar has started
