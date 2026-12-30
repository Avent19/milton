"""Website and regime-report bugs found in the Dec 30 review. Display only: nothing here touches trading."""
import gzip
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

import build_site
import sample_data
from research import milton_regime_review as rr
from site_kit import kit
from tests import test_live_tab, test_research
from tests.fakes import FakeConfirm
from tests.test_next_update import CFG, PLAN, et
from tests.test_paper_trader import UNI, market
from trading import paper_trader

ROOT = Path(__file__).resolve().parent.parent


class TimesInTheHeader(unittest.TestCase):
    def test_a_new_york_time_is_converted_before_it_is_labelled_utc(self):
        due = build_site.next_update(et(12, 1, 13, 40), PLAN, CFG)                     # the review, 16:20 New York
        self.assertEqual(kit._iso(due), "2026-12-01T21:20:00Z")

    def test_the_alarm_after_a_sprint_waits_for_the_review_plus_90_minutes(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                Path("data").mkdir()
                paper_trader.run(et(12, 1, 11, 40), fetch=market("11:40", day=date(2026, 12, 1)), confirm=FakeConfirm(), universe=UNI)
                Path("data/day_plan.json").write_text(json.dumps(dict(PLAN, start="2026-12-01 16:35:00")))
                build_site.build(out=Path("site"), data_dir=Path("data"), now=et(12, 1, 13, 40))
                page = Path("site/index.html").read_text()
            finally:
                build_site.d = sample_data
                os.chdir(old)
        self.assertIn('data-next="2026-12-01T22:50:00Z"', page)

    def test_the_live_feed_tag_switches_itself_off(self):
        old = kit.LIVE_UNTIL
        try:
            kit.LIVE_UNTIL = et(12, 1, 13, 35)
            self.assertRegex(kit.header(), r'class="tg feed-live" data-live-until="2026-12-01T18:35:00Z"')
        finally:
            kit.LIVE_UNTIL = old
        self.assertIn("[FEED: <b>IDLE</b>]", kit.JS)


class LiveAndResults(test_live_tab.LiveTab):
    def test_closed_trades_show_the_rating_he_bought_them_at(self):
        day = test_live_tab.DAY
        w = (self.t(9, 35), self.t(11, 35))
        paper_trader.run(self.t(10, 30), fetch=market(day=day), confirm=FakeConfirm(), universe=UNI, window=w, observe=False)
        held = self.site(self.t(10, 31))["results.html"]
        paper_trader.run(self.t(11, 35), fetch=market("11:35", day=day), confirm=FakeConfirm(), universe=UNI, window=w,
                         flatten=True, observe=False)
        wl = pd.read_csv("data/watchlist.csv")
        wl["bucket"] = "WEAK"                                                          # the rating NOW is different
        wl.to_csv("data/watchlist.csv", index=False)
        page = self.site(self.t(14, 0))["results.html"]
        for html in (held, page):
            rows = [r for r in re.findall(r"<tr data-trade.*?</tr>", html) if "AAA" in r and ("Strong" in r or "Weak" in r)]
            self.assertTrue(rows)
            self.assertTrue(all("Strong" in r and "Weak" not in r for r in rows), rows)

    def t(self, hh, mm):
        return test_live_tab.at(hh, mm)

    def test_an_older_sprint_is_called_the_last_one_with_trades(self):
        self.trade_today()
        live = self.site(test_live_tab.at(10, 0, date(2026, 12, 3)))["live.html"]
        self.assertIn("Last sprint with trades (Dec 01)", live)


class SmallNumbers(unittest.TestCase):
    def test_small_amounts_show_cents(self):
        self.assertEqual([kit.money(x) for x in (0.0225, -0.13, 1234.5, 0.0, -0.001)],
                         ["+$0.02", "-$0.13", "+$1,234.50", "+$0.00", "+$0.00"])

    def test_factor_bars_are_drawn_against_the_biggest_effect(self):
        scale = build_site.factor_scale([("g", [("a", -0.16, 0.1), ("b", 0.04, 0.1)])])
        self.assertAlmostEqual(scale, 0.16)
        self.assertIn("width:50.0%", build_site.factor_bar(-0.16, scale))
        self.assertIn("width:12.5%", build_site.factor_bar(0.04, scale))

    def test_no_effects_yet_does_not_divide_by_zero(self):
        self.assertGreater(build_site.factor_scale([("g", [("a", 0.0, None)])]), 0)

    def with_data(self, **kw):
        self.addCleanup(setattr, build_site, "d", sample_data)
        base = {k: getattr(sample_data, k) for k in dir(sample_data) if k.isupper()}
        build_site.d = SimpleNamespace(**{**base, **kw})

    def test_practice_never_counts_past_its_goal(self):
        self.with_data(PRACTICE_GOAL=20, PRACTICE_LOG=[sample_data.PRACTICE_LOG[0]] * 21)
        self.assertEqual(build_site.practice_progress()[:2], (20, 20))

    def test_need_5_trades_only_while_there_are_fewer(self):
        self.with_data(CLOSED=[sample_data.CLOSED[0]] * 5)
        self.assertNotIn("Need 5+ trades", build_site.page_results())
        self.with_data(CLOSED=[sample_data.CLOSED[0]] * 4)
        self.assertIn("Need 5+ trades", build_site.page_results())

    def test_a_losing_account_is_not_shown_in_green(self):
        self.with_data(ACCOUNT=dict(sample_data.ACCOUNT, equity=490.4, return_pct=-1.92))
        page = build_site.page_home()
        self.assertRegex(page, r'class="today"[^>]*#ef4444[^>]*>-1\.92%')

    def test_the_repository_is_not_called_private(self):
        self.assertNotIn("private GitHub", (ROOT / "build_site.py").read_text())


@unittest.skipIf(shutil.which("node") is None, "needs node")
class SlowChart(unittest.TestCase):
    """Click trade 1 (slow file), then trade 20 (fast file): trade 1's late answer must be ignored."""
    def test_a_late_answer_for_another_trade_is_ignored(self):
        script = r"""
const fs = require('fs'), waiting = {}, drawn = [];
function el() { return { classList: { add() {}, remove() {} }, attrs: {}, on: {}, style: {}, hidden: true, set textContent(v) { this.t = v; },
  get textContent() { return this.t; }, appendChild(c) { if (c.t && /^[A-Z]+$/.test(c.t)) drawn.push(c.t); }, scrollIntoView() {},
  getAttribute(k) { return this.attrs[k] || null; }, addEventListener(k, f) { this.on[k] = f; } }; }
const ids = {}, rows = ['1', '20'].map(function (i) { const r = el(); r.attrs['data-trade'] = i; return r; });
global.document = { getElementById(i) { return ids[i] = ids[i] || el(); }, createElement: el, addEventListener() {},
  querySelectorAll() { return rows; }, querySelector() { return null; } };
global.window = { LightweightCharts: { CrosshairMode: {}, LineStyle: {}, createChart() { throw new Error('stop here'); } } };
global.fetch = function (u) { return new Promise(function (ok) { waiting[u] = ok; }); };
eval(fs.readFileSync(process.argv[1], 'utf8'));
function answer(i, sym) { waiting['/data/trades/trade_' + i + '.json']({ ok: true, json() { return { symbol: sym, timeframe: '1m',
  status: 'open', candles: [{ t: 1, o: 1, h: 1, l: 1, c: 1 }], entry: { time: '2026-12-01 15:00:00', price: 1 }, signal: {},
  size: {}, pnl: {}, window: {} }; } }); }
rows[0].on.click(); rows[1].on.click(); answer(20, 'NVDA');
setTimeout(function () { answer(1, 'COST'); setTimeout(function () { console.log(drawn.join(',')); }, 20); }, 20);
"""
        out = subprocess.run(["node", "-e", script, str(ROOT / "site_kit/trades.js")], capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "NVDA", out.stderr)


class RegimeTags(unittest.TestCase):
    """Real saved checks carry fractions of a second (16:35:00.000284); trades store whole seconds (16:35:00)."""
    D = "2026-12-21"

    def sheets(self, spy=(600.0, 610.0, 590.0)):
        t0 = datetime(2026, 12, 21, 16, 35, 0, 284, tzinfo=timezone.utc)
        return {self.D: [(t0 + timedelta(minutes=3 * i), {"AAA": test_research.sheet("AAA", 100.0, spy=p, spy_up=(p or 0) >= 600)})
                         for i, p in enumerate(spy)]}

    def at(self, minute):
        return datetime(2026, 12, 21, 16, minute, tzinfo=timezone.utc)

    def test_a_trade_is_tagged_with_the_check_it_was_made_on(self):
        self.assertEqual(rr.regime_at(self.sheets(), self.D, self.at(35))["spy_day"], "up")          # was "no record"
        self.assertEqual(rr.regime_at(self.sheets(), self.D, self.at(41))["spy_day"], "down")        # was the 16:38 check
        self.assertEqual(rr.regime_at(self.sheets(), self.D, self.at(41))["spy_vwap"], "below")

    def test_one_price_is_not_an_average(self):
        self.assertEqual(rr.regime_at(self.sheets(), self.D, self.at(35))["spy_vwap"], "unknown")

    def test_missing_spy_is_unknown_not_down(self):
        self.assertEqual(rr.regime_at(self.sheets(spy=(None,)), self.D, self.at(35))["spy_day"], "unknown")

    def test_a_cut_off_last_line_keeps_the_good_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = test_research.write_data(tmp, days=[self.D])
            path = root / "sprints" / "sheets" / f"{self.D}.jsonl.gz"
            with gzip.open(path, "at", encoding="utf-8") as fh:
                fh.write('{"t": "2026-12-21T16:50')
            self.assertEqual(len(rr.load_sheets(root)[self.D]), 5)


if __name__ == "__main__":
    unittest.main()
