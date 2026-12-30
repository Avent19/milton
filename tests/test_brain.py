"""Tests for 'Milton's Brain' (the old Strategy page) and the practice tracker.
Everything builds into an empty temp folder from the fake sample data. There is no trading or learning logic yet,
so these tests check the page logic (progress, verdicts, bars, averages) and that the sample data agrees with itself."""
import html as htmllib
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import build_site
import sample_data as d
from tests.test_theme import Short


def build_all():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build_site.build(out=root / "site", data_dir=root / "data")
        return {p.name: p.read_text(encoding="utf-8") for p in (root / "site").iterdir() if p.suffix == ".html"}


def text(s):
    return htmllib.unescape(re.sub(r"<[^>]+>", " ", s))


class VerdictTests(unittest.TestCase):
    def test_effect_inside_the_noise_is_not_sure_yet(self):
        self.assertEqual(build_site.factor_verdict(0.0, 20.4), ("Not sure yet", "n"))
        self.assertEqual(build_site.factor_verdict(-10.6, 19.0), ("Not sure yet", "n"))
        self.assertEqual(build_site.factor_verdict(19.0, 19.0), ("Not sure yet", "n"))      # exactly on the edge: still unsure

    def test_clear_effects_are_helps_or_hurts(self):
        self.assertEqual(build_site.factor_verdict(25.0, 10.0), ("Helps", "g"))
        self.assertEqual(build_site.factor_verdict(-25.0, 10.0), ("Hurts", "r"))

    def test_missing_uncertainty_is_never_a_verdict(self):
        self.assertEqual(build_site.factor_verdict(5.0, None), ("Not sure yet", "n"))


class BarTests(unittest.TestCase):
    def test_positive_effect_grows_right_in_green(self):
        bar = build_site.factor_bar(12.5)
        self.assertIn("left:50.0%", bar)
        self.assertIn("width:25.0%", bar)
        self.assertIn("#22c55e", bar)

    def test_negative_effect_grows_left_in_red(self):
        bar = build_site.factor_bar(-12.5)
        self.assertIn("left:25.0%", bar)
        self.assertIn("width:25.0%", bar)
        self.assertIn("#ef4444", bar)

    def test_huge_effect_is_clipped_to_half_the_track(self):
        self.assertIn("width:50.0%", build_site.factor_bar(400.0))
        self.assertIn("width:50.0%", build_site.factor_bar(-400.0))

    def test_zero_effect_draws_no_bar(self):
        self.assertNotIn("<i", build_site.factor_bar(0.0))


class PlanStatsTests(unittest.TestCase):
    PLANS = [("A", 1.0, 0.5, "30 min"), ("B", 2.0, 1.0, "2 h")]

    def test_times_used_and_average_come_from_the_log(self):
        log = [("t1", "X", "B", 10, 11, 2.0, "take profit", "l"), ("t2", "Y", "B", 10, 9, -1.0, "stop loss", "l")]
        stats = {r[0]: r for r in build_site.plan_stats(log, self.PLANS)}
        self.assertEqual((stats["B"][4], stats["B"][5]), (2, 0.5))
        self.assertEqual((stats["A"][4], stats["A"][5]), (0, None))

    def test_empty_log_is_all_zero_and_never_divides_by_zero(self):
        for r in build_site.plan_stats([], self.PLANS):
            self.assertEqual((r[4], r[5]), (0, None))


class SampleDataAgreesWithItself(unittest.TestCase):
    def test_every_logged_trade_uses_a_known_exit_plan(self):
        names = {p[0] for p in d.EXIT_PLANS}
        for row in d.PRACTICE_LOG:
            self.assertIn(row[2], names)

    def test_every_sell_in_the_journal_matches_a_practice_log_row(self):
        log = {(r[0], r[1]): r for r in d.PRACTICE_LOG}
        sells = [j for j in d.JOURNAL if j[1] == "sell"]
        self.assertTrue(sells)
        for when, kind, sym, why, extra, sub in sells:
            self.assertIn((when, sym), log, f"{sym} sell at {when} not in the practice log")
            self.assertEqual(log[(when, sym)][5], extra)

    def test_practice_trades_in_the_log_match_the_results_page_closed_trades(self):
        self.assertEqual(sorted((r[1], r[5]) for r in d.PRACTICE_LOG), sorted((c[0], c[3]) for c in d.CLOSED))

    def test_sample_data_is_labelled_as_sample(self):
        self.assertIs(d.IS_SAMPLE, True)


class BrainPageTests(Short):
    @classmethod
    def setUpClass(cls):
        cls.pages = build_all()
        cls.brain = cls.pages["brain.html"]

    # ---- rename ----
    def test_the_page_is_brain_html_and_strategy_html_is_gone(self):
        self.assertIn("brain.html", self.pages)
        self.assertNotIn("strategy.html", self.pages)

    def test_every_nav_links_to_milton_s_brain_and_not_strategy(self):
        for name, html in self.pages.items():
            nav = re.search(r"<nav class=\"nav\"[^>]*>(.*?)</nav>", html, re.S).group(1)
            self.has('<a href="/brain.html"', nav, name)
            self.matches(nav, r'aria-label="Milton(\'|&#x27;|&#39;)s Brain"', name)
            self.lacks("Strategy", nav, name)
            self.lacks("/strategy.html", html, name)

    def test_brain_tab_is_the_active_one_on_its_own_page(self):
        self.matches(self.brain, r'<a href="/brain.html" aria-label="Milton(\'|&#x27;|&#39;)s Brain" class=on>')

    def test_page_title_names_the_page(self):
        title = htmllib.unescape(re.search(r"<title>(.*?)</title>", self.brain).group(1))
        self.assertEqual(title, "Milton's Brain · Milton")

    # ---- practice tracker ----
    def test_practice_card_shows_progress(self):
        t = text(self.brain)
        self.has("Practice phase", t)
        self.has("Practice mode", t)
        self.has("3 / 20 trades", t)
        self.has('<i style="width:15.0%"></i>', self.brain)

    def test_progress_is_derived_from_the_log_not_typed_in(self):
        log = d.PRACTICE_LOG + [("Nov 26, 15:00", "ZZZ", "Balanced", 10.0, 10.1, 1.0, "take profit", "l")] * 2
        with mock.patch.object(d, "PRACTICE_LOG", log):
            html = build_site.page_brain(dict(build_site.settings.DEFAULTS))
        self.has("5 / 20 trades", text(html))
        self.has('<i style="width:25.0%"></i>', html)

    def test_progress_bar_stops_at_100_percent(self):
        log = d.PRACTICE_LOG * 10
        with mock.patch.object(d, "PRACTICE_LOG", log):
            html = build_site.page_brain(dict(build_site.settings.DEFAULTS))
        self.has('<i style="width:100.0%"></i>', html)
        self.has("20 / 20 trades", text(html))

    def test_no_practice_trades_yet_says_so_and_does_not_crash(self):
        with mock.patch.object(d, "PRACTICE_LOG", []):
            html = build_site.page_brain(dict(build_site.settings.DEFAULTS))
        self.has("0 / 20 trades", text(html))
        self.has("No practice trades yet", text(html))

    def test_practice_log_lists_every_trade_with_its_lesson(self):
        card = re.search(r"<h3>Practice log.*?</table>", self.brain, re.S).group(0)
        rows = re.findall(r"<tr>(.*?)</tr>", card.split("</thead>")[1], re.S)
        self.assertEqual(len(rows), len(d.PRACTICE_LOG))
        for row, src in zip(rows, d.PRACTICE_LOG):
            self.has(src[1], row)
            self.has(htmllib.escape(src[7]), row)
        for head in ("When", "Stock", "Exit plan", "Entry", "Exit", "Return", "Why it closed", "Lesson"):
            self.has(f">{head}<", card)

    def test_milton_sidebar_on_the_watchlist_links_to_practice(self):
        home = self.pages["index.html"]
        self.matches(home, r'<a class="prac" href="/brain.html">.*?PRACTICE: <b>3 / 20</b>.*?data-chart="meter"')

    # ---- what he has learned ----
    def test_learned_table_has_groups_and_computed_verdicts(self):
        card = re.search(r"<h3>What Milton has learned.*?</table>", self.brain, re.S).group(0)
        for head in ("Factor", "Effect on a trade", "Uncertainty", "Verdict"):
            self.has(head, card)
        for group, rows in d.FACTORS:
            self.has(f">{group}<", card)
            for label, effect, unc in rows:
                self.has(htmllib.escape(label), card)
                self.has(build_site.factor_verdict(effect, unc)[0], card)
        self.has("Not sure yet", card)
        self.has("That is honest, not broken", self.brain)

    # ---- journal ----
    def test_journal_shows_every_kind_newest_first(self):
        card = re.search(r"<h3>Journal.*?</ul>", self.brain, re.S).group(0)
        for k in ("BUY", "SELL", "ALERT", "SYSTEM"):
            self.has(f">{k.title()}<", card)
        order = [htmllib.unescape(x) for x in re.findall(r'<div class="ft">(.*?)</div>', card)]
        self.assertEqual(order, [j[0] for j in d.JOURNAL])

    # ---- how he likes to sell ----
    def test_exit_plans_show_derived_counts_and_averages(self):
        card = re.search(r"<h3>How Milton likes to sell.*?</table>", self.brain, re.S).group(0)
        row = re.search(r"<tr><td[^>]*>Balanced</td>(.*?)</tr>", card, re.S).group(1)
        cells = [text(c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        self.assertEqual(cells[1:3], ["2", "+0.5%"])        # TSLA +2.0 and KO -1.0 in the sample log
        patient = re.search(r"<tr><td[^>]*>Patient</td>(.*?)</tr>", card, re.S).group(1)
        self.assertEqual([text(c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", patient, re.S)][1:3], ["1", "+0.4%"])

    def test_unused_exit_plan_shows_a_dash_not_a_zero_average(self):
        card = re.search(r"<h3>How Milton likes to sell.*?</table>", self.brain, re.S).group(0)
        row = re.search(r"<tr><td[^>]*>Tight and fast</td>(.*?)</tr>", card, re.S).group(1)
        cells = [text(c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        self.assertEqual(cells[1:3], ["0", "-"])

    # ---- layout guards (found by looking at real screenshots) ----
    def test_sidebar_progress_bar_is_a_block_so_it_has_a_height(self):
        self.matches(self.pages["index.html"], r"\.prac \.pb\{display:block;height:4px")

    def test_phone_layout_lets_wide_tables_scroll_instead_of_widening_the_page(self):
        css = self.brain
        self.matches(css, r"\.card\{min-width:0\}")
        self.matches(css, r"\.top2,\.bgrid,\.r2\{grid-template-columns:minmax\(0,1fr\)\}")

    # ---- honesty ----
    def test_sample_data_badge_is_on_every_data_card_while_it_is_sample(self):
        for title in ("What Milton has learned", "Journal", "Practice log", "How Milton likes to sell"):
            self.matches(self.brain, rf"<h3>{title}<span class=\"pl n smp\">Sample data</span></h3>")

    def test_no_badge_once_the_data_is_real(self):
        with mock.patch.object(d, "IS_SAMPLE", False):
            html = build_site.page_brain(dict(build_site.settings.DEFAULTS))
        self.lacks("Sample data", html)

    def test_text_from_the_log_is_escaped(self):
        evil = [("Nov 26, 10:00", "<b>X</b>", "Balanced", 1.0, 1.0, 0.0, "<script>1</script>", "<img src=x onerror=1>")]
        with mock.patch.object(d, "PRACTICE_LOG", evil):
            html = build_site.page_brain(dict(build_site.settings.DEFAULTS))
        self.lacks("<script>1</script>", html)
        self.lacks("<img src=x", html)
        self.lacks("<b>X</b>", html)


if __name__ == "__main__":
    unittest.main()
