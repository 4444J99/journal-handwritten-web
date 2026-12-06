"""Fixture and workflow coverage for the scheduled PR blocker report (#591)."""
import datetime as dt
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import pr_blockers  # noqa: E402


class PullRequestBlockers(unittest.TestCase):
    def setUp(self):
        self.fixture_path = ROOT / "tests/fixtures/pr_blockers_api.json"
        self.fixture = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        self.now = dt.datetime(2026, 12, 6, 12, tzinfo=dt.timezone.utc)

    def test_saved_api_fixture_has_deterministic_complete_report(self):
        rows = pr_blockers.collect(pr_blockers.Client(self.fixture), "acme/example", self.now)
        report = pr_blockers.render(rows, self.now)
        self.assertLess(report.index("#3 — Feature"), report.index("#9 — WIP: Other"))
        self.assertIn("Failing checks: `lint`", report)
        self.assertIn("Merge state: `dirty`", report)
        self.assertIn("Review gate: satisfied — approved on current head by claude-reviewer", report)
        self.assertIn("Review gate: blocked — no opposite-vendor approval on current head", report)
        self.assertIn("Draft/WIP: draft, WIP", report)
        self.assertIn("Pending checks: `build`", report)
        self.assertIn("Head commit age: 5 day(s)", report)

    def test_cli_reproduces_fixture(self):
        result = subprocess.run([sys.executable, "tools/pr_blockers.py", "--repo", "acme/example",
                                 "--fixture", str(self.fixture_path), "--now", "2026-12-06T12:00:00Z"],
                                cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, pr_blockers.render(
            pr_blockers.collect(pr_blockers.Client(self.fixture), "acme/example", self.now), self.now))

    def test_current_head_change_request_blocks_approval(self):
        pr = self.fixture["repos/acme/example/pulls/3"]
        reviews = self.fixture["repos/acme/example/pulls/3/reviews?per_page=100"] + [
            {"id": 3, "state": "CHANGES_REQUESTED", "commit_id": "aaa",
             "submitted_at": "2026-12-03T00:00:00Z", "user": {"login": "other"}}]
        self.assertEqual(pr_blockers.review_gate(pr, reviews), (False, "changes requested by other"))

    def test_workflow_edits_one_marked_comment_and_never_creates_issue(self):
        text = (ROOT / ".github/workflows/pr-blockers.yml").read_text(encoding="utf-8")
        self.assertIn("issues.updateComment", text)
        self.assertIn("issues.createComment", text)
        self.assertIn("issues.deleteComment", text)
        self.assertNotIn("issues.create(", text)
        self.assertIn("refusing to create one", text)


if __name__ == "__main__":
    unittest.main()
