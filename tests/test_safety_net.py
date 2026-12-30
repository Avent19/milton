"""Safety nets added after the Dec 30 bug review. None of them changes which stocks Milton picks:
  - a crash between the ledger and the trade list can no longer sell twice or lose a position,
  - a failed final check is retried, and a leftover position is closed later the same day,
  - a save conflict never leaves conflict marks in a data file, and that run's data is kept on a rescue branch,
  - a missed or very short sprint is written in the journal."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

import pandas as pd

import main
from tests import test_main, test_sprint
from tests.fakes import FakeConfirm, FakeMarket
from tests.test_paper_trader import UNI, TraderTest, at, market, path_from
from tests.test_review_scout import DAY as RDAY, UNI as RUNI, at as rat, day_market
from trading import ledger, paper_trader, review, settings, sprint

ROOT = Path(__file__).resolve().parent.parent
WINDOW = (at(9, 35), at(11, 35))


def disk_full(*a, **k):
    raise OSError("No space left on device")


class CrashBetweenTheTwoFiles(TraderTest):
    def test_a_crash_right_after_a_sale_never_sells_twice(self):
        self.run_at(at(10, 30), market())
        with mock.patch.object(paper_trader.Run, "log_equity", disk_full), self.assertRaises(OSError):
            paper_trader.run(at(11, 35), fetch=market("11:35"), confirm=FakeConfirm(), universe=UNI, window=WINDOW,
                             flatten=True, observe=False)
        paper_trader.run(at(11, 36), fetch=market("11:36"), confirm=FakeConfirm(), universe=UNI, window=WINDOW,
                         flatten=True, observe=False)
        self.check_books()
        self.assertEqual(list(ledger.read()["kind"]).count("sell"), 1)
        self.assertEqual(list(self.trades()["status"]), ["closed"])
        self.assertEqual(list(self.journal()["kind"]).count("sell"), 1)          # the journal line survived too

    def test_a_crash_right_after_a_buy_keeps_the_position(self):
        with mock.patch.object(paper_trader.Run, "log_equity", disk_full), self.assertRaises(OSError):
            paper_trader.run(at(10, 30), fetch=market(), confirm=FakeConfirm(), universe=UNI)
        self.assertEqual(list(self.trades()["symbol"]), ["AAA"])
        self.run_at(at(10, 33), market("10:33"))
        self.assertFalse(Path("data/circuit_breaker.json").exists())

    def test_a_sale_only_the_ledger_knows_is_repaired_not_repeated(self):
        """The worst moment: the ledger was written and the job died before the trade list was."""
        self.run_at(at(10, 30), market())
        before = Path("data/milton_trades.csv").read_text()
        paper_trader.run(at(11, 35), fetch=market("11:35"), confirm=FakeConfirm(), universe=UNI, window=WINDOW,
                         flatten=True, observe=False)
        real = self.trades().iloc[0]
        Path("data/milton_trades.csv").write_text(before)
        self.run_at(at(11, 38), market("11:38"))
        t = self.trades().iloc[0]
        self.assertEqual(t["status"], "closed")
        self.assertEqual(t["closed_at"], ledger.read().iloc[-1]["ts"])         # the ledger knows the check, not the minute
        for c in ("proceeds", "exit_fill", "return_pct"):
            self.assertAlmostEqual(t[c], real[c], places=4)
        self.assertEqual(list(ledger.read()["trade_id"]).count("1"), 2)          # one buy, one sale
        self.assertFalse(Path("data/circuit_breaker.json").exists())
        self.assertIn("repaired", " ".join(self.journal()["text"].astype(str)))

    def test_a_buy_only_the_ledger_knows_is_put_back_and_managed(self):
        self.run_at(at(10, 30), market())
        real = self.trades().iloc[0]
        Path("data/milton_trades.csv").unlink()
        self.run_at(at(10, 33), market("10:33"))
        t = self.trades()
        self.assertEqual(len(t), 1)
        for c in ("id", "symbol", "sector", "status", "plan_key", "opened_at"):
            self.assertEqual(t.iloc[0][c], real[c], c)
        for c in ("tp", "sl", "entry_fill", "qty_open", "stake"):
            self.assertAlmostEqual(t.iloc[0][c], real[c], places=6)
        self.assertFalse(Path("data/circuit_breaker.json").exists())
        paper_trader.run(at(11, 35), fetch=market("11:35"), confirm=FakeConfirm(), universe=UNI, window=WINDOW,
                         flatten=True, observe=False)
        self.check_books()
        self.assertEqual(self.trades().iloc[0]["status"], "closed")

    def test_healthy_books_are_left_alone(self):
        self.run_at(at(10, 30), market())
        self.run_at(at(10, 33), market("10:33"))
        self.assertNotIn("repaired", " ".join(self.journal()["text"].astype(str)))


class FinalCheck(unittest.TestCase):
    S, E = test_sprint.et(2026, 12, 1, 9, 35), test_sprint.et(2026, 12, 1, 9, 41)

    def go(self, outcomes):
        """outcomes: what each FINAL check returns (an Exception is raised)."""
        now, sleep, _, save, _, _ = test_sprint.Loop.fake(self, self.S)
        finals, errors = [], []

        def run(at, flatten=False):
            if flatten:
                finals.append(at)
                r = outcomes[min(len(finals), len(outcomes)) - 1]
                if isinstance(r, Exception):
                    raise r
                return r
        sprint.run_sprint(self.S, self.E, now=now, sleep=sleep, run=run, save=save, on_error=errors.append)
        return finals, errors

    def test_a_crashed_final_check_is_tried_again(self):
        finals, errors = self.go([ConnectionError("yahoo down"), {"status": "ran", "unsold": 0}])
        self.assertEqual((len(finals), len(errors)), (2, 1))
        self.assertGreaterEqual(finals[1] - finals[0], timedelta(seconds=60))

    def test_a_position_that_could_not_be_sold_is_tried_again(self):
        self.assertEqual(len(self.go([{"status": "no_data", "unsold": 1}, {"status": "ran", "unsold": 0}])[0]), 2)

    def test_it_gives_up_after_a_few_tries(self):
        self.assertEqual(len(self.go([{"status": "no_data", "unsold": 1}])[0]), 1 + sprint.FINAL_RETRIES)

    def test_a_clean_finish_is_not_repeated(self):
        self.assertEqual(len(self.go([{"status": "ran", "unsold": 0}])[0]), 1)


class ExitsOnly(TraderTest):
    def test_the_trader_says_how_many_positions_are_left_unsold(self):
        self.run_at(at(10, 30), market())
        res = paper_trader.run(at(11, 35), fetch=FakeMarket(fail=True), universe=UNI, window=WINDOW, flatten=True, observe=False)
        self.assertEqual((res["status"], res["unsold"]), ("no_data", 1))
        res = paper_trader.run(at(11, 36), fetch=market("11:36"), universe=UNI, window=WINDOW, flatten=True, observe=False)
        self.assertEqual((res["status"], res["unsold"]), ("ran", 0))

    def test_after_the_bell_nothing_can_be_sold_so_nothing_is_retried(self):
        self.run_at(at(10, 30), market())
        up = path_from(100.0, "10:30")
        calm = market("16:00", aaa=up + [up[-1]] * 330)                      # never reaches the stop or the target
        res = paper_trader.run(at(16, 5), fetch=calm, universe=UNI, window=WINDOW, flatten=True, observe=False)
        self.assertEqual(res["unsold"], 0)
        self.assertEqual(self.trades().iloc[0]["status"], "open")

    def test_exits_only_sells_and_leaves_no_sprint_record(self):
        self.run_at(at(10, 30), market())
        n = at(12, 30)
        paper_trader.run(n, fetch=market("12:30"), confirm=FakeConfirm(), universe=UNI, window=(n, n), observe=False, exits_only=True)
        self.check_books()
        self.assertEqual(list(self.trades()["status"]), ["closed"])
        self.assertFalse(Path("data/sprints").exists())                    # the shadow tests replay these files


class LeftoverLater(test_main.Phases):
    """GitHub's later runs that day close what the sprint could not."""
    def leave(self, status):
        Path("data/day_plan.json").write_text(json.dumps({"date": "2026-12-01", "window": "open"}))
        pd.DataFrame([{"id": 1, "symbol": "AAA", "status": status}]).to_csv("data/milton_trades.csv", index=False)

    def test_a_leftover_position_is_closed_by_the_next_scheduled_run(self):
        self.leave("open")
        self.assertEqual(self.go(test_main.et(12, 30)), "cleanup")
        self.assertEqual(self.f.calls, ["once"])
        self.assertIn("phase=cleanup", self.out.read_text())

    def test_nothing_open_means_nothing_to_do(self):
        self.leave("closed")
        self.assertEqual(self.go(test_main.et(12, 30)), "idle")
        self.assertEqual(self.f.calls, [])

    def test_not_after_the_bell(self):
        self.leave("open")
        self.assertEqual(self.go(test_main.et(16, 5)), "idle")

    def test_the_workflow_saves_and_publishes_after_a_cleanup(self):
        yml = (ROOT / ".github/workflows/bot.yml").read_text()
        self.assertEqual(yml.count('"plan","sprint","review","crashed","cleanup"'), 2)


@unittest.skipIf(shutil.which("git") is None or shutil.which("bash") is None, "needs git and bash")
class Saving(unittest.TestCase):
    def git(self, where, *args):
        return subprocess.run(["git", *args], cwd=where, check=True, capture_output=True, text=True).stdout

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.t = Path(self._tmp.name)
        self.git(self.t, "init", "-q", "--bare", "-b", "main", "origin.git")
        self.a, self.b = self.t / "a", self.t / "b"
        self.git(self.t, "clone", "-q", "origin.git", "a")
        self.ident(self.a)
        self.git(self.a, "checkout", "-q", "-B", "main")
        (self.a / "data").mkdir()
        (self.a / "data/journal.csv").write_text("h\n")
        shutil.copy(ROOT / "cloud_save.sh", self.a)
        self.git(self.a, "add", ".")
        self.git(self.a, "commit", "-qm", "start")
        self.git(self.a, "push", "-q", "origin", "main")
        self.git(self.t, "clone", "-q", "origin.git", "b")
        self.ident(self.b)

    def tearDown(self):
        self._tmp.cleanup()

    def ident(self, where):
        self.git(where, "config", "user.email", "t@example.com")
        self.git(where, "config", "user.name", "t")

    def other_run_saves(self, name, text):
        p = self.a / "data" / name
        p.write_text((p.read_text() if p.exists() else "") + text)
        self.git(self.a, "add", ".")
        self.git(self.a, "commit", "-qm", "other")
        self.git(self.a, "push", "-q", "origin", "main")

    def save(self):
        return subprocess.run(["bash", "cloud_save.sh"], cwd=self.b, capture_output=True, text=True,
                              env={**os.environ, "SAVE_WAIT": "0", "GITHUB_RUN_ID": "77"})

    def add_line(self, text):
        with open(self.b / "data/journal.csv", "a") as f:
            f.write(text)

    def test_a_normal_save(self):
        self.add_line("B\n")
        self.assertEqual(self.save().returncode, 0)
        self.assertEqual(self.git(self.t / "origin.git", "show", "main:data/journal.csv"), "h\nB\n")

    def test_different_files_from_two_runs_are_both_kept(self):
        self.other_run_saves("news.csv", "N\n")
        self.add_line("B\n")
        self.assertEqual(self.save().returncode, 0)
        self.assertIn("news.csv", self.git(self.t / "origin.git", "ls-tree", "-r", "--name-only", "main"))
        self.assertEqual(self.git(self.t / "origin.git", "show", "main:data/journal.csv"), "h\nB\n")

    def test_a_conflict_leaves_no_marks_and_the_data_goes_to_a_rescue_branch(self):
        self.other_run_saves("journal.csv", "A\n")
        self.add_line("B\n")
        res = self.save()
        self.assertEqual(res.returncode, 1)                                 # still reported as a failed save
        self.assertEqual((self.b / "data/journal.csv").read_text(), "h\nB\n")            # no <<<<<<< marks
        self.assertFalse((self.b / ".git/rebase-merge").exists())
        origin = self.t / "origin.git"
        self.assertEqual(self.git(origin, "show", "main:data/journal.csv"), "h\nA\n")
        self.assertEqual(self.git(origin, "show", "rescue/bot-77:data/journal.csv"), "h\nB\n")

    def test_later_saves_after_a_conflict_still_reach_the_rescue_branch(self):
        self.other_run_saves("journal.csv", "A\n")
        self.add_line("B\n")
        self.save()
        self.add_line("C\n")
        self.save()
        self.assertEqual(self.git(self.t / "origin.git", "show", "rescue/bot-77:data/journal.csv"), "h\nB\nC\n")

    def test_an_unsent_save_is_not_called_nothing_new(self):
        self.git(self.b, "remote", "set-url", "origin", str(self.t / "gone.git"))          # GitHub unreachable
        self.add_line("B\n")
        self.assertEqual(self.save().returncode, 1)
        self.git(self.b, "remote", "set-url", "origin", str(self.t / "origin.git"))        # back again
        self.assertEqual(self.save().returncode, 0)
        self.assertEqual(self.git(self.t / "origin.git", "show", "main:data/journal.csv"), "h\nB\n")

    def test_a_queued_run_starts_from_the_newest_data(self):
        yml = (ROOT / ".github/workflows/bot.yml").read_text()
        self.assertRegex(yml, r"actions/checkout@v4\n\s+with:\n\s+ref: main\n")


class MissedSprint(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.getcwd()
        os.chdir(self._tmp.name)
        Path("data/plans").mkdir(parents=True)
        Path("data/sprints").mkdir()

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()

    def review(self, plan=True, checks=None):
        if plan:
            Path(f"data/plans/{RDAY}.json").write_text(json.dumps(
                {"date": str(RDAY), "window": "open", "label": "Open (8:35 CT)", "focus": [], "news": {}, "news_ok": False,
                 "start": "2026-12-01 14:35:00", "end": "2026-12-01 16:35:00"}))
        else:
            Path("data/plans/2026-11-30.json").write_text("{}")
        if checks is not None:
            Path(f"data/sprints/{RDAY}.json").write_text(json.dumps({"date": str(RDAY), "checks": checks, "stocks": {}}))
        with mock.patch("trading.shadow.run_day", return_value=False):
            review.run(rat(16, 30), fetch=day_market(), universe=RUNI, cfg=dict(settings.DEFAULTS))
        return " ".join(pd.read_csv("data/journal.csv")["text"])

    def test_a_sprint_that_never_ran_is_written_down(self):
        text = self.review()
        self.assertIn("Missed sprint on 2026-12-01", text)
        self.assertIn("Open (8:35 CT)", text)

    def test_a_very_short_sprint_is_written_down(self):
        self.assertIn("Short sprint on 2026-12-01: only 4 of about 41 checks", self.review(checks=4))

    def test_a_normal_sprint_says_nothing(self):
        text = self.review(checks=41)
        self.assertNotIn("Missed sprint", text)
        self.assertNotIn("Short sprint", text)

    def test_a_day_without_any_plan_is_written_down(self):
        self.assertIn("no plan was written", self.review(plan=False))

    def test_it_is_written_only_once(self):
        self.review()
        self.assertEqual(self.review().count("Missed sprint"), 1)


if __name__ == "__main__":
    unittest.main()
