import datetime as dt
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("branches", ROOT / "tools" / "branches.py")
branches = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(branches)


class BranchReportTests(unittest.TestCase):
    def git(self, repo, *args):
        return subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True).stdout.strip()

    def test_local_fake_history_only_lists_ancestor_and_never_deletes(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            self.git(repo, "init", "-b", "main")
            self.git(repo, "config", "user.name", "Test")
            self.git(repo, "config", "user.email", "test@example.invalid")
            (repo / "base").write_text("base")
            self.git(repo, "add", ".")
            self.git(repo, "commit", "-m", "base")
            base = self.git(repo, "rev-parse", "HEAD")
            self.git(repo, "update-ref", "refs/remotes/origin/main", base)
            self.git(repo, "update-ref", "refs/remotes/origin/merged", base)
            self.git(repo, "switch", "-c", "open")
            (repo / "open").write_text("open")
            self.git(repo, "add", ".")
            self.git(repo, "commit", "-m", "open")
            self.git(repo, "update-ref", "refs/remotes/origin/open", "HEAD")
            real_run = branches.run
            def cwd_run(command, check=True):
                return subprocess.run(command, cwd=repo, text=True, capture_output=True, check=check)
            with mock.patch.object(branches, "run", side_effect=cwd_run):
                rows = branches.collect("origin", "main", True,
                    dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc))
            self.assertEqual(["merged"], [row["branch"] for row in rows])
            self.assertIsNone(rows[0]["pr"])
            self.assertEqual("tip_ancestor_of_main", rows[0]["reason"])
            self.assertEqual("git push origin --delete refs/heads/merged", rows[0]["delete_command"])

    def test_fake_api_reports_merged_pr_number_and_age(self):
        local = [{"name": "topic", "sha": "abc", "date": "2026-01-01T00:00:00+00:00"}]
        def fake_api(path):
            if path.endswith("branches?per_page=100"):
                return [{"name": "main", "commit": {"sha": "m"}},
                        {"name": "topic", "commit": {"sha": "abc"}}]
            if "/pulls?" in path:
                return [{"number": 558, "merged_at": "2026-12-01T00:00:00Z",
                         "head": {"ref": "topic", "repo": {"full_name": "owner/repo"}},
                         "base": {"ref": "main", "repo": {"full_name": "owner/repo"}}}]
            self.fail(path)
        with mock.patch.object(branches, "local_branches", return_value=local), \
             mock.patch.object(branches, "repository", return_value="owner/repo"), \
             mock.patch.object(branches, "api", side_effect=fake_api), \
             mock.patch.object(branches, "is_ancestor", return_value=False):
            rows = branches.collect("origin", "main", False,
                dt.datetime(2026, 12, 5, tzinfo=dt.timezone.utc))
        self.assertEqual(558, rows[0]["pr"])
        self.assertEqual(4, rows[0]["age_days"])
        self.assertEqual("merged_pull_request", rows[0]["reason"])

    def test_api_does_not_trust_ancestry_for_a_stale_local_tip(self):
        local = [{"name": "topic", "sha": "old", "date": "2026-01-01T00:00:00+00:00"}]
        def fake_api(path):
            if path.endswith("branches?per_page=100"):
                return [{"name": "main", "commit": {"sha": "m"}},
                        {"name": "topic", "commit": {"sha": "new"}}]
            if "/pulls?" in path:
                return []
            self.fail(path)
        with mock.patch.object(branches, "local_branches", return_value=local), \
             mock.patch.object(branches, "repository", return_value="owner/repo"), \
             mock.patch.object(branches, "api", side_effect=fake_api), \
             mock.patch.object(branches, "is_ancestor", return_value=True) as is_ancestor:
            rows = branches.collect("origin", "main", False)
        self.assertEqual([], rows)
        is_ancestor.assert_not_called()

    def test_api_ignores_prs_for_another_branch_repository_or_base(self):
        local = [{"name": "topic", "sha": "abc", "date": "2026-01-01T00:00:00+00:00"}]
        def pull(number, head, head_repo, base, base_repo):
            return {"number": number, "merged_at": "2026-12-01T00:00:00Z",
                    "head": {"ref": head, "repo": {"full_name": head_repo}},
                    "base": {"ref": base, "repo": {"full_name": base_repo}}}
        def fake_api(path):
            if path.endswith("branches?per_page=100"):
                return [{"name": "main", "commit": {"sha": "m"}},
                        {"name": "topic", "commit": {"sha": "abc"}}]
            if "/pulls?" in path:
                return [pull(1, "other", "owner/repo", "main", "owner/repo"),
                        pull(2, "topic", "fork/repo", "main", "owner/repo"),
                        pull(3, "topic", "owner/repo", "develop", "owner/repo"),
                        pull(4, "topic", "owner/repo", "main", "other/repo")]
            self.fail(path)
        with mock.patch.object(branches, "local_branches", return_value=local), \
             mock.patch.object(branches, "repository", return_value="owner/repo"), \
             mock.patch.object(branches, "api", side_effect=fake_api), \
             mock.patch.object(branches, "is_ancestor", return_value=False):
            rows = branches.collect("origin", "main", False)
        self.assertEqual([], rows)

    def test_delete_command_fully_qualifies_branch_ref(self):
        row = {"name": "release", "sha": "abc", "date": "2026-01-01T00:00:00+00:00"}
        with mock.patch.object(branches, "local_branches", return_value=[row]), \
             mock.patch.object(branches, "is_ancestor", return_value=True):
            rows = branches.collect("origin", "main", True)
        self.assertEqual("git push origin --delete refs/heads/release", rows[0]["delete_command"])

    def test_json_cli_is_machine_readable(self):
        row = {"branch": "done", "pr": 1, "age_days": 2, "reason": "merged_pull_request",
               "delete_command": "git push origin --delete refs/heads/done"}
        with mock.patch.object(branches, "collect", return_value=[row]), \
             mock.patch("builtins.print") as output:
            self.assertEqual(0, branches.main(["--json"]))
        self.assertIn('"branch": "done"', output.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
