"""Shadow tests: six strategies replayed every day on the same fact sheets, each with its own pretend account
(trading/shadow.py), and the graduation rule (trading/graduation.py)."""
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

import build_site
import sample_data
from tests.fakes import FakeMarket, daily_bars, minute_bars
from trading import graduation, settings, shadow

ET = ZoneInfo("America/New_York")
DAY = date(2026, 11, 25)
CFG = dict(settings.DEFAULTS, shadow_random_seeds=5)      # 20 in real runs; 5 keeps the tests fast
UNI = {"AAA": ("Aaa", "Tech"), "BBB": ("Bbb", "Health"), "CCC": ("Ccc", "Energy"), "DDD": ("Ddd", "Finance")}


def at(hh, mm, day=DAY):
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def market(day=DAY, n=390):
    """AAA: steady climb (Strong setups); BBB/CCC: flat; DDD: up early, then a pullback (a dip)."""
    aaa = [100.0 + i * 0.02 for i in range(n)]
    flat = [50.0] * n
    ddd = [80.0 + i * 0.06 for i in range(60)] + [83.6 - i * 0.10 for i in range(1, 31)] + [80.6] * (n - 90)
    bars = {"AAA": minute_bars(day, aaa, volume=3000.0), "BBB": minute_bars(day, flat, volume=3000.0),
            "CCC": minute_bars(day, flat, volume=3000.0), "DDD": minute_bars(day, ddd, volume=3000.0),
            "SPY": minute_bars(day, [600.0 + i * 0.01 for i in range(n)], volume=9000.0)}
    daily = {"AAA": daily_bars(day, 100.0), "BBB": daily_bars(day, 50.0, volume=800000.0),
             "CCC": daily_bars(day, 50.0, volume=800000.0), "DDD": daily_bars(day, 80.0), "SPY": daily_bars(day, 600.0)}
    return {"bars": bars, "daily": daily}


PLAN = {"date": "2026-11-25", "window": "open", "focus": [], "news": {}, "news_ok": False}


_START = shadow.START


def setUpModule():                      # these examples use days in November, before version 4 began
    shadow.START = date.min


def tearDownModule():
    shadow.START = _START


class Replay(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        build_site.d = sample_data
        os.chdir(self._old)
        self._tmp.cleanup()

    def run_day(self, plan=PLAN, md=None):
        shadow.run_day(DAY, md or market(), CFG, plan, universe=UNI)
        t = pd.read_csv("data/shadows/trades.csv") if Path("data/shadows/trades.csv").exists() else pd.DataFrame()
        return t, pd.read_csv("data/shadows/daily.csv")

    def test_a_trades_like_milton_strong_setups_in_the_planned_window(self):
        t, _ = self.run_day()
        a = t[t.shadow == "A"]
        self.assertIn("AAA", set(a.symbol))
        self.assertNotIn("BBB", set(a.symbol))
        self.assertTrue((a.entry_time >= "2026-11-25 14:35:00").all())          # not before 9:35 New York
        self.assertTrue((a.exit_time <= "2026-11-25 16:35:00").all())           # flat by the end of the window

    def test_b_ignores_the_news_focus(self):
        plan = dict(PLAN, focus=[{"symbol": "BBB"}])
        t, _ = self.run_day(plan)
        self.assertEqual(len(t[t.shadow == "A"]), 0)                              # BBB never qualifies
        self.assertIn("AAA", set(t[t.shadow == "B"].symbol))

    def test_c_always_trades_the_open_window(self):
        t, _ = self.run_day(dict(PLAN, window="midday"))
        c, a = t[t.shadow == "C"], t[t.shadow == "A"]
        self.assertTrue((c.entry_time < "2026-11-25 16:35:00").all())
        self.assertTrue((a.entry_time >= "2026-11-25 16:35:00").all())

    def test_d_buys_the_dip_not_the_climb(self):
        t, _ = self.run_day()
        self.assertEqual(set(t[t.shadow == "D"].symbol), {"DDD"})

    def test_e_mirrors_a_with_random_stocks_on_every_seed(self):
        t, daily = self.run_day()
        n_a = len(t[t.shadow == "A"])
        e = t[t.shadow == "E"]
        self.assertEqual(e.seed.nunique(), CFG["shadow_random_seeds"])
        for _, g in e.groupby("seed"):
            self.assertEqual(len(g), n_a)                                       # same number of trades as A
        self.assertGreater(e.symbol.nunique(), 1)                               # really random, not a copy of A
        self.assertEqual(len(daily[daily.shadow == "E"]), CFG["shadow_random_seeds"])

    def test_e_never_buys_what_milton_may_not_touch(self):
        md = market()
        md["daily"]["CCC"] = daily_bars(DAY, 47.0, volume=800000.0)      # CCC up ~6% on the day: VOLATILE all day
        md["daily"]["BBB"] = daily_bars(DAY, 50.0, volume=10.0)          # BBB barely trades: AVOID
        t, _ = self.run_day(md=md)
        self.assertGreater(len(t[t.shadow == "E"]), 0)
        self.assertFalse({"CCC", "BBB"} & set(t[t.shadow == "E"].symbol))

    def test_e_is_repeatable(self):
        t1, _ = self.run_day()
        Path("data/shadows/trades.csv").unlink()
        Path("data/shadows/daily.csv").unlink()
        t2, _ = self.run_day()
        pd.testing.assert_frame_equal(t1[t1.shadow == "E"].reset_index(drop=True), t2[t2.shadow == "E"].reset_index(drop=True))

    def test_g_trades_like_a_but_ranks_by_z_score(self):
        t, daily = self.run_day()
        self.assertIn("G", set(daily.shadow))
        self.assertEqual(set(t[t.shadow == "G"].symbol), set(t[t.shadow == "A"].symbol))   # one Strong stock: same picks
        self.assertIn("G", graduation.CANDIDATES)
        self.assertEqual(shadow.VERSION, 4)

    def test_f_is_cash(self):
        _, daily = self.run_day()
        f = daily[daily.shadow == "F"]
        self.assertEqual((len(f), float(f.pnl_usd.iloc[0])), (1, 0.0))

    def test_costs_are_paid_both_ways(self):
        md = market()
        flat = [50.0] * 390
        for s in ("AAA", "DDD"):
            md["bars"][s] = minute_bars(DAY, flat, volume=3000.0)
        md["daily"]["AAA"] = daily_bars(DAY, 49.0, volume=390000.0)           # up 2% on the day, then flat
        t, _ = self.run_day(md=md)
        flat_trades = t[(t.shadow == "A") & (t.symbol == "AAA")]
        if len(flat_trades):
            self.assertTrue((flat_trades.pnl_usd < 0).all())

    def test_no_peeking_at_the_future(self):
        t1, _ = self.run_day()
        os.remove("data/shadows/trades.csv")
        os.remove("data/shadows/daily.csv")
        md = market()
        cut = at(10, 40)
        for s, b in md["bars"].items():
            late = b.index >= cut
            md["bars"][s].loc[late, ["open", "high", "low", "close"]] *= np.linspace(0.5, 1.5, late.sum())[:, None]
        t2, _ = self.run_day(md=md)
        early = lambda t: t[t.entry_time < "2026-11-25 15:40:00"][["shadow", "seed", "symbol", "entry_time", "entry_fill"]] \
            .sort_values(["shadow", "seed", "entry_time", "symbol"])
        pd.testing.assert_frame_equal(early(t1).reset_index(drop=True), early(t2).reset_index(drop=True))

    def test_a_day_is_replayed_once(self):
        self.run_day()
        _, daily = self.run_day()
        self.assertEqual(len(daily[daily.shadow == "A"]), 1)
        self.assertEqual(set(daily.version), {shadow.VERSION})


def daily_frame(days, pnl):
    """pnl: {shadow: function(day_index) -> $}."""
    rows = []
    for i in range(days):
        d = str(date(2026, 1, 5) + timedelta(days=i))
        for k, f in pnl.items():
            seeds = range(3) if k == "E" else [-1]
            for s in seeds:
                rows.append({"version": shadow.VERSION, "date": d, "shadow": k, "seed": s, "trades_closed": 1, "pnl_usd": f(i) + 0.01 * s})
    return pd.DataFrame(rows)


def trades_frame(counts):
    return pd.DataFrame([{"version": shadow.VERSION, "shadow": k, "seed": -1} for k, n in counts.items() for _ in range(n)])


class Graduation(unittest.TestCase):
    NOISE = staticmethod(lambda i: 0.3 * np.sin(i * 1.7))

    def verdict(self, days, x_pnl, trades=40, a_pnl=None, e_pnl=None):
        daily = daily_frame(days, {"A": a_pnl or self.NOISE, "B": x_pnl, "C": self.NOISE, "D": self.NOISE,
                                   "E": e_pnl or self.NOISE, "F": lambda i: 0.0})
        g = graduation.status(daily, trades_frame({"A": 40, "B": trades, "C": 40, "D": 40}), CFG)
        return g["B"]

    def test_beats_a_and_e_clearly_over_enough_days_and_trades(self):
        v = self.verdict(30, lambda i: 1.0 + 0.3 * np.sin(i))
        self.assertEqual(v["status"], "ready")
        self.assertIn("needs your approval", v["text"])

    def test_not_enough_days(self):
        self.assertEqual(self.verdict(29, lambda i: 1.0 + 0.3 * np.sin(i))["status"], "too early")

    def test_not_enough_closed_trades(self):
        v = self.verdict(30, lambda i: 1.0 + 0.3 * np.sin(i), trades=24)
        self.assertEqual(v["status"], "too early")
        self.assertIn("24 of 25", v["text"])

    def test_must_beat_random_entries_too(self):
        v = self.verdict(30, lambda i: 1.0 + 0.3 * np.sin(i), e_pnl=lambda i: 1.0 + 0.3 * np.sin(i * 1.3))
        self.assertEqual(v["status"], "not better")
        self.assertIn("random", v["text"])

    def test_noise_is_not_an_edge(self):
        self.assertEqual(self.verdict(40, lambda i: 0.4 * np.sin(i * 2.3))["status"], "not better")

    def test_the_bar_is_2_standard_errors(self):
        d = settings.DEFAULTS
        self.assertEqual((d["graduation_se"], d["graduation_min_days"], d["graduation_min_trades"], d["shadow_random_seeds"]), (2.0, 30, 25, 20))


class Page(unittest.TestCase):
    def test_shadow_page_lists_every_shadow_and_the_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.getcwd()
            os.chdir(tmp)
            try:
                Path("data/shadows").mkdir(parents=True)
                daily_frame(5, {k: (lambda i: 0.1) for k in "ABCDEF"}).to_csv("data/shadows/daily.csv", index=False)
                trades_frame({"A": 3, "B": 3}).assign(date="2026-01-05", pnl_usd=0.1).to_csv("data/shadows/trades.csv", index=False)
                Path("data/milton_ledger.csv").write_text("seq,ts,trade_id,symbol,kind,cash_delta,share_delta,price,fee_usd,"
                                                          "impact_pct,cash_after,note\n1,2026-01-05 14:00:00,,,deposit,500,0,0,0,0,500,x\n")
                build_site.build(out=Path("site"), data_dir=Path("data"), now=at(16, 30))
                page = Path("site/shadows.html").read_text()
                nav = Path("site/index.html").read_text()
            finally:
                build_site.d = sample_data
                os.chdir(old)
        for k in ("Milton with Z-score ranking", "Milton as he is now", "without the news focus", "always at the Open", "dip-buyer", "Random entries", "Cash"):
            self.assertIn(k, page)
        self.assertIn("30 market days", page)
        self.assertIn("25 closed trades", page)
        self.assertIn("Too early to tell", page)
        self.assertIn("Days 5/30", page)                       # progress to graduation
        self.assertIn("SPY (the market)", page)
        self.assertNotIn("Ready: needs", page)
        self.assertIn('href="/shadows.html"', nav)


if __name__ == "__main__":
    unittest.main()


class LiveRecord(unittest.TestCase):
    """The real-world gap found on Dec 11: live Milton decides on bars that are STILL FORMING, at whatever second a check
    starts, after a Finnhub check; the evening replay sees finished bars. So the sprint saves the fact sheets it used,
    and the replay decides from those. Then shadow A must copy live Milton exactly."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()

    @staticmethod
    def live_fetch(evening):
        """What Yahoo returns DURING the day: only bars started by `now`; the newest one only partly formed."""
        def fetch(symbols, now):
            bars = {}
            for s in symbols:
                b = evening["bars"].get(s)
                if b is None:
                    continue
                b = b[b.index <= now].copy()
                if len(b):
                    frac = min(1.0, (now - b.index[-1]).total_seconds() / 60)
                    o, c = b["open"].iloc[-1], b["close"].iloc[-1]
                    b.iloc[-1, b.columns.get_loc("close")] = o + (c - o) * frac
                    b.iloc[-1, b.columns.get_loc("volume")] = b["volume"].iloc[-1] * frac
                bars[s] = b
            return {"bars": bars, "daily": {s: d for s, d in evening["daily"].items() if s in symbols}}
        return fetch

    def run_live_sprint(self, evening, plan, late_s=39, confirm=None):
        from tests.fakes import FakeConfirm
        from trading import paper_trader, sprint as sp
        cfg = dict(CFG)
        start, end = sp.bounds(plan["window"], DAY, cfg)
        focus = [f["symbol"] for f in plan.get("focus") or []] or None
        t = start + timedelta(seconds=late_s)                          # GitHub starts the job a little late
        while True:
            flatten = t >= end
            paper_trader.run(min(t, end) if not flatten else end, fetch=self.live_fetch(evening),
                             confirm=confirm or FakeConfirm(), universe=UNI, cfg=cfg, window=(start, end),
                             flatten=flatten, observe=False, news=None, focus=focus)
            if flatten:
                break
            t = min(t + timedelta(minutes=3), end)
        return pd.read_csv("data/milton_trades.csv")

    def test_shadow_a_copies_live_milton_exactly(self):
        evening = market()
        live = self.run_live_sprint(evening, PLAN)
        self.assertGreater(len(live), 1)
        self.assertTrue(Path(f"data/sprints/sheets/{DAY}.jsonl.gz").exists())
        shadow.run_day(DAY, evening, CFG, PLAN, universe=UNI)
        a = pd.read_csv("data/shadows/trades.csv")
        a = a[a.shadow == "A"]
        cols = lambda df, t, f, e: sorted(zip(df.symbol, df[t], df.plan_key, df[f].round(6), df[e]))
        self.assertEqual(cols(a, "entry_time", "entry_fill", "exit_time"),
                         cols(live, "opened_at", "entry_fill", "closed_at"))
        daily = pd.read_csv("data/shadows/daily.csv")
        self.assertEqual(set(daily[daily.shadow == "A"].basis), {"live record"})

    def test_a_price_check_that_failed_live_blocks_every_shadow(self):
        from tests.fakes import FakeConfirm
        evening = market()
        live = self.run_live_sprint(evening, PLAN, confirm=FakeConfirm({"AAA": ConnectionError("down")}))
        self.assertNotIn("AAA", set(live.symbol) if len(live) else set())
        shadow.run_day(DAY, evening, CFG, PLAN, universe=UNI)
        t = pd.read_csv("data/shadows/trades.csv")
        self.assertNotIn("AAA", set(t[t.shadow.isin(["A", "B"])].symbol))

    def test_without_a_record_the_day_is_marked_evening_bars(self):
        shadow.run_day(DAY, market(), CFG, PLAN, universe=UNI)
        daily = pd.read_csv("data/shadows/daily.csv")
        self.assertEqual(set(daily.basis), {"evening bars"})


class Sanity(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data").mkdir()
        shadow.run_day(DAY, market(), CFG, PLAN, universe=UNI)
        self.t, self.d = pd.read_csv("data/shadows/trades.csv"), pd.read_csv("data/shadows/daily.csv")

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()

    def test_cash_never_trades_and_never_earns(self):
        f = self.d[self.d.shadow == "F"]
        self.assertEqual(len(self.t[self.t.shadow == "F"]), 0)
        self.assertEqual((int(f.trades_closed.sum()), float(f.pnl_usd.sum())), (0, 0.0))

    def test_every_shadow_pays_exactly_live_miltons_costs(self):
        from trading import execution
        self.assertGreater(self.t.shadow.nunique(), 3)
        buy = execution.sim_buy(25.0, 100.0, CFG)["fill_price"] / 100.0            # what live Milton pays
        sell = execution.sim_sell(1.0, 100.0, CFG)["fill_price"] / 100.0
        for k, g in self.t.groupby("shadow"):
            np.testing.assert_allclose(g.entry_fill / g.entry_quote, buy, rtol=1e-9, err_msg=k)
            np.testing.assert_allclose(g.exit_fill / g.exit_level, sell, rtol=1e-9, err_msg=k)
            np.testing.assert_allclose(g.proceeds, g.qty * g.exit_fill, rtol=1e-6, err_msg=k)
        self.assertTrue((self.t.entry_fill > self.t.entry_quote).all() and (self.t.exit_fill < self.t.exit_level).all())

    def test_spy_benchmark_for_the_same_window(self):
        spy = pd.read_csv("data/shadows/spy.csv")
        self.assertEqual(list(spy.date), [str(DAY)])
        self.assertLess(abs(float(spy.pnl_usd.iloc[0])), 25.0)
