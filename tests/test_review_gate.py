import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import review_gate

HEAD = "a" * 40


def fixture(*, branch="feature/review", comments=None, labels=None, title="Review gate", draft=False, reviews=None):
    return {
        "pull_request": {"head": {"sha": HEAD, "ref": branch}, "draft": draft,
                         "title": title, "labels": labels or []},
        "issue_comments": comments or [], "reviews": reviews or [],
    }


def state(vendor="codex", sha=HEAD, unresolved=False):
    body = {"code_review": {"status": "completed", "commit_sha": sha,
                            "has_unresolved_findings": unresolved}}
    return {"body": f"{vendor}-review-state:v1 {json.dumps(body)}"}


class ReviewGateTests(unittest.TestCase):
    def test_hold_fixtures(self):
        fixture_dir = ROOT / "tests" / "fixtures" / "review_gate"
        for path in sorted(fixture_dir.glob("*.json")):
            with self.subTest(path=path.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(review_gate.decide(data)[0], "HOLD")

    def test_current_clear_codex_state_merges(self):
        self.assertEqual(review_gate.decide(fixture(comments=[state()]))[0], "MERGE")

    def test_stale_sha_holds(self):
        self.assertEqual(review_gate.decide(fixture(comments=[state(sha="b" * 40)]))[0], "HOLD")

    def test_missing_state_holds(self):
        self.assertEqual(review_gate.decide(fixture())[0], "HOLD")

    def test_unresolved_findings_hold(self):
        self.assertEqual(review_gate.decide(fixture(comments=[state(unresolved=True)]))[0], "HOLD")

    def test_codex_branch_does_not_accept_codex_review(self):
        self.assertEqual(review_gate.decide(fixture(branch="codex/change", comments=[state()]))[0], "HOLD")

    def test_codex_branch_accepts_claude_state(self):
        self.assertEqual(review_gate.decide(fixture(branch="codex/change", comments=[state("claude")]))[0], "MERGE")

    def test_coderabbit_approval_must_be_for_head(self):
        review = {"user": {"login": "coderabbitai[bot]"}, "commit_id": HEAD, "state": "APPROVED"}
        self.assertEqual(review_gate.decide(fixture(branch="codex/change", reviews=[review]))[0], "MERGE")
        review["commit_id"] = "b" * 40
        self.assertEqual(review_gate.decide(fixture(branch="codex/change", reviews=[review]))[0], "HOLD")

    def test_wip_label_always_holds(self):
        self.assertEqual(review_gate.decide(fixture(comments=[state()], labels=[{"name": "WIP"}]))[0], "HOLD")

    def test_quoted_state_does_not_count(self):
        quoted = state()["body"]
        self.assertEqual(review_gate.decide(fixture(comments=[{"body": f"> {quoted}"}]))[0], "HOLD")

    def test_cli_prints_verdict_and_reason(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "pr.json"
            path.write_text(json.dumps(fixture(comments=[state()])), encoding="utf-8")
            got = subprocess.run([sys.executable, str(ROOT / "tools/review_gate.py"), str(path)],
                                 text=True, capture_output=True)
        self.assertEqual(got.returncode, 0)
        self.assertRegex(got.stdout, r"^MERGE: .+\n$")


if __name__ == "__main__":
    unittest.main()
