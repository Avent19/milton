"""Smoke tests for the terminal restyle (presentation only): the Overview page renders its inline SVG charts, every
page has the telemetry bar and the left rail, and the charts handle empty data. Builds into a temp folder."""
import re
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import build_site
from ui import terminal

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 26, 22, 0, tzinfo=timezone.utc)


def svgs(html, kind):
    return re.findall(rf'<svg class="tsvg [^"]*" data-chart="{kind}".*?</svg>', html, re.S)


class Charts(unittest.TestCase):
    def test_gauge_has_discrete_ticks_with_the_done_share_lit(self):
        svg = terminal.seg_gauge(13, 30, "DAYS", "g1", ticks=56)
        lit = re.search(r'stroke="#f59e0b"[^>]*filter="url\(#g1\)">(.*?)</g>', svg, re.S).group(1)
        off = re.search(r'stroke="#2a1d0c"[^>]*>(.*?)</g>', svg, re.S).group(1)
        self.assertEqual(lit.count("<line"), round(13 / 30 * 56))
        self.assertEqual(lit.count("<line") + off.count("<line"), 56)
        self.assertIn("43.3%", svg)
        self.assertIn("13 / 30 DAYS", svg)

    def test_gauge_caps_at_full(self):
        svg = terminal.seg_gauge(40, 30, "DAYS", "g2")
        self.assertIn("100.0%", svg)

    def test_donut_shares_out_the_ticks_and_has_a_legend(self):
        svg = terminal.donut([("TAKE_PROFIT", 13, terminal.TAKE_PROFIT), ("STOP_LOSS", 9, terminal.STOP_LOSS),
                              ("TIME_LIMIT", 2, terminal.TIME_LIMIT)])
        n = [g.count("<line") for g in re.findall(r'<g data-slice="\w+"[^>]*>(.*?)</g>', svg)]
        self.assertEqual((sum(n), len(n)), (60, 3))                   # every tick belongs to one outcome
        for got, want in zip(n, (13, 9, 2)):
            self.assertAlmostEqual(got, want / 24 * 60, delta=1)
        for text in ("TAKE_PROFIT: ", "54.2%", "STOP_LOSS: ", "37.5%", "TIME_LIMIT: ", "8.3%"):
            self.assertIn(text, svg)
        self.assertEqual(svg.count("<polyline"), 3)                   # one leader line per slice
        self.assertEqual(terminal._share_ticks([1, 500], 60), [1, 59])  # a rare outcome still gets a tick

    def test_lit_parts_glow_like_lamps(self):
        svg = terminal.donut([("STOP_LOSS", 1, terminal.STOP_LOSS), ("TIME_LIMIT", 3, terminal.TIME_LIMIT)])
        self.assertIn("feGaussianBlur", svg)                          # the halo
        for _, color, hot in (terminal.STOP_LOSS, terminal.TIME_LIMIT):
            self.assertIn(f'stroke="{hot}"', svg)                     # near-white core
            self.assertIn(f'stroke="{color}"', svg)
        self.assertIn('class="lit"', terminal.block_meter(0.5, 20))

    def test_donut_labels_never_overlap(self):
        ys = terminal._spread([100, 101, 102, 103], 12, 200, 15)
        self.assertTrue(all(b - a >= 15 for a, b in zip(ys, ys[1:])), ys)
        low = terminal._spread([198, 199, 200], 12, 200, 15)
        self.assertTrue(max(low) <= 200 and all(b - a >= 15 for a, b in zip(low, low[1:])), low)

    def test_donut_empty_and_single_slice(self):
        empty = terminal.donut([])
        self.assertIn(">0%<", empty)
        self.assertEqual(empty.count("<line"), 60)                    # all ticks, unlit
        one = terminal.donut([("STOP_LOSS", 3, terminal.STOP_LOSS)])
        self.assertIn("100.0%", one)
        self.assertNotIn("nan", one.lower())

    def test_line_chart_axes_and_placeholder(self):
        svg = terminal.line_chart(["Dec 08", "Dec 09", "Dec 10"], [("A", [0.0, -0.2, -0.5], "#ef4444", False),
                                                                  ("SPY", [0.0, 0.1, 0.05], "#64748b", True)])
        self.assertEqual(svg.count("<polyline"), 3)                   # A: glowing line + hot core; SPY: one dashed line
        self.assertIn("Dec 08", svg)
        self.assertIn('stroke-dasharray="5 4"', svg)                  # SPY dashed
        self.assertIn("-$0.", svg)                                    # money axis labels
        self.assertIn("CHART STARTS", terminal.line_chart(["Dec 08"], [("A", [0.0], "#22c55e", False)]))

    def test_sparkline_and_meter(self):
        self.assertIn("<polyline", terminal.sparkline([0, 1, -1, 2]))
        self.assertIn("stroke-dasharray", terminal.sparkline([1]))     # too few points: a flat dashed line
        self.assertEqual(terminal.block_meter(0.5, 20).count('fill="#f59e0b"'), 10)


class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        data = root / "data"
        if (ROOT / "data" / "shadows").exists():                      # real shadow files when present
            shutil.copytree(ROOT / "data" / "shadows", data / "shadows")
        data.mkdir(exist_ok=True)
        build_site.build(out=root / "site", data_dir=data, now=NOW)
        cls.pages = {p.name: p.read_text(encoding="utf-8") for p in (root / "site").glob("*.html")}

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_overview_renders_the_charts(self):
        html = self.pages["overview.html"]
        self.assertEqual(len(svgs(html, "gauge")), 2)
        self.assertGreaterEqual(len(svgs(html, "donut")), 1)
        self.assertGreaterEqual(len(svgs(html, "spark")), 7)          # one trend line per shadow
        self.assertEqual(len(svgs(html, "line")), 1)                  # the big A vs SPY chart
        self.assertIn('class="ov ov-fit"', html)                      # the one-screen grid
        for kind in ("gauge", "donut", "spark", "line"):
            for svg in svgs(html, kind):
                self.assertRegex(svg, r"<(line|path|circle|polyline|rect)", kind)
        for pid in ("[01_FREEZE_GATE]", "[02_TRADE_MINIMUM]", "[03_NET_SHADOW_PNL]", "[04_EFFICIENCY_METRICS]",
                    "[05_SHADOW_GRADUATION_MATRIX]", "[06_OUTCOME_DISTRIBUTION]", "[07_LIVE_SHADOW_EVENT_LOG]",
                    "[PORTFOLIO_EXPOSURE_MIX]"):
            self.assertIn(pid, html)

    def test_every_tab_uses_a_one_screen_layout(self):
        for name in ("index", "shadows", "live", "results", "brain", "data"):
            self.assertIn('<div class="fit fit-', self.pages[name + ".html"], name)
            self.assertIn(".wrap:has(.fit){", self.pages[name + ".html"], name)

    def test_chart_legend_uses_the_color_of_the_line(self):
        html = self.pages["overview.html"]
        line = re.search(r'<g class="lit" style="color:(#\w+)"><polyline', svgs(html, "line")[0])
        if line:
            self.assertIn(f'style="background:{line.group(1)}"></i>SHADOW A', html)

    def test_every_page_has_the_telemetry_bar_and_rail(self):
        for name, html in self.pages.items():
            self.assertIn("SYSTEM_MODE: <b>FROZEN_SHADOW_REPLAY</b>", html, name)
            self.assertIn("QUANTITATIVE ENGINE", html, name)
            self.assertIn('<aside class="rail">', html, name)
            self.assertIn("[01]</span>OVERVIEW", html, name)
            self.assertIn('href="/overview.html"', html, name)
            self.assertRegex(html, r"DAY \d+ OF 30", name)          # Dec 31 - Feb 12 has 30 market days

    def test_owner_logo_in_header_and_tab_icon(self):
        for name, html in self.pages.items():
            head = html.split("</header>")[0]
            self.assertIn('aria-label="Milton logo"', head, name)
            self.assertIn('points="720,652 1095,321 1095,615 990,615 990,457"', head, name)   # amber slash and stem
            self.assertIn('stop-color="#9ca3af"', head, name)                                 # steel-gray M
            self.assertIn('rel="icon" type="image/svg+xml" href="data:image/svg+xml,', html, name)

    def test_monospace_tabular_and_no_external_fonts(self):
        html = self.pages["overview.html"]
        self.assertIn("JetBrains Mono", html)
        self.assertIn("font-variant-numeric:tabular-nums", html)
        for name, h in self.pages.items():
            self.assertNotIn("fonts.googleapis", h, name)
            self.assertNotIn("<script src=\"http", h, name)


class Freeze(unittest.TestCase):
    def test_freeze_day_counter(self):
        self.assertEqual(build_site.freeze_progress(datetime(2026, 12, 1, tzinfo=timezone.utc)), (0, 30))
        self.assertEqual(build_site.freeze_progress(datetime(2027, 1, 13, 18, tzinfo=timezone.utc)), (9, 30))
        self.assertEqual(build_site.freeze_progress(datetime(2027, 3, 1, tzinfo=timezone.utc)), (30, 30))


if __name__ == "__main__":
    unittest.main()
