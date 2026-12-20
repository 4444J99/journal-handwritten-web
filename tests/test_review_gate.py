import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import review_gate
import pr_blockers

HEAD = "a" * 40

# Commit messages whose Co-authored-by trailers Git and a hand parser can disagree on.
GIT_WITNESSES = {
    "folded": "change\n\nSigned-off-by: A <a@x>\nCo-authored-by: Review Partner\n <codex@openai>",
    "indented-pseudo-trailer": "change\n\n    Co-authored-by: Claude <c@x>",
    "digit-leading-key": "change\n\n1-review: ok\nCo-authored-by: Claude <c@x>",
    "indented-example-then-real": "change\n\n    Example\nSigned-off-by: A <a@x>\n"
                                  "Co-authored-by: Claude <claude@anthropic>",
    "folded-empty-initial": "change\n\nCo-authored-by:\n Claude <claude@anthropic>",
    "body-example": "change\n\nExample:\nCo-authored-by: Claude <c@x>\n\nmore text",
    "plain": "change\n\nbody\n\nCo-authored-by: Claude <c@x>",
    "subject-only": "Co-authored-by: Claude <c@x>",
    "divider-mid": "change\n\nCo-authored-by: Claude <c@x>\n---\nfoo",
    "lowercase-spaced-separator": "change\n\nco-authored-by : Codex <x@openai>",
    "unicode-line-separator": "change\n\nCo-authored-by: Partner\u2028<claude@anthropic>",
    "two-coauthors": "change\n\nCo-authored-by: Claude <c@x>\nCo-authored-by: Codex <x@openai>",
}


def commit(vendor="claude", sha=HEAD, trailer=None):
    """A pulls/N/commits item authored by a vendor's identity (and optionally a Co-authored-by trailer)."""
    names = {"claude": ("4444jPPP", "claude-author"), "codex": ("codex", "codex-author"),
             "human": ("Someone", "human-author")}
    name, email = names[vendor]
    msg = "change" + (f"\n\nCo-authored-by: {trailer}" if trailer else "")
    return {"sha": sha, "commit": {"author": {"name": name, "email": email}, "message": msg},
            "author": {"login": name}}


def fixture(*, branch="feature/review", comments=None, labels=None, title="Review gate", draft=False, reviews=None,
            commits=None):
    if commits is None:
        commits = [commit("codex" if branch.startswith("codex/") else "claude")]
    return {"commits": commits,
            
"pull_request": {"head": {"sha": HEAD, "ref": branch}, "draft": draft, "commits": len(commits),
                         "title": title, "labels": labels or []},
        "issue_comments": comments or [], "reviews": reviews or [],
    }


BOT = "chatgpt-codex-connector[bot]"
OWNER = "4444J99"


def state(vendor="codex", sha=HEAD, unresolved=False, user=None, at="2026-12-06T00:00:00Z", status="completed"):
    """A review-state comment in the format the reviewers really post."""
    if vendor == "codex":
        payload = {"code_review": {"commit_sha": sha, "has_any_findings": unresolved,
                                   "has_unresolved_findings": unresolved, "status": status}}
        body = f"<!-- codex-pull-request-review-summary -->\n<!-- codex-review-state:v1 {json.dumps(payload)} -->\n\n<details>x</details>"
    else:
        payload = {"commit_sha": sha, "has_unresolved_findings": unresolved}
        body = f"**Claude review**\n\nNo problems.\n\n<!-- claude-review-state:v1 {json.dumps(payload)} -->\n\n---"
    user = user or (BOT if vendor == "codex" else OWNER)
    return {"body": body, "user": {"login": user}, "created_at": at}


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

    def test_edited_older_state_does_not_outrank_newer_verdict(self):
        old = state(unresolved=False, at="2026-12-01T00:00:00Z")
        old["updated_at"] = "2026-12-06T00:00:00Z"
        new = state(unresolved=True, at="2026-12-02T00:00:00Z")
        new["updated_at"] = "2026-12-02T00:00:00Z"
        self.assertEqual(review_gate.decide(fixture(comments=[old, new]))[0], "HOLD")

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
        quoted = state()["body"].replace("\n", "\n> ")
        self.assertEqual(review_gate.decide(fixture(comments=[{"body": f"> {quoted}", "user": {"login": BOT}}]))[0], "HOLD")

    def test_real_format_claude_state_without_code_review_wrapper(self):
        self.assertIn("claude-review-state", state("claude")["body"])
        self.assertEqual(review_gate.decide(fixture(branch="codex/change", comments=[state("claude")]))[0], "MERGE")

    def test_later_unresolved_state_for_same_head_overrides_earlier_clear(self):
        comments = [state(at="2026-12-06T01:00:00Z"), state(unresolved=True, at="2026-12-06T02:00:00Z")]
        self.assertEqual(review_gate.decide(fixture(comments=comments))[0], "HOLD")
        comments = [state(unresolved=True, at="2026-12-06T01:00:00Z"), state(at="2026-12-06T02:00:00Z")]
        self.assertEqual(review_gate.decide(fixture(comments=comments))[0], "MERGE")

    def test_latest_coderabbit_review_of_head_decides(self):
        base = {"user": {"login": "coderabbitai[bot]"}, "commit_id": HEAD}
        reviews = [dict(base, state="APPROVED", submitted_at="2026-12-06T01:00:00Z"),
                   dict(base, state="CHANGES_REQUESTED", submitted_at="2026-12-06T02:00:00Z")]
        self.assertEqual(review_gate.decide(fixture(branch="codex/c", reviews=reviews))[0], "HOLD")

    def test_incomplete_codex_status_holds(self):
        self.assertEqual(review_gate.decide(fixture(comments=[state(status="running")]))[0], "HOLD")

    def test_state_from_the_wrong_author_does_not_count(self):
        self.assertEqual(review_gate.decide(fixture(comments=[state(user="someone")]))[0], "HOLD")
        self.assertEqual(review_gate.decide(fixture(branch="codex/c", comments=[state("claude", user=BOT)]))[0], "HOLD")
        self.assertEqual(review_gate.decide(fixture(comments=[state(user=OWNER)]))[0], "HOLD")

    def test_title_word_is_not_a_marker_but_prefix_is(self):
        ok = fixture(comments=[state()], title="Add diagnostic page")
        self.assertEqual(review_gate.decide(ok)[0], "MERGE")
        for title in ("WIP: review gate", "[diagnostic] probe", "Gate (do-not-merge)"):
            self.assertEqual(review_gate.decide(fixture(comments=[state()], title=title))[0], "HOLD", title)

    def test_bare_leading_word_is_not_a_marker(self):
        ok = fixture(comments=[state()], title="Diagnostic page for X")
        self.assertEqual(review_gate.decide(ok)[0], "MERGE")
        for title in ("WIP - review gate", "Diagnostic: probe"):
            self.assertEqual(review_gate.decide(fixture(comments=[state()], title=title))[0], "HOLD", title)

    def test_marker_inside_code_fence_does_not_count(self):
        for fence in ("```", "~~~", "````"):
            c = state()
            c["body"] = f"Earlier state:\n{fence}\n{c['body']}\n{fence}\n"
            self.assertEqual(review_gate.decide(fixture(comments=[c]))[0], "HOLD", fence)
        c = state()
        c["body"] = "```\ncode\n```\n" + c["body"]
        self.assertEqual(review_gate.decide(fixture(comments=[c]))[0], "MERGE")

    def test_string_false_findings_state_is_clear(self):
        c = state(vendor="claude")
        c["body"] = c["body"].replace('"has_unresolved_findings": false', '"has_unresolved_findings": "false"')
        self.assertIn('"false"', c["body"])
        self.assertEqual(review_gate.decide(fixture(comments=[c], branch="codex/x",
                                                    commits=[commit("codex")]))[0], "MERGE")

    def test_coauthor_example_in_body_is_not_a_trailer(self):
        c = commit("human")
        c["commit"]["message"] = "change\n\nExample:\nCo-authored-by: Claude <c@x>\n\nmore text"
        self.assertEqual(review_gate.commit_vendors(c, "codex"), {"codex"})
        c["commit"]["message"] = "change\n\nbody\n\nCo-authored-by: Claude <c@x>"
        self.assertEqual(review_gate.commit_vendors(c, "codex"), {"claude", "codex"})

    def test_indented_coauthor_line_is_not_a_trailer(self):
        c = commit("human")
        c["commit"]["message"] = "change\n\n    Co-authored-by: Claude <c@x>"
        self.assertEqual(review_gate.commit_vendors(c, "codex"), {"codex"})

    def test_folded_coauthor_trailer_is_unfolded(self):
        c = commit("human")
        c["commit"]["message"] = "change\n\nSigned-off-by: A <a@x>\nCo-authored-by: Review Partner\n <partner at openai>"
        self.assertEqual(review_gate.commit_vendors(c, "claude"), {"claude", "codex"})

    def test_digit_leading_trailer_key_does_not_void_the_block(self):
        c = commit("human")
        c["commit"]["message"] = "change\n\n1st-Key: v\nCo-authored-by: Claude <c@x>"
        self.assertEqual(review_gate.commit_vendors(c, "codex"), {"claude", "codex"})

    def test_numeric_zero_is_not_an_explicit_false(self):
        # A different-vendor (Claude) review of a Codex commit, so the findings value is the only blocker.
        clear = state(vendor="claude")
        self.assertEqual(review_gate.decide(fixture(comments=[clear], branch="codex/x",
                                                    commits=[commit("codex")]))[0], "MERGE")
        for zero in ("0", "0.0"):
            c = state(vendor="claude")
            c["body"] = c["body"].replace('"has_unresolved_findings": false', '"has_unresolved_findings": ' + zero)
            self.assertIn(zero, c["body"])
            self.assertEqual(review_gate.decide(fixture(comments=[c], branch="codex/x",
                                                        commits=[commit("codex")]))[0], "HOLD")
        # Reverse direction: a Codex review of a Claude commit, discriminated the same way.
        ok = state()
        self.assertIn('"has_unresolved_findings": false', ok["body"])
        self.assertEqual(review_gate.decide(fixture(comments=[ok], branch="codex/x",
                                                    commits=[commit("claude")]))[0], "MERGE")
        for zero in ("0", "0.0"):
            c = state()
            c["body"] = c["body"].replace('"has_unresolved_findings": false', '"has_unresolved_findings": ' + zero)
            self.assertEqual(review_gate.decide(fixture(comments=[c], branch="codex/x",
                                                        commits=[commit("claude")]))[0], "HOLD")

    def test_coderabbit_approval_does_not_cover_claude_commit_on_codex_branch(self):
        review = {"user": {"login": "coderabbitai[bot]"}, "commit_id": HEAD, "state": "APPROVED",
                  "submitted_at": "2026-12-06T00:00:00Z"}
        for who in ("claude", "both"):
            c = commit("codex", trailer="Claude <c@x>") if who == "both" else commit("claude")
            self.assertEqual(review_gate.decide(fixture(reviews=[review], branch="codex/x",
                                                        commits=[c]))[0], "HOLD", who)
        self.assertEqual(review_gate.decide(fixture(reviews=[review], branch="codex/x",
                                                    commits=[commit("codex")]))[0], "MERGE")

    def test_coderabbit_parity_and_reason_names_coderabbit(self):
        """Parity with pr_blockers: Codex-only MERGE, Claude-only and mixed HOLD; the reason names CodeRabbit."""
        review = {"user": {"login": "coderabbitai[bot]"}, "commit_id": HEAD, "state": "APPROVED",
                  "submitted_at": "2026-12-06T00:00:00Z"}
        cases = {"codex-only": (commit("codex"), "MERGE"), "claude-only": (commit("claude"), "HOLD"),
                 "mixed": (commit("codex", trailer="Claude <c@x>"), "HOLD")}
        for name, (c, want) in cases.items():
            with self.subTest(commit=name):
                self.assertEqual(review_gate.decide(fixture(reviews=[review], branch="codex/x", commits=[c]))[0], want)
        verdict, reason = review_gate.decide(fixture(reviews=[review], branch="codex/x", commits=[commit("codex")]))
        self.assertEqual((verdict, reason), ("MERGE", "CodeRabbit approved the head and every commit is codex-only"))
        # Review-based coverage keeps the different-vendor wording even when CodeRabbit also approved.
        verdict, reason = review_gate.decide(fixture(comments=[state(vendor="claude")], reviews=[review],
                                                     branch="codex/x", commits=[commit("codex")]))
        self.assertEqual(verdict, "MERGE")
        self.assertIn("different-vendor review", reason)
        self.assertNotIn("CodeRabbit", reason)
        # Mixed coverage: CodeRabbit for the Codex-only commit, a Codex review for the Claude-only tip.
        first = commit("codex")
        first["sha"] = "1" * 40
        data = fixture(comments=[state()], reviews=[review], branch="codex/x", commits=[first, commit("claude")])
        data["pull_request"]["commits"] = 2
        verdict, reason = review_gate.decide(data)
        self.assertEqual(verdict, "MERGE")
        self.assertIn("CodeRabbit approved the head for the codex-only commits", reason)
        self.assertLessEqual(len(f"{verdict}: {reason}"), 140)

    def test_coauthor_trailers_agree_with_git_log_on_stored_commits(self):
        """Git is the oracle: each witness becomes a real commit, read back with %(trailers)."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME="t",
                   GIT_AUTHOR_EMAIL="t@x", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@x")
        git = lambda d, *a, stdin="": subprocess.run(["git", "-C", d, *a], input=stdin, capture_output=True,
                                                     text=True, env=env, check=True).stdout
        with tempfile.TemporaryDirectory() as d:
            git(d, "init", "-q")
            tree = git(d, "mktree").strip()
            for name, message in GIT_WITNESSES.items():
                with self.subTest(witness=name):
                    sha = git(d, "commit-tree", tree, "-F", "-", stdin=message).strip()
                    stored = git(d, "cat-file", "commit", sha).split("\n\n", 1)[1]
                    expected = [v for v in git(d, "log", "-1", "--format=%(trailers:key=Co-authored-by,valueonly,"
                                                     "unfold,separator=%x00)", sha).strip("\n").split("\0") if v]
                    self.assertEqual(review_gate.coauthor_trailers(stored), expected)
                    c = commit("human")
                    c["commit"]["message"] = stored
                    want = {v for v, hints in review_gate.VENDOR_HINTS.items()
                            if any(h in " ".join(expected).lower() for h in hints)} | {"codex"}
                    self.assertEqual(review_gate.commit_vendors(c, "codex"), want)

    def test_real_coauthor_after_indented_example_or_folded_empty_value_blocks_both_gates(self):
        """Codex-authored commit with a genuine Claude co-author: a Claude-only review cannot clear it."""
        for name in ("indented-example-then-real", "folded-empty-initial"):
            with self.subTest(witness=name):
                c = commit("codex")
                c["commit"]["message"] = GIT_WITNESSES[name]
                self.assertEqual(review_gate.commit_vendors(c, "codex"), {"codex", "claude"})
                data = fixture(comments=[state(vendor="claude")], branch="codex/x", commits=[c])
                self.assertEqual(review_gate.decide(data)[0], "HOLD")
                data["commits"] = [commit("codex")]
                self.assertEqual(review_gate.decide(data)[0], "MERGE")  # control: same review, no co-author

    def assert_gate_parity(self, data, expected):
        self.assertEqual(review_gate.decide(data)[0], "MERGE" if expected else "HOLD")
        self.assertEqual(pr_blockers.review_gate(data["pull_request"], data["issue_comments"],
                                                 OWNER, data["reviews"], data["commits"])[0], expected)

    def test_malformed_newer_verdict_overrides_clear_in_both_gates(self):
        stale = "s" * 40
        clear = {"commit_sha": HEAD, "status": "completed", "has_unresolved_findings": False}
        for payload in ({"commit_sha": HEAD, "code_review": dict(clear, commit_sha=stale)},
                        {"commit_sha": stale, "code_review": clear},
                        {"commit_sha": HEAD, "code_review": {"status": "completed",
                                                           "has_unresolved_findings": False}},
                        {"commit_sha": HEAD, "code_review": None},
                        {"commit_sha": HEAD, "code_review": "pending"},
                        {"code_review": None}):
            with self.subTest(payload=payload):
                latest = state(at="2026-12-07T00:00:00Z")
                latest["body"] = f"<!-- codex-review-state:v1 {json.dumps(payload)} -->"
                self.assert_gate_parity(fixture(comments=[state()]), True)
                self.assert_gate_parity(fixture(comments=[state(), latest]), False)
                self.assert_gate_parity(fixture(comments=[latest, state(at="2026-12-08T00:00:00Z")]), True)

    def test_author_default_and_unicode_trailer_are_retained_in_both_gates(self):
        for branch, author, trailer in (("claude/x", "human", "Codex <x@openai>"),
                                        ("codex/x", "codex", "Partner\u2028<claude@anthropic>")):
            with self.subTest(branch=branch):
                c = commit(author, trailer=trailer)
                self.assert_gate_parity(fixture(branch=branch, commits=[c],
                                                comments=[state("claude"), state("codex")]), False)

    def test_git_failure_blocks_instead_of_dropping_coauthors(self):
        c = commit("codex", trailer="Claude <c@x>")
        with mock.patch.object(review_gate.subprocess, "run", side_effect=OSError("no git")):
            self.assertIsNone(review_gate.coauthor_trailers(c["commit"]["message"]))
            self.assertIsNone(review_gate.commit_vendors(c, "codex"))
            data = fixture(comments=[state(vendor="claude")], branch="codex/x", commits=[c])
            self.assertEqual(review_gate.decide(data), ("HOLD", "commit metadata is incomplete"))

    def test_inline_code_starting_a_line_is_not_a_fence(self):
        old = state(at="2026-12-01T00:00:00Z")
        new = state(unresolved=True, at="2026-12-02T00:00:00Z")
        new["body"] = "```has_unresolved_findings``` is true.\n" + new["body"]
        self.assertEqual(review_gate.decide(fixture(comments=[old, new]))[0], "HOLD")

    def test_tab_indented_fence_text_is_code_not_a_fence(self):
        old = state(at="2026-12-01T00:00:00Z")
        new = state(unresolved=True, at="2026-12-02T00:00:00Z")
        new["body"] = "\t```python\n\tprint(1)\n\n" + new["body"]
        self.assertEqual(review_gate.decide(fixture(comments=[old, new]))[0], "HOLD")

    def test_unclosed_fence_hides_nothing(self):
        old = state(at="2026-12-01T00:00:00Z")
        new = state(unresolved=True, at="2026-12-02T00:00:00Z")
        new["body"] = "- Example:\n\n  ```python\n  print(1)\n\n" + new["body"]
        self.assertEqual(review_gate.decide(fixture(comments=[old, new]))[0], "HOLD")

    def test_real_multiline_codex_summary_edited_in_place(self):
        body = (ROOT / "tests" / "fixtures" / "review_gate_codex_summary.md").read_text(encoding="utf-8")
        c = {"body": body.replace("HEADSHA", HEAD), "user": {"login": BOT},
             "created_at": "2026-12-03T19:48:06Z", "updated_at": "2026-12-06T08:20:00Z"}
        self.assertEqual(review_gate.decide(fixture(comments=[c]))[0], "MERGE")

    def test_fetch_reads_every_page(self):
        calls = []

        def fake(endpoint):
            calls.append(endpoint)
            if "/pulls/5" in endpoint and "page" not in endpoint:
                return {"head": {"sha": HEAD, "ref": "x"}}
            return [{}] * (100 if endpoint.endswith("page=1") else 3)
        original = review_gate._gh
        review_gate._gh = fake
        try:
            got = review_gate.fetch(5)
        finally:
            review_gate._gh = original
        self.assertEqual(len(got["issue_comments"]), 103)
        self.assertEqual(len(got["reviews"]), 103)
        self.assertEqual(len(got["commits"]), 103)
        self.assertTrue(any("/pulls/5/commits" in c for c in calls))

    def test_cli_prints_verdict_and_reason(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "pr.json"
            path.write_text(json.dumps(fixture(comments=[state()])), encoding="utf-8")
            got = subprocess.run([sys.executable, str(ROOT / "tools/review_gate.py"), str(path)],
                                 text=True, capture_output=True)
        self.assertEqual(got.returncode, 0)
        self.assertRegex(got.stdout, r"^MERGE: .+\n$")


class MixedStackTests(unittest.TestCase):
    def mixed(self, order):
        return [commit(v, sha=str(i) * 40 if i < len(order) - 1 else HEAD) for i, v in enumerate(order)]

    def test_mixed_stack_both_orders_need_both_vendors(self):
        for order in (("claude", "codex"), ("codex", "claude")):
            commits = self.mixed(order)
            for comments in ([], [state("codex")], [state("claude")]):
                with self.subTest(order=order, n=len(comments)):
                    self.assertEqual(review_gate.decide(fixture(commits=commits, comments=comments))[0], "HOLD")
                    self.assertEqual(review_gate.status(fixture(commits=commits, comments=comments))["state"], "pending")
            both = [state("codex"), state("claude")]
            self.assertEqual(review_gate.decide(fixture(commits=commits, comments=both))[0], "MERGE")
            self.assertEqual(review_gate.status(fixture(commits=commits, comments=both))["state"], "success")

    def test_same_vendor_only_review_holds(self):
        self.assertEqual(review_gate.decide(fixture(comments=[state("claude")]))[0], "HOLD")
        self.assertEqual(review_gate.decide(fixture(branch="codex/x", comments=[state("codex")]))[0], "HOLD")

    def test_valid_cross_vendor_coverage_merges(self):
        self.assertEqual(review_gate.decide(fixture(comments=[state("codex")]))[0], "MERGE")
        self.assertEqual(review_gate.decide(fixture(branch="codex/x", comments=[state("claude")]))[0], "MERGE")

    def test_co_authored_by_trailer_adds_a_vendor_to_the_default_author(self):
        commits = [commit("codex", sha="1" * 40), commit("human", trailer="Claude Sonnet")]
        commits[-1]["sha"] = HEAD
        self.assertEqual(review_gate.decide(fixture(branch="codex/x", commits=commits, comments=[state("claude")]))[0], "HOLD")
        both = [state("claude"), state("codex")]
        self.assertEqual(review_gate.decide(fixture(branch="codex/x", commits=commits, comments=both))[0], "HOLD")

    def test_commit_with_both_vendors_cannot_clear_by_vendor_review(self):
        both = commit("codex", trailer="Claude Sonnet")
        self.assertEqual(review_gate.decide(fixture(commits=[both], comments=[state("codex"), state("claude")]))[0], "HOLD")

    def test_incomplete_commit_metadata_holds(self):
        ok = [state("codex")]
        self.assertEqual(review_gate.decide(fixture(commits=[], comments=ok))[0], "HOLD")
        data = fixture(comments=ok)
        del data["commits"]
        self.assertEqual(review_gate.decide(data)[0], "HOLD")
        data = fixture(comments=ok)
        data["pull_request"]["commits"] = 2  # fetched one of two
        self.assertEqual(review_gate.decide(data)[0], "HOLD")
        for broken in ({"sha": HEAD}, {"sha": HEAD, "commit": {"message": "x"}},
                       {"sha": HEAD, "commit": {"author": {}, "message": "x"}}):
            self.assertEqual(review_gate.decide(fixture(commits=[broken], comments=ok))[0], "HOLD", broken)
        wrong_tip = fixture(commits=[commit("claude", sha="c" * 40)], comments=ok)
        self.assertEqual(review_gate.decide(wrong_tip)[0], "HOLD")

    def test_blocking_and_findings_still_hold_with_commits(self):
        self.assertEqual(review_gate.decide(fixture(draft=True, comments=[state("codex")]))[0], "HOLD")
        self.assertEqual(review_gate.decide(fixture(comments=[state("codex", unresolved=True)]))[0], "HOLD")
        self.assertEqual(review_gate.status(fixture(comments=[state("codex", unresolved=True)]))["state"], "failure")


class StatusTests(unittest.TestCase):
    def test_success_when_the_head_review_is_clear(self):
        got = review_gate.status(fixture(comments=[state()]))
        self.assertEqual((got["state"], got["context"], got["sha"]), ("success", "cross-vendor-review", HEAD))

    def test_pending_while_no_review_exists(self):
        self.assertEqual(review_gate.status(fixture())["state"], "pending")

    def test_pending_while_codex_is_still_reviewing(self):
        self.assertEqual(review_gate.status(fixture(comments=[state(status="in_progress")]))["state"], "pending")

    def test_failure_when_findings_are_unresolved(self):
        got = review_gate.status(fixture(comments=[state(unresolved=True)]))
        self.assertEqual(got["state"], "failure")
        self.assertIn("unresolved findings", got["description"])

    def test_stale_head_commit_is_pending_not_success(self):
        self.assertEqual(review_gate.status(fixture(comments=[state(sha="b" * 40)]))["state"], "pending")

    def test_a_stale_failed_review_does_not_fail_a_new_head(self):
        self.assertEqual(review_gate.status(fixture(comments=[state(sha="b" * 40, unresolved=True)]))["state"], "pending")

    def test_codex_branch_with_coderabbit_approval_is_success(self):
        review = {"user": {"login": "coderabbitai[bot]"}, "commit_id": HEAD, "state": "APPROVED", "submitted_at": "2026-12-06T00:00:00Z"}
        self.assertEqual(review_gate.status(fixture(branch="codex/x", reviews=[review]))["state"], "success")

    def test_codex_branch_ignores_a_codex_review(self):
        self.assertEqual(review_gate.status(fixture(branch="codex/x", comments=[state()]))["state"], "pending")

    def test_codex_branch_with_claude_findings_fails(self):
        self.assertEqual(review_gate.status(fixture(branch="codex/x", comments=[state("claude", unresolved=True)]))["state"], "failure")

    def test_codex_branch_with_coderabbit_changes_requested_fails(self):
        review = {"user": {"login": "coderabbitai[bot]"}, "commit_id": HEAD, "state": "CHANGES_REQUESTED", "submitted_at": "2026-12-06T00:00:00Z"}
        self.assertEqual(review_gate.status(fixture(branch="codex/x", reviews=[review]))["state"], "failure")

    def test_draft_is_pending_and_marked_is_failure(self):
        self.assertEqual(review_gate.status(fixture(draft=True, comments=[state()]))["state"], "pending")
        self.assertEqual(review_gate.status(fixture(labels=[{"name": "do-not-merge"}], comments=[state()]))["state"], "failure")

    def test_missing_head_is_failure(self):
        self.assertEqual(review_gate.status({"pull_request": {}})["state"], "failure")

    def test_description_fits_the_status_limit(self):
        self.assertLessEqual(len(review_gate.status(fixture())["description"]), 140)

    def test_cli_status_json(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "pr.json"
            path.write_text(json.dumps(fixture(comments=[state(unresolved=True)])), encoding="utf-8")
            got = subprocess.run([sys.executable, str(ROOT / "tools/review_gate.py"), str(path), "--status-json"],
                                 text=True, capture_output=True)
        self.assertEqual(got.returncode, 0)
        out = json.loads(got.stdout)
        self.assertEqual((out["state"], out["context"], out["sha"]), ("failure", "cross-vendor-review", HEAD))


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        import yaml
        self.wf = yaml.safe_load((ROOT / ".github" / "workflows" / "review-gate.yml").read_text(encoding="utf-8"))
        self.on = self.wf.get("on", self.wf.get(True))

    def test_triggers(self):
        self.assertEqual(set(self.on), {"pull_request_target", "issue_comment", "schedule", "workflow_dispatch"})
        self.assertTrue({"opened", "synchronize", "reopened", "ready_for_review", "labeled", "unlabeled", "edited"}
                        <= set(self.on["pull_request_target"]["types"]))
        self.assertNotIn("pull_request", self.on)
        self.assertNotIn("pull_request_review", self.on)

    def test_permissions_are_contents_and_pull_requests_read_statuses_write(self):
        self.assertEqual(self.wf["permissions"], {"contents": "read", "pull-requests": "read", "statuses": "write"})
        self.assertNotIn("permissions", self.wf["jobs"]["status"])

    def test_runs_the_default_branch_tool_and_names_the_context(self):
        text = (ROOT / ".github" / "workflows" / "review-gate.yml").read_text(encoding="utf-8")
        self.assertIn("ref: ${{ github.event.repository.default_branch }}", text)
        self.assertIn("--status-json", text)
        self.assertIn("context=cross-vendor-review", text)
        self.assertEqual(self.wf["concurrency"], {"group": "review-gate", "cancel-in-progress": False})
        self.assertIn("--paginate", text)
        self.assertIn('echo "unchanged for $sha"', text)
        self.assertNotRegex(text, r"(?i)merge_method|/merge|pulls/\S+/reviews\s+-X POST|event=APPROVE")
        for use in __import__("re").findall(r"(?m)^\s*-?\s*uses:\s*(\S+)", text):
            self.assertRegex(use, r"@(v\d+|[0-9a-f]{40})$")


if __name__ == "__main__":
    unittest.main()
