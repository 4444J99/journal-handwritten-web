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
        self.assertIn("Review gate: satisfied — Claude review state on the current head is clear", report)
        self.assertIn("Review gate: blocked — no Codex review state for the current head", report)
        self.assertIn("CodeRabbit: satisfied — CodeRabbit approved the current head", report)
        self.assertIn("CodeRabbit: pending — CodeRabbit has not approved the current head", report)
        self.assertIn("CodeRabbit: missing — no CodeRabbit review for the current head", report)
        self.assertIn("Review gate: blocked — Codex review of the current head has unresolved findings", report)
        self.assertIn("Draft/WIP: draft, WIP", report)
        self.assertIn("Pending checks: `build`", report)
        self.assertIn("Head commit age: 5 day(s)", report)
        self.assertIn("Failing checks: `lint`, `local-ci`", report)  # commit status counted
        self.assertIn("Pending checks: `build`, `local-ci`", report)
        self.assertIn("### [#11 — Third](https://example.test/pull/11)\n- Draft/WIP: WIP", report)  # diagnostic label
        self.assertIn(
            "### [#12 — CodeRabbit approved](https://example.test/pull/12)\n"
            "- Draft/WIP: none\n"
            "- Merge state: `clean`\n"
            "- Failing checks: none\n"
            "- Pending checks: none\n"
            "- Review gate: satisfied — CodeRabbit approved the current head\n"
            "- CodeRabbit: satisfied — CodeRabbit approved the current head",
            report,
        )

    def test_fenced_state_marker_does_not_count(self):
        head = "a" * 40
        marker = "<!-- claude-review-state:v1 " + json.dumps({"commit_sha": head, "has_unresolved_findings": False}) + " -->"
        mk = lambda body: [{"user": {"login": "claude[bot]"}, "created_at": "2026-12-06T00:00:00Z", "id": 1, "body": body}]
        # A fenced marker is a code sample: it still counts as a state, but only as a malformed one that holds.
        fenced = pr_blockers.states(mk(f"```\n{marker}\n```"), "claude", {"claude[bot]"}, head)
        self.assertEqual([(s["malformed"], s["clear"]) for s in fenced], [(True, False)])
        plain = pr_blockers.states(mk(marker), "claude", {"claude[bot]"}, head)
        self.assertEqual([(s["malformed"], s["clear"]) for s in plain], [(False, True)])

    def test_collect_reads_threads_to_ignore_a_coderabbit_reply_wrapper(self):
        head = self.fixture["repos/acme/example/pulls/3"]["head"]["sha"]
        reviews = "repos/acme/example/pulls/3/reviews?per_page=100&page=1"
        before = pr_blockers.collect(pr_blockers.Client(self.fixture), "acme/example", self.now)[0]
        self.assertTrue(before["review_gate"])
        self.fixture[reviews] = self.fixture[reviews] + [{
            "id": 9001, "state": "COMMENTED", "body": "", "commit_id": head,
            "submitted_at": "2026-12-06T11:00:00Z", "user": {"login": "coderabbitai[bot]"}}]
        self.fixture["repos/acme/example/pulls/3/comments?per_page=100&page=1"] = [
            {"id": 2, "in_reply_to_id": 1, "pull_request_review_id": 9001, "user": {"login": "coderabbitai[bot]"}}]
        node = {"isResolved": True, "resolvedBy": {"login": "coderabbitai[bot]"}, "comments": {"totalCount": 2, "nodes": [
            {"databaseId": 1, "pullRequestReview": {"databaseId": 9000}, "author": {"login": "coderabbitai"}, "body": "finding"},
            {"databaseId": 2, "pullRequestReview": {"databaseId": 9001}, "author": {"login": "coderabbitai"}, "body": "Review thread resolved."}]}}
        self.fixture["graphql:acme/example/pulls/3"] = {"data": {"repository": {"pullRequest": {"reviewThreads": {
            "pageInfo": {"hasNextPage": False}, "nodes": [node]}}}}}
        row = pr_blockers.collect(pr_blockers.Client(self.fixture), "acme/example", self.now)[0]
        self.assertTrue(row["review_gate"], row["review_detail"])
        node["isResolved"] = False
        row = pr_blockers.collect(pr_blockers.Client(self.fixture), "acme/example", self.now)[0]
        self.assertFalse(row["review_gate"])

    def test_cli_reproduces_fixture(self):
        result = subprocess.run([sys.executable, "tools/pr_blockers.py", "--repo", "acme/example",
                                 "--fixture", str(self.fixture_path), "--now", "2026-12-06T12:00:00Z"],
                                cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, pr_blockers.render(
            pr_blockers.collect(pr_blockers.Client(self.fixture), "acme/example", self.now), self.now))

    def gate(self, number, comments=None, reviews=None, commits=None):
        pr = self.fixture[f"repos/acme/example/pulls/{number}"]
        key = f"repos/acme/example/issues/{number}/comments?per_page=100&page=1"
        if commits is None:
            commits = self.fixture[f"repos/acme/example/pulls/{number}/commits?per_page=100&page=1"]
        return pr_blockers.review_gate(
            pr,
            self.fixture[key] if comments is None else comments,
            "acme",
            reviews,
            commits,
        )

    @staticmethod
    def commit(sha, name, trailer=None):
        msg = "change" + (f"\n\nCo-authored-by: {trailer}" if trailer else "")
        return {"sha": sha, "commit": {"author": {"name": name, "email": name}, "message": msg},
                "author": {"login": name}}

    @staticmethod
    def vendor_state(vendor, sha, at="2026-12-06T00:00:00Z", cid=1):
        if vendor == "codex":
            payload = {"code_review": {"commit_sha": sha, "has_unresolved_findings": False, "status": "completed"}}
            user = pr_blockers.CODEX_BOT
        else:
            payload = {"commit_sha": sha, "has_unresolved_findings": False}
            user = "acme"
        return {"id": cid, "user": {"login": user}, "created_at": at,
                "body": f"<!-- {vendor}-review-state:v1 {json.dumps(payload)} -->"}

    def test_mixed_author_stack_needs_both_vendors_in_either_order(self):
        for order in (("claude-author", "codex-author"), ("codex-author", "claude-author")):
            for branch in ("claude/mixed", "codex/mixed"):
                pr = {"head": {"sha": "f" * 40, "ref": branch}, "commits": 2}
                commits = [self.commit("1" * 40, order[0]), self.commit("f" * 40, order[1])]
                one = [self.vendor_state("codex", "f" * 40)]
                other = [self.vendor_state("claude", "f" * 40)]
                both = one + [dict(other[0], id=2)]
                for comments in ([], one, other):
                    self.assertFalse(pr_blockers.review_gate(pr, comments, "acme", None, commits)[0], (order, branch))
                self.assertTrue(pr_blockers.review_gate(pr, both, "acme", None, commits)[0], (order, branch))

    def test_same_vendor_review_alone_does_not_clear(self):
        pr = {"head": {"sha": "f" * 40, "ref": "claude/x"}, "commits": 1}
        commits = [self.commit("f" * 40, "claude-author")]
        self.assertFalse(pr_blockers.review_gate(pr, [self.vendor_state("claude", "f" * 40)], "acme", None, commits)[0])
        self.assertTrue(pr_blockers.review_gate(pr, [self.vendor_state("codex", "f" * 40)], "acme", None, commits)[0])

    def test_trailer_marks_a_second_vendor(self):
        pr = {"head": {"sha": "f" * 40, "ref": "claude/x"}, "commits": 1}
        commits = [self.commit("f" * 40, "claude-author", trailer="Codex")]
        self.assertFalse(pr_blockers.review_gate(pr, [self.vendor_state("codex", "f" * 40)], "acme", None, commits)[0])

    def test_git_parsed_coauthor_blocks_same_vendor_review(self):
        """A Codex commit whose genuine Claude co-author only Git's parse finds: Claude review alone holds."""
        pr = {"head": {"sha": "f" * 40, "ref": "codex/x"}, "commits": 1}
        claude = [self.vendor_state("claude", "f" * 40)]
        for message in ("change\n\n    Example\nSigned-off-by: A <a@x>\nCo-authored-by: Claude <claude@anthropic>",
                        "change\n\nCo-authored-by:\n Claude <claude@anthropic>"):
            c = self.commit("f" * 40, "codex-author")
            self.assertTrue(pr_blockers.review_gate(pr, claude, "acme", None, [c])[0])  # control
            c["commit"]["message"] = message
            self.assertFalse(pr_blockers.review_gate(pr, claude, "acme", None, [c])[0], message)

    def test_numeric_zero_findings_state_is_not_clear(self):
        pr = {"head": {"sha": "f" * 40, "ref": "codex/x"}, "commits": 1}
        commits = [self.commit("f" * 40, "codex-author")]
        for value, clear in ((False, True), ("false", True), (0, False), (0.0, False)):
            s = self.vendor_state("claude", "f" * 40)
            payload = {"commit_sha": "f" * 40, "has_unresolved_findings": value}
            s["body"] = f"<!-- claude-review-state:v1 {json.dumps(payload)} -->"
            self.assertEqual(pr_blockers.review_gate(pr, [s], "acme", None, commits)[0], clear, value)

    def test_malformed_codex_code_review_holds_without_crashing(self):
        pr = {"head": {"sha": "f" * 40, "ref": "codex/x"}, "commits": 1}
        commits = [self.commit("f" * 40, "claude-author")]
        for review in ("pending", ["x"], 5, None):
            s = self.vendor_state("codex", "f" * 40)
            payload = {"commit_sha": "f" * 40, "code_review": review}
            s["body"] = f"<!-- codex-review-state:v1 {json.dumps(payload)} -->"
            self.assertFalse(pr_blockers.review_gate(pr, [s], "acme", None, commits)[0], review)
        s["body"] = '<!-- codex-review-state:v1 {"code_review": "pending"} -->'
        self.assertFalse(pr_blockers.review_gate(pr, [s], "acme", None, commits)[0])

    def test_incomplete_commit_metadata_blocks(self):
        pr = {"head": {"sha": "f" * 40, "ref": "claude/x"}, "commits": 2}
        comments = [self.vendor_state("codex", "f" * 40)]
        good = self.commit("f" * 40, "claude-author")
        for commits in (None, [], [good], [{"sha": "f" * 40}]):
            self.assertFalse(pr_blockers.review_gate(pr, comments, "acme", None, commits)[0], commits)

    def test_newest_owner_state_for_head_wins_and_other_accounts_and_quotes_are_ignored(self):
        # clear (owner), then later "unresolved" from a look-alike account and a quoted line: still clear
        # (a quote or marker from an allowed account would be a malformed state and hold; see StrictMarkerWitnesses)
        self.assertEqual(self.gate(3), (True, "Claude review state on the current head is clear"))

    def test_clear_completed_codex_state_is_satisfied(self):
        first = self.fixture["repos/acme/example/issues/11/comments?per_page=100&page=1"][:1]
        self.assertEqual(self.gate(11, first), (True, "Codex review state on the current head is clear"))
        bad = json.loads(json.dumps(first))
        bad[0]["body"] = bad[0]["body"].replace("false", '"false"')
        self.assertEqual(self.gate(11, bad), (True, "Codex review state on the current head is clear"))

    def test_missing_or_unknown_findings_state_does_not_clear_gate(self):
        first = self.fixture["repos/acme/example/issues/11/comments?per_page=100&page=1"][:1]
        for value in ("null", '"unknown"'):
            bad = json.loads(json.dumps(first))
            bad[0]["body"] = bad[0]["body"].replace("false", value)
            self.assertFalse(self.gate(11, bad)[0])

    def test_later_unresolved_state_from_codex_bot_overrides_clear(self):
        self.assertEqual(self.gate(11), (False, "Codex review of the current head has unresolved findings"))

    def test_state_from_wrong_account_or_stale_head_does_not_count(self):
        self.assertEqual(self.gate(9), (False, "no Codex review state for the current head"))

    def test_state_order_uses_creation_time_not_edit_time(self):
        body = '<!-- claude-review-state:v1 {"commit_sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","has_unresolved_findings":%s} -->'
        comments = [{"id": 1, "created_at": "2026-12-01T00:00:00Z", "updated_at": "2026-12-06T00:00:00Z",
                     "user": {"login": "acme"}, "body": body % "false"},
                    {"id": 2, "created_at": "2026-12-02T00:00:00Z", "updated_at": "2026-12-02T00:00:00Z",
                     "user": {"login": "acme"}, "body": body % "true"}]
        self.assertFalse(self.gate(3, comments)[0])

    def test_codex_branch_with_coderabbit_approved_and_no_claude_state_satisfies_gate(self):
        reviews = self.fixture["repos/acme/example/pulls/12/reviews?per_page=100&page=1"]
        self.assertEqual(self.gate(12, reviews=reviews), (True, "CodeRabbit approved the current head"))

    def test_codex_branch_without_claude_state_requires_latest_head_coderabbit_approval(self):
        self.assertEqual(
            self.gate(12, reviews=[]),
            (False, "no Claude review state or CodeRabbit approval for the current head"),
        )
        base = {"user": {"login": "coderabbitai[bot]"}, "commit_id": "dddddddddddddddddddddddddddddddddddddddd"}
        self.assertEqual(
            self.gate(12, reviews=[dict(base, id=1, state="COMMENTED", submitted_at="2026-12-06T10:00:00Z")]),
            (False, "no Claude review state or CodeRabbit approval for the current head"),
        )
        self.assertEqual(
            self.gate(12, reviews=[{"id": 2, "user": {"login": "coderabbitai[bot]"}, "commit_id": "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
                                    "state": "APPROVED", "submitted_at": "2026-12-06T10:00:00Z"}]),
            (False, "no Claude review state or CodeRabbit approval for the current head"),
        )
        self.assertEqual(
            self.gate(12, reviews=[
                dict(base, id=3, state="APPROVED", submitted_at="2026-12-06T10:00:00Z"),
                dict(base, id=4, state="CHANGES_REQUESTED", submitted_at="2026-12-06T11:00:00Z"),
            ]),
            (False, "no Claude review state or CodeRabbit approval for the current head"),
        )

    def test_non_codex_branch_does_not_accept_coderabbit_approval(self):
        reviews = [{"id": 80, "user": {"login": "coderabbitai[bot]"}, "commit_id": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
                    "state": "APPROVED", "submitted_at": "2026-12-06T10:00:00Z"}]
        self.assertEqual(self.gate(9, reviews=reviews), (False, "no Codex review state for the current head"))

    def test_codex_branch_coderabbit_approval_does_not_cover_unresolved_claude_findings(self):
        # #842 blocker 5: this used to expect (True, "CodeRabbit approved the current head").
        first_comment = self.fixture["repos/acme/example/issues/3/comments?per_page=100&page=1"][:1]
        reviews = self.fixture["repos/acme/example/pulls/3/reviews?per_page=100&page=1"]
        self.assertEqual(self.gate(3, comments=first_comment, reviews=reviews),
                         (False, "Claude review of the current head has unresolved findings"))

    def test_coderabbit_approval_covers_only_codex_only_commits(self):
        """Parity with review_gate: CodeRabbit covers Codex-only commits, never Claude-only or mixed ones."""
        pr = {"head": {"sha": "f" * 40, "ref": "codex/x"}, "commits": 1}
        reviews = [{"id": 1, "user": {"login": "coderabbitai[bot]"}, "commit_id": "f" * 40,
                    "state": "APPROVED", "submitted_at": "2026-12-06T10:00:00Z"}]
        cases = {"codex-only": (self.commit("f" * 40, "codex-author"), True),
                 "claude-only": (self.commit("f" * 40, "claude-author"), False),
                 "mixed": (self.commit("f" * 40, "codex-author", trailer="Claude <claude@anthropic>"), False)}
        for name, (c, ok) in cases.items():
            with self.subTest(commit=name):
                self.assertEqual(pr_blockers.review_gate(pr, [], "acme", reviews, [c])[0], ok)
        # A Codex-only commit plus a Claude-only commit: CodeRabbit covers the first, a Codex review the second.
        stack = [self.commit("1" * 40, "codex-author"), self.commit("f" * 40, "claude-author")]
        pr = dict(pr, commits=2)
        self.assertFalse(pr_blockers.review_gate(pr, [], "acme", reviews, stack)[0])
        self.assertTrue(pr_blockers.review_gate(pr, [self.vendor_state("codex", "f" * 40)], "acme",
                                                reviews, stack)[0])

    def test_comments_are_paged(self):
        calls = []

        class C(pr_blockers.Client):
            def get(self, path):
                calls.append(path)
                return [{}] * 100 if path.endswith("page=1") else []
        self.assertEqual(len(C().pages("repos/a/b/issues/1/comments")), 100)
        self.assertEqual(len(calls), 2)

    def test_list_pagination_preserves_existing_query(self):
        calls = []

        class C(pr_blockers.Client):
            def get(self, path):
                calls.append(path)
                return []
        C().pages("repos/a/b/pulls?state=open")
        self.assertEqual(calls, ["repos/a/b/pulls?state=open&per_page=100&page=1"])

    def test_nested_collections_are_paged(self):
        calls = []

        class C(pr_blockers.Client):
            def get(self, path):
                calls.append(path)
                items = [{}] * 100 if path.endswith("page=1") else [{}]
                return {"check_runs": items}
        self.assertEqual(len(C().object_pages("repos/a/b/commits/x/check-runs", "check_runs")), 101)
        self.assertEqual(len(calls), 2)

    def test_workflow_edits_one_marked_comment_and_never_creates_issue(self):
        text = (ROOT / ".github/workflows/pr-blockers.yml").read_text(encoding="utf-8")
        self.assertIn("issues.updateComment", text)
        self.assertIn("issues.createComment", text)
        self.assertIn("issues.deleteComment", text)
        self.assertNotIn("issues.create(", text)
        self.assertIn("refusing to create one", text)
        self.assertNotIn("throw new Error", text)
        self.assertIn("core.warning", text)
        self.assertIn("github.paginate(github.rest.issues.listForRepo", text)


if __name__ == "__main__":
    unittest.main()
