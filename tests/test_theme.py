"""Tests for the site design (terminal theme since Dec 26; first written for the black-and-green redesign). They build the real site into an empty temp folder (no network, no keys)
and check the things the design brief asks for: Milton's name and logo, the green top bar, uniform cards, one green
accent, the grouped guardrails on Milton's Brain and the status dots on the Data sources page."""
import html as htmllib
import re
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import build_site
import sample_data
from tests.test_stats import SAMPLE, write_log
from trading import settings
from ui.charts import equity_line

NOW = datetime(2026, 11, 25, 15, 10, 10, tzinfo=timezone.utc)
OLD_COLORS = ("#4DC8F4", "#2DD4BF", "#3DDC97", "#FF5C6C", "#5AA9FF", "#F2B84B", "#161619",   # cyan / mint / blue theme
              "#4FA83B", "#2E6F20", "#0D0E0E", "#161717", "#E05252")                                # old green theme


class Short(unittest.TestCase):
    """assertIn-style checks whose failure messages stay short (a failing page would otherwise print 100 KB)."""
    def has(self, needle, hay, msg=""):
        if needle not in hay:
            self.fail(f"missing {needle[:90]!r} {msg}")

    def lacks(self, needle, hay, msg=""):
        if needle in hay:
            self.fail(f"should not contain {needle[:90]!r} {msg}")

    def matches(self, hay, pattern, msg=""):
        if not re.search(pattern, hay, re.S):
            self.fail(f"pattern not found {pattern[:90]!r} {msg}")


class SiteTests(Short):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        write_log(root / "data" / "quote_age_log.csv", SAMPLE)
        build_site.build(out=root / "site", data_dir=root / "data", now=NOW)
        cls.pages = {p.name: p.read_text(encoding="utf-8") for p in (root / "site").glob("*.html")}

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    # ---- name and logo ----
    def test_bot_panel_is_named_milton(self):
        home = self.pages["index.html"]
        self.matches(home, r'<div class="nm2">.*?MILTON</div>')
        self.lacks("YOUR BOT", home.upper())

    def test_no_page_still_says_trade_intelligence_or_your_bot(self):
        for name, html in self.pages.items():
            self.lacks("TRADE INTELLIGENCE", html.upper(), name)
            self.lacks("YOUR BOT", html.upper(), name)

    def test_header_has_the_milton_mark_and_wordmark(self):
        for name, html in self.pages.items():
            head = html.split("</header>")[0]
            self.has('class="brand-mark"', head, name)
            self.has('width="22" height="22"', head, name)
            self.has(">MILTON<", head, name)
            self.has(">QUANTITATIVE ENGINE<", head, name)

    def test_header_is_a_full_width_telemetry_bar_outside_the_page_wrapper(self):
        html = self.pages["index.html"]
        self.assertLess(html.index('<header class="hdr">'), html.index('<div class="wrap">'))
        self.matches(html, r"\.hdr\{[^}]*background:#0d1016")

    def test_only_the_new_palette_is_used(self):
        for name, html in self.pages.items():
            for old in OLD_COLORS:
                self.lacks(old.lower(), html.lower(), f"{old} still on {name}")
        self.has("#090b0f", self.pages["index.html"])

    # ---- watchlist ----
    def test_filter_pills_are_one_line_with_bracketed_counts(self):
        html = self.pages["index.html"]
        pills = re.findall(r'<button type="button" class="stat"[^>]*>(.*?)</button>', html, re.S)
        self.assertEqual([re.sub(r"\s*<b>.*", "", p) for p in pills], ["STRONG SETUP", "VOLATILE, WATCH", "LOW PRIORITY", "AVOID"])
        counts = [int(re.search(r"<b>\[(\d+)\]</b>$", p).group(1)) for p in pills]
        self.assertEqual(sum(counts), html.count('<tr class="tile"'))
        self.matches(html, r"button\.stat\.on\{border-color:#f59e0b")

    def test_watchlist_is_a_dense_table_without_avatars(self):
        html = self.pages["index.html"]
        self.lacks("hsl(", html)
        self.lacks('class="logo"', html)
        heads = re.findall(r'<th scope="col"[^>]*>([^<]+)</th>', html)
        self.assertEqual(heads, ["#", "TICKER", "NAME", "VERDICT", "SECTOR", "SCORE", "PRICE", "DAY %", "REL VOL"])
        rows = re.findall(r'<tr class="tile".*?</tr>', html, re.S)
        self.assertEqual(len(rows), len(sample_data.WATCHLIST))
        self.has(f"[05_WATCHLIST // {len(rows)}_SYMBOLS]", html)
        for r in rows:                                                # the sign decides the color, nothing else is green/red
            chg = float(re.search(r'data-change="([^"]+)"', r).group(1))
            self.has(f'class="num day {"pos" if chg > 0 else "neg" if chg < 0 else ""}"', r)

    def test_strong_and_held_tags(self):
        html = self.pages["index.html"]
        self.has('class="tg2 v-STRONGER" title="Strong setup">[STRONG]', html)
        self.has('>[HELD]</span>', html)
        self.matches(html, r"\.tg2\.v-STRONGER\{color:#f59e0b")          # green is kept for a rising day

    def test_sparkline_names_the_starting_amount(self):
        self.has(">$500.00</span>", equity_line([500, 502, 501], 500, base_label=True))
        self.lacks("<span", equity_line([500, 502, 501], 500))         # the Results chart is unchanged

    # ---- results ----
    def test_only_account_value_card_has_the_green_top_bar(self):
        html = self.pages["results.html"]
        kpis = re.findall(r'<div class="(kpi(?: main| prov)?)">', html)
        self.assertEqual(kpis[:4], ["kpi main", "kpi", "kpi", "kpi"])
        self.assertEqual(kpis.count("kpi main"), 1)                   # the SPY scoreboard cards stay plain
        for card in re.findall(r'<div class="kpi[ "].*?</div></div>', html, re.S):
            self.lacks("linear-gradient", card)
            self.lacks("style=", card)
        self.matches(re.search(r'<div class="kpi main">.*?</div></div>', html, re.S).group(0), "Account value")

    def test_results_page_names_milton(self):
        self.has("How is Milton doing?", self.pages["results.html"])

    def test_chart_is_two_pixel_green_with_a_soft_fill(self):
        svg = equity_line([500, 502, 501, 505], 500)
        self.has('stroke="#22c55e" stroke-width="2"', svg)
        self.has('stop-opacity=".18"', svg)
        self.has('vector-effect="non-scaling-stroke"', svg)
        self.has('stroke="#334155"', svg)

    def test_chart_turns_muted_red_below_the_start_line(self):
        self.has("#ef4444", equity_line([500, 497, 495], 500))

    def test_chart_empty_message_names_milton(self):
        msg = equity_line([500], 500)
        self.has("Milton", msg)
        self.lacks("Gerbert", msg)

    # ---- data sources ----
    def test_provider_cards_have_one_status_dot_each(self):
        html = self.pages["data.html"]
        cards = re.findall(r'<div class="kpi prov">.*?</div></div>', html, re.S)
        self.assertEqual(len(cards), 4)
        dots = [re.search(r'class="sdot" style="--d:(#[0-9A-Fa-f]{6})"', c).group(1) for c in cards]
        # yfinance unreliable (red), Finnhub not set up (grey), Twelve Data no data (grey), Stooq delayed (amber)
        self.assertEqual(dots, ["#ef4444", "#475569", "#475569", "#f59e0b"])

    def test_how_to_read_card_is_a_quiet_reference_panel(self):
        html = self.pages["data.html"]
        self.matches(html, r'<div class="card note-card"><h3>How to read this</h3>')
        self.matches(html, r"\.note-card\{[^}]*#0d1016[^}]*#1f2633")


class GuardrailsTests(Short):
    @classmethod
    def setUpClass(cls):
        cls.html = build_site.page_brain(dict(settings.DEFAULTS))

    def test_six_named_groups(self):
        heads = [htmllib.unescape(h) for h in re.findall(r'<h4 class="gh">(.*?)</h4>', self.html)]
        self.assertEqual(heads, ["Capital & Sizing", "Exposure & Risk Limits", "Execution & Exits",
                                 "Timing & Data Quality", "Learning", "Sprints"])

    def test_every_setting_appears_once_with_its_exact_key_underneath(self):
        for key in settings.DEFAULTS:
            self.assertEqual(self.html.count(f'<div class="ptk">{key}</div>'), 1, key)
        self.assertEqual(len(re.findall(r'class="ptk"', self.html)), len(settings.DEFAULTS))

    def test_groups_hold_the_right_settings(self):
        groups = re.split(r'<h4 class="gh">', self.html)[1:]
        keys = [re.findall(r'<div class="ptk">(.*?)</div>', g) for g in groups]
        self.assertEqual(keys[0], ["enabled", "start_cash", "sizing_capital", "compound_realized_pct", "max_trade_usd", "max_trade_pct"])
        self.assertEqual(keys[1], ["max_total_exposure_pct", "max_stock_exposure_usd", "max_group_exposure_pct",
                                   "daily_loss_limit_pct", "max_drawdown_pct", "abnormal_move_pct"])
        self.assertEqual(keys[2], ["half_spread_pct", "slippage_pct", "commission_usd", "stop_loss_pct", "take_profit_pct", "close_by"])

    def test_values_are_formatted_with_units(self):
        self.assertEqual(build_site.fmt_setting("start_cash", 500.0), "$500.00")
        self.assertEqual(build_site.fmt_setting("max_total_exposure_pct", 60.0), "60.0%")
        self.assertEqual(build_site.fmt_setting("half_spread_pct", 0.05), "0.05%")
        self.assertEqual(build_site.fmt_setting("commission_usd", 0.0), "$0.00")
        self.assertEqual(build_site.fmt_setting("close_by", "15:50"), "14:50 CT (15:50 ET)")

    def test_odd_values_never_crash_or_inject_html(self):
        self.assertEqual(build_site.fmt_setting("stop_loss_pct", "<b>x</b>"), "&lt;b&gt;x&lt;/b&gt;")
        self.assertEqual(build_site.fmt_setting("max_trade_usd", None), "None")

    def test_titles_are_plain_english(self):
        self.has(">Max Total Exposure<", self.html)
        self.has(">Daily Loss Limit<", self.html)
        self.lacks(">max_total_exposure_pct<", self.html.replace('<div class="ptk">max_total_exposure_pct</div>', ""))

    def test_enabled_is_a_status_pill_and_risk_values_are_colored(self):
        self.has('<span class="pl g">Enabled</span>', self.html)
        self.matches(self.html, r'class="ptv neg">3\.0%</div>')      # daily loss limit
        self.matches(self.html, r'class="ptv neg">1\.0%</div>')      # stop loss
        self.matches(self.html, r'class="ptv pos">2\.0%</div>')      # take profit
        self.matches(self.html, r'class="ptv">\$25\.00</div>')       # neutral sizing value

    def test_a_setting_nobody_planned_for_still_shows_up(self):
        cfg = dict(settings.DEFAULTS, new_experiment_flag=7)
        html = build_site.page_brain(cfg)
        self.has('<div class="ptk">new_experiment_flag</div>', html)
        self.has("New Experiment Flag", html)


if __name__ == "__main__":
    unittest.main()
