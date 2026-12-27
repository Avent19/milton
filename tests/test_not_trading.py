"""Honesty tests: while Milton is not trading, no page may say he is, and made-up numbers stay labelled as sample data.
Pages are built straight from the sample data module; a flag in that module (IS_TRADING / IS_SAMPLE) flips the wording."""
import re
import unittest
from unittest import mock

import build_site
import sample_data as d
from tests.test_theme import Short


def settings_defaults():
    return dict(build_site.settings.DEFAULTS)


def chip(html):
    return re.search(r'<span class="chip[^"]*"[^>]*>(.*?)</span>', html).group(0)


class NotTradingYet(Short):
    def test_the_sample_data_says_milton_is_not_trading(self):
        self.assertIs(d.IS_TRADING, False)

    def test_sidebar_badge_says_not_trading_yet_and_is_not_green(self):
        c = chip(build_site.page_home())
        self.has("Not trading yet", c)
        self.lacks("Active", c)
        self.lacks("ACTIVE", c)
        self.has('class="chip off"', c)
        self.lacks("#4FA83B", c)                      # no green outline: green means "running"

    def test_no_page_calls_milton_active_while_he_is_not_trading(self):
        for name, html in (("home", build_site.page_home()), ("brain", build_site.page_brain(settings_defaults()))):
            self.lacks("ACTIVE", html, name)
            self.lacks("Active ·", html, name)

    def test_sidebar_tagline_does_not_claim_he_trades_on_his_own(self):
        home = build_site.page_home()
        self.has("[PAPER_SIM // $500_BASE // STANDBY]", home)

    def test_brain_intro_is_in_the_future_tense_until_he_trades(self):
        html = build_site.page_brain(settings_defaults())
        self.lacks("Milton decides what to buy", html)
        self.has("Once he is trading, Milton will decide", html)
        with mock.patch.object(d, "IS_TRADING", True):
            live = build_site.page_brain(settings_defaults())
        self.has("Milton decides what to buy", live)
        self.lacks("Once he is trading", live)

    def test_practice_card_status_says_not_trading_yet(self):
        html = build_site.page_brain(settings_defaults())
        self.has('<i class="dot2 off"></i>Not trading yet', html)
        self.lacks("Active · Small bets", html)

    def test_wording_flips_back_when_trading_is_real(self):
        with mock.patch.object(d, "IS_TRADING", True):
            home, brain = build_site.page_home(), build_site.page_brain(settings_defaults())
        self.has("Active", chip(home))
        self.lacks("Not trading yet", home)
        self.has("[PAPER_SIM // $500_BASE]", home)
        self.lacks("STANDBY", home)
        self.has("Active · Small bets", brain)
        self.lacks("Not trading yet", brain)


class SampleTagsStayVisible(Short):
    def test_brain_page_cards_keep_their_sample_tags(self):
        html = build_site.page_brain(settings_defaults())
        self.assertGreaterEqual(html.count('class="pl n smp">Sample data'), 5)      # practice card + the four data cards

    def test_watchlist_sidebar_and_results_page_are_tagged_too(self):
        self.has('class="pl n smp">Sample data', build_site.page_home())
        self.has('class="pl n smp">Sample data', build_site.page_results())

    def test_tags_go_away_only_when_the_data_is_real(self):
        with mock.patch.object(d, "IS_SAMPLE", False):
            for html in (build_site.page_home(), build_site.page_results(), build_site.page_brain(settings_defaults())):
                self.lacks("Sample data", html)


if __name__ == "__main__":
    unittest.main()
