"""tools/changelog.py against a fixture git repository (issue #425)."""
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import changelog  # noqa: E402
import ci_local  # noqa: E402

HAND = ("## v2026.11.05 — merged piece v4\n\n- hand-written  line with two spaces\t and a tab.\n\n"
        "## v2026.10.27 — repository seeded\n\n- older line, no final newline")
TITLE = "# Changelog\n\n"


class FixtureRepo:
    def __init__(self, path):
        self.path = Path(path)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "fixture")
        self.git("config", "user.name", "Fixture")
        self.git("config", "commit.gpgsign", "false")
        (self.path / "CHANGELOG.md").write_text(TITLE + HAND)
        self.base = self.commit("site: hand-written base", "2026-11-05T11:00:00-05:00")

    def git(self, *args, env=None):
        e = dict(os.environ, **(env or {}))
        p = subprocess.run(["git", "-C", str(self.path), *args], capture_output=True, text=True, env=e)
        if p.returncode:
            raise RuntimeError(p.stderr)
        return p.stdout.strip()

    def commit(self, message, when):
        (self.path / "f.txt").write_text(message + when)
        self.git("add", "-A")
        env = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
        self.git("commit", "-q", "-m", message, env=env)
        return self.git("rev-parse", "HEAD")

    def merge_pr(self, number, branch, title, when):
        """A GitHub-style merge commit: branch work merged with --no-ff, title in the body."""
        env = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
        self.git("checkout", "-q", "-b", branch)
        self.commit("branch work that must not appear", when)
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", branch, "-m", f"Merge pull request #{number} from owner/{branch}",
                 "-m", title, env=env)

    def run(self, *args):
        sha = hashlib.sha256(HAND.encode()).hexdigest()
        return changelog.main(["--root", str(self.path), "--ref", "main", "--base", self.base,
                               "--hand-sha256", sha, *args])

    @property
    def text(self):
        return (self.path / "CHANGELOG.md").read_text()


class Quiet:
    def __enter__(self):
        self.out, sys.stdout = sys.stdout, open(os.devnull, "w")

    def __exit__(self, *exc):
        sys.stdout.close()
        sys.stdout = self.out


class ChangelogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = FixtureRepo(self.tmp.name)
        r = self.repo
        # Sunday 2026-11-29 22:30 New York is 03:30 UTC Monday: it belongs to the week of 2026-11-23.
        r.commit("Studio: the author's waiting list (#396) (#405)", "2026-11-30T03:30:00+00:00")
        r.commit("Reader: facsimile view with scan (#251) (#267)", "2026-11-30T05:30:00+00:00")
        r.commit("docs(chats): planner run filed #420-#427 (#419) (#428)", "2026-12-01T10:00:00-05:00")
        r.commit("Variorum publication test: a real JPEG (#378)", "2026-12-01T11:00:00-05:00")
        r.commit("Speed budget for the reader and the public site, in the gate (#391) (#406)", "2026-12-01T12:00:00-05:00")
        r.commit("Thesis committee: prompts filed, seats (#361)", "2026-12-01T13:00:00-05:00")
        r.merge_pr(215, "feature", "feat(audio): MIDI options from a page", "2026-12-01T14:00:00-05:00")

    def tearDown(self):
        self.tmp.cleanup()

    def test_areas_from_the_fixed_table(self):
        a = changelog.area_of
        self.assertEqual(a("Studio: the author's waiting list (#396) (#405)"), "Studio")
        self.assertEqual(a("feat(reader): search over verified readings (#258) (#260)"), "Reader")
        self.assertEqual(a("Facsimile post: grey single image (#253) (#403)"), "Facsimile")
        self.assertEqual(a("Variorum publication test: a real JPEG (#378)"), "Variorum")  # earliest keyword wins
        self.assertEqual(a("Voice engine: each diphone half (#24) (#388)"), "Audio")
        self.assertEqual(a("docs(chats): planner run (#419) (#428)"), "Docs")
        self.assertEqual(a("Ecosystem test: a poet's name is not a repository (#379)"), "Tests and gate")
        self.assertEqual(a("Speed budget for the reader and the public site, in the gate (#391) (#406)"), "Tests and gate")
        self.assertEqual(a("Thesis committee: prompts filed, seats (#361)"), "Other")

    def test_write_groups_by_new_york_week_and_area(self):
        with Quiet():
            self.assertEqual(self.repo.run("--write"), 0)
        text = self.repo.text
        new, old = text.index("## Week of 2026-11-30 to 2026-12-06"), text.index("## Week of 2026-11-23 to 2026-11-29")
        self.assertLess(new, old)  # newest week first
        older = text[old:text.index(changelog.END)]
        self.assertIn("### Studio\n\n- 2026-11-29 Studio: the author's waiting list (#396) (#405)\n", older)
        self.assertNotIn("Reader", older)
        week = text[new:old]
        order = [week.index(f"### {a}\n") for a in ("Reader", "Variorum", "Audio", "Docs", "Tests and gate", "Other")]
        self.assertEqual(order, sorted(order))
        self.assertIn("- 2026-11-30 Reader: facsimile view with scan (#251) (#267)", week)
        # A GitHub merge commit shows the pull request title from its body, with its number; branch work does not appear.
        self.assertIn("### Audio\n\n- 2026-12-01 feat(audio): MIDI options from a page (#215)\n", week)
        self.assertNotIn("Merge pull request", text)
        self.assertNotIn("branch work", text)
        self.assertNotIn("hand-written base", text)  # the base commit itself is the hand-written section

    def test_older_sections_kept_byte_for_byte_and_write_is_idempotent(self):
        with Quiet():
            self.repo.run("--write")
        first = self.repo.text
        self.assertTrue(first.startswith(TITLE + changelog.BEGIN))
        self.assertTrue(first.endswith(changelog.END + "\n\n" + HAND))
        with Quiet():
            self.repo.run("--write")
        self.assertEqual(self.repo.text, first)

    def test_check_fails_on_a_missing_subject_and_passes_after_write(self):
        with Quiet():
            self.assertEqual(self.repo.run("--check"), 1)
            self.repo.run("--write")
            self.assertEqual(self.repo.run("--check"), 0)
            self.repo.commit("Broadside: printable sheet (#343) (#383)", "2026-12-02T09:00:00-05:00")
            self.assertEqual(self.repo.run("--check"), 1)
            self.repo.run("--write")
            self.assertEqual(self.repo.run("--check"), 0)

    def test_check_fails_when_an_older_section_is_edited(self):
        with Quiet():
            self.repo.run("--write")
        path = self.repo.path / "CHANGELOG.md"
        path.write_text(self.repo.text.replace("older line", "older line edited"))
        with Quiet():
            self.assertEqual(self.repo.run("--check"), 1)

    def test_refuses_without_the_hand_written_section_or_the_base(self):
        (self.repo.path / "CHANGELOG.md").write_text("# Changelog\n")
        with Quiet():
            self.assertEqual(self.repo.run("--write"), 2)
        (self.repo.path / "CHANGELOG.md").write_text(TITLE + HAND)
        with Quiet():
            self.assertEqual(changelog.main(["--root", str(self.repo.path), "--ref", "main", "--base", "0" * 40]), 2)

    def test_lag_tolerates_only_the_newest_missing_subjects(self):
        rows = [(None, "newest (#3)"), (None, "middle (#2)"), (None, "oldest (#1)")]
        sha = changelog.hashlib.sha256(changelog.split(TITLE + HAND)[1].encode()).hexdigest()
        text = TITLE + HAND
        self.assertEqual(len(changelog.check(text, rows, sha)), 3)
        self.assertEqual(changelog.check(text, rows, sha, lag=2), ["missing: oldest (#1)"])

    def _branch_after_main_moves(self):
        """main with one merged subject and a current changelog; a branch is cut; main then moves on."""
        self.repo.merge_pr(1, "feat-one", "First piece (#1)", "2026-12-01T10:00:00-05:00")
        with Quiet():
            self.repo.run("--write")
        self.repo.git("add", "-A")
        self.repo.git("commit", "-q", "-m", "Regenerate CHANGELOG.md")
        self.repo.git("checkout", "-q", "-b", "work")
        (self.repo.path / "g.txt").write_text("branch change that adds no changelog line")
        self.repo.git("add", "-A")
        self.repo.git("commit", "-q", "-m", "branch work")
        self.repo.git("checkout", "-q", "main")
        for n in range(2, 5):
            self.repo.merge_pr(n, f"feat-{n}", f"Later piece {n} (#{n})", f"2026-12-0{n}T10:00:00-05:00")

    def test_a_branch_cut_from_main_passes_after_main_moves_on(self):
        self._branch_after_main_moves()
        self.repo.git("checkout", "-q", "work")
        with Quiet():
            self.assertEqual(self.repo.run("--check", "--lag", "1"), 1)  # main's moving tip: red (old behaviour)
            self.assertEqual(self.repo.run("--check", "--lag", "1", "--merge-base"), 0)

    def test_a_pull_request_merge_checkout_is_judged_at_the_branch_point(self):
        self._branch_after_main_moves()
        self.repo.git("checkout", "-q", "work")
        self.repo.git("checkout", "-q", "-b", "pr-merge-ref", "main")
        self.repo.git("merge", "-q", "--no-ff", "work", "-m", "Merge work into main (the pull request ref)")
        with Quiet():
            self.assertEqual(self.repo.run("--check", "--lag", "1", "--merge-base"), 0)

    def test_an_ordinary_merge_on_a_branch_is_judged_from_head_not_the_merged_branch(self):
        self.repo.git("checkout", "-q", "-b", "helper")
        (self.repo.path / "h.txt").write_text("helper")
        self.repo.git("add", "-A")
        self.repo.git("commit", "-q", "-m", "helper work")
        self.repo.git("checkout", "-q", "main")
        for n in range(1, 4):
            self.repo.merge_pr(n, f"feat-{n}", f"Piece {n} (#{n})", f"2026-12-0{n}T10:00:00-05:00")
        self.repo.git("checkout", "-q", "-b", "work")
        (self.repo.path / "w.txt").write_text("work")
        self.repo.git("add", "-A")
        self.repo.git("commit", "-q", "-m", "branch work")
        self.repo.git("merge", "-q", "--no-ff", "helper", "-m", "Merge helper into work")
        with Quiet():
            self.assertEqual(self.repo.run("--check", "--lag", "1"), 1)
            self.assertEqual(self.repo.run("--check", "--lag", "1", "--merge-base"), 1)

    def test_merge_base_still_fails_a_branch_that_misses_a_subject_from_before_it_was_cut(self):
        self.repo.merge_pr(1, "feat-one", "First piece (#1)", "2026-12-01T10:00:00-05:00")
        self.repo.git("checkout", "-q", "-b", "work")
        self.repo.commit("branch work", "2026-12-02T10:00:00-05:00")
        with Quiet():
            self.assertEqual(self.repo.run("--check", "--merge-base"), 1)

    def test_on_main_itself_merge_base_is_the_tip(self):
        self.repo.merge_pr(1, "feat-one", "First piece (#1)", "2026-12-01T10:00:00-05:00")
        with Quiet():
            self.assertEqual(self.repo.run("--check", "--merge-base"), 1)
            self.repo.run("--write")
            self.assertEqual(self.repo.run("--check", "--merge-base"), 0)

    def test_ci_local_passes_merge_base_to_the_check(self):
        calls = []
        orig = ci_local.run
        ci_local.run = lambda cmd, *a, **k: (calls.append(cmd), (0, "", ""))[1]
        try:
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "tools").mkdir()
                (Path(d) / "tools" / "changelog.py").write_text("")
                ci_local.changelog_status(Path(d), sys.executable, {})
        finally:
            ci_local.run = orig
        self.assertIn("--merge-base", calls[0])

    def test_the_post_merge_workflow_regenerates_through_a_pull_request(self):
        wf = (ROOT / ".github" / "workflows" / "changelog.yml").read_text()
        for needle in ("push:", "branches: [main]", "workflow_dispatch:", "changelog.py --check",
                       "changelog.py --write", "pulls", "pull-requests: write"):
            self.assertIn(needle, wf)
        self.assertNotIn("git push origin main", wf)

    def test_a_refused_pull_request_leaves_the_branch_and_a_warning_not_a_red_run(self):
        wf = (ROOT / ".github" / "workflows" / "changelog.yml").read_text()
        self.assertIn("if ! out=$(gh api", wf)
        self.assertIn("::warning::Could not open the pull request", wf)
        self.assertIn("GITHUB_STEP_SUMMARY", wf)
        self.assertLess(wf.index("git push --force origin"), wf.index("::warning::"))

    def test_ci_local_fails_on_a_stale_changelog_and_only_notes_a_refusal(self):
        # A root without tools/changelog.py gives no note and no failure.
        self.assertEqual(ci_local.changelog_status(self.repo.path, sys.executable, dict(os.environ)), (False, None))
        (self.repo.path / "tools").mkdir()
        (self.repo.path / "tools" / "changelog.py").write_text((ROOT / "tools" / "changelog.py").read_text())
        # The default base is not in this temporary history: the tool refuses (exit 2): a note, not a failure.
        failed, note = ci_local.changelog_status(self.repo.path, sys.executable, dict(os.environ))
        self.assertFalse(failed)
        self.assertTrue(note.startswith("warning (not a failure): changelog --check exit 2"), note)
        self.assertNotIn("changelog", ci_local.SUITES)

    def _status_with(self, out):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "tools").mkdir()
            (Path(d) / "tools" / "changelog.py").write_text("")
            with mock.patch.object(ci_local, "run", return_value=(1, out, "")):
                return ci_local.changelog_status(Path(d), sys.executable, {})

    def test_ci_local_warns_when_the_generated_block_is_behind(self):
        # Six merges ahead of CHANGELOG.md (issue #784): a visible warning, not a failure.
        out = "\n".join(f"missing: subject {i}" for i in range(6)) + "\nchangelog: 11 merged subjects; 6 problem(s)"
        failed, note = self._status_with(out)
        self.assertFalse(failed)
        self.assertIn("warning (not a failure)", note)
        self.assertIn("6 subject(s)", note)

    def test_ci_local_still_fails_an_edited_hand_written_section(self):
        out = ("the hand-written sections from `## v2026.11.05` on have changed\n"
               "missing: subject\nchangelog: 11 merged subjects; 2 problem(s)")
        failed, note = self._status_with(out)
        self.assertTrue(failed)
        self.assertTrue(note.startswith("FAIL changelog --check exit 1"), note)


class RepositoryChangelogTest(unittest.TestCase):
    def test_the_hand_written_sections_are_unchanged(self):
        text = (ROOT / "CHANGELOG.md").read_text()
        _, tail = changelog.split(text)
        self.assertEqual(hashlib.sha256(tail.encode()).hexdigest(), changelog.HAND_SHA256)

    def test_the_base_commit_is_where_the_hand_written_section_was_added(self):
        rc, _, _ = changelog.git(ROOT, "cat-file", "-e", changelog.BASE_COMMIT + "^{commit}")
        if rc:
            self.skipTest("history does not reach the base commit (shallow clone)")
        rc, out, _ = changelog.git(ROOT, "show", f"{changelog.BASE_COMMIT}:CHANGELOG.md")
        self.assertEqual(rc, 0)
        self.assertIn(changelog.HAND_HEADING, out)


if __name__ == "__main__":
    unittest.main()
