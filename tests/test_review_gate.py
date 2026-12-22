import http.client
import itertools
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


_IDS = itertools.count(1000)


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
    return {"id": next(_IDS), "body": body, "user": {"login": user}, "created_at": at}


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
        review = {"id": 1, "user": {"login": "coderabbitai[bot]"}, "commit_id": HEAD, "state": "APPROVED",
                  "submitted_at": "2026-12-06T00:00:00Z"}
        self.assertEqual(review_gate.decide(fixture(branch="codex/change", reviews=[review]))[0], "MERGE")
        review["commit_id"] = "b" * 40
        self.assertEqual(review_gate.decide(fixture(branch="codex/change", reviews=[review]))[0], "HOLD")

    def test_wip_label_always_holds(self):
        self.assertEqual(review_gate.decide(fixture(comments=[state()], labels=[{"name": "WIP"}]))[0], "HOLD")

    def test_quoted_state_does_not_count(self):
        quoted = state()["body"].replace("\n", "\n> ")
        self.assertEqual(review_gate.decide(fixture(comments=[{"id": 1, "body": f"> {quoted}", "user": {"login": BOT},
                                                                            "created_at": "2026-12-06T00:00:00Z"}]))[0], "HOLD")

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
        reviews = [dict(base, id=1, state="APPROVED", submitted_at="2026-12-06T01:00:00Z"),
                   dict(base, id=2, state="CHANGES_REQUESTED", submitted_at="2026-12-06T02:00:00Z")]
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
        review = {"id": 1, "user": {"login": "coderabbitai[bot]"}, "commit_id": HEAD, "state": "APPROVED",
                  "submitted_at": "2026-12-06T00:00:00Z"}
        for who in ("claude", "both"):
            c = commit("codex", trailer="Claude <c@x>") if who == "both" else commit("claude")
            self.assertEqual(review_gate.decide(fixture(reviews=[review], branch="codex/x",
                                                        commits=[c]))[0], "HOLD", who)
        self.assertEqual(review_gate.decide(fixture(reviews=[review], branch="codex/x",
                                                    commits=[commit("codex")]))[0], "MERGE")

    def test_coderabbit_parity_and_reason_names_coderabbit(self):
        """Parity with pr_blockers: Codex-only MERGE, Claude-only and mixed HOLD; the reason names CodeRabbit."""
        review = {"id": 1, "user": {"login": "coderabbitai[bot]"}, "commit_id": HEAD, "state": "APPROVED",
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
        stale = "b" * 40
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
                # A's ruling on #842 (R1): a newer clear state never erases malformed evidence.
                self.assert_gate_parity(fixture(comments=[latest, state(at="2026-12-08T00:00:00Z")]), False)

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
        c = {"id": 1, "body": body.replace("HEADSHA", HEAD), "user": {"login": BOT},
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


def marker(vendor="codex", sha=HEAD, unresolved=False, status="completed"):
    """One marker line exactly as a reviewer posts it."""
    if vendor == "codex":
        payload = {"code_review": {"commit_sha": sha, "has_any_findings": unresolved,
                                   "has_unresolved_findings": unresolved, "status": status}}
    else:
        payload = {"commit_sha": sha, "has_unresolved_findings": unresolved}
    return f"<!-- {vendor}-review-state:v1 {json.dumps(payload)} -->"


def note(body, user=BOT, at="2026-12-06T00:00:00Z", cid=None, **extra):
    """A comment carrying ``body``; ``cid=None`` takes the next id, ``cid=False`` omits it."""
    item = {"body": body, "user": {"login": user}, "created_at": at}
    if cid is not False:
        item["id"] = next(_IDS) if cid is None else cid
    item.update(extra)
    return item


def rabbit_review(rid, review_state, at="2026-12-06T00:00:00Z", commit_id=HEAD):
    item = {"user": {"login": "coderabbitai[bot]"}, "commit_id": commit_id, "state": review_state}
    if rid is not None:
        item["id"] = rid
    if at is not None:
        item["submitted_at"] = at
    return item


class StrictMarkerWitnesses(unittest.TestCase):
    """One red witness per input in the OpenAI review of #842 at ab654065 (verdict.md, blockers 1-7).

    Every case is asserted in all three consumers: ``decide``, ``status`` (success) and
    ``pr_blockers.review_gate``.  A control with the same shape but a valid marker clears, so a
    failure is about the input and not the fixture."""

    ALL = ("decide", "status", "blockers")

    def outcomes(self, data):
        pr = data["pull_request"]
        return {"decide": review_gate.decide(data)[0] == "MERGE",
                "status": review_gate.status(data)["state"] == "success",
                "blockers": pr_blockers.review_gate(pr, data["issue_comments"], OWNER, data["reviews"],
                                                    data["commits"])[0]}

    def check(self, data, expected, label=""):
        self.assertEqual(self.outcomes(data), dict.fromkeys(self.ALL, expected), label)

    def holds(self, *comments, label="", **kwargs):
        self.check(fixture(comments=list(comments), **kwargs), False, label)

    # -- blocker 1: code samples can supply the only clear state, or hide a finding --------------
    def test_control_a_clear_marker_clears(self):
        self.check(fixture(comments=[note(marker())]), True)
        self.check(fixture(comments=[note("```\ncode\n```\n" + marker())]), True)

    def test_marker_shown_as_code_never_clears(self):
        c = marker()
        for body in ("~~~\n" + c, "- ~~~\n  " + c + "\n  ~~~", "\t" + c, "```\n" + c, "    " + c,
                     "> " + c, "~~~\n" + c + "\n~~~"):
            with self.subTest(body=body):
                self.holds(note(body))

    def test_finding_shown_as_code_still_counts(self):
        older = note(marker(), at="2026-12-06T00:00:00Z")
        f = marker(unresolved=True)
        for body in ("- Example\n\n  ~~~\n  sample\n\n" + f + "\n\n~~~\nsample\n~~~",
                     "~~~\n" + f + "\n~~~", "> " + f, "\t" + f, "- ~~~\n  " + f + "\n  ~~~"):
            with self.subTest(body=body):
                self.holds(older, note(body, at="2026-12-06T01:00:00Z"))

    def test_quote_from_an_allowed_account_is_a_state_not_noise(self):
        self.holds(note(marker("claude"), user=OWNER, at="2026-12-06T00:00:00Z"),
                   note("> " + marker("claude"), user=OWNER, at="2026-12-06T01:00:00Z"),
                   branch="codex/x", commits=[commit("codex")])

    # -- blocker 2: malformed marker lines can disappear or clear -----------------------------------
    def test_malformed_newer_marker_holds_over_older_clear(self):
        older = note(marker(), at="2026-12-06T00:00:00Z")
        f_lines = state(unresolved=True)["body"]
        bad = {"null": "<!-- codex-review-state:v1 null -->",
               "truncated": '<!-- codex-review-state:v1 {"code_review":',
               "cr-only": f_lines.replace("\n", "\r"),
               "unknown-sha": marker(sha="unknown"),
               "short-sha": marker(sha="abc123"),
               "uppercase-sha": marker(sha="A" * 40),
               "no-close": marker().removesuffix(" -->"),
               "no-open": marker().removeprefix("<!-- "),
               "leading-space": " " + marker(),
               "trailing-junk": marker() + " trailing",
               "upper-token": marker().replace("codex-review-state", "Codex-Review-State"),
               "unknown-vendor": marker().replace("codex-review-state", "other-review-state"),
               "wrong-version": marker().replace("state:v1", "state:v2"),
               "array": "<!-- codex-review-state:v1 [] -->"}
        for name, body in bad.items():
            with self.subTest(case=name):
                self.holds(older, note(body, at="2026-12-06T01:00:00Z"))

    def test_sole_marker_without_closing_delimiter_does_not_clear(self):
        self.holds(note(marker().removesuffix(" -->")))
        self.holds(note(marker().removeprefix("<!-- ")))
        self.holds(note(marker().removesuffix(" -->") + "\n"))

    def test_marker_shaped_text_from_other_accounts_is_ignored(self):
        self.check(fixture(comments=[note(marker()), note("<!-- codex-review-state:v1 null -->", user="someone",
                                                          at="2026-12-06T01:00:00Z")]), True)

    # -- blocker 3: contradictory verdicts ------------------------------------------------------------
    def test_two_states_in_one_comment_hold(self):
        f, c = marker(unresolved=True), marker()
        for body in (f + "\n" + c, c + "\n" + f, c + "\n" + c, f + "\r\n" + c):
            with self.subTest(body=body):
                self.holds(note(body))
                self.holds(note(marker(), at="2026-12-05T00:00:00Z"), note(body, at="2026-12-06T00:00:00Z"))

    def test_duplicate_json_keys_hold(self):
        inner = ('{"code_review":{"commit_sha":"%s","has_unresolved_findings":true,'
                 '"has_unresolved_findings":false,"status":"completed"}}' % HEAD)
        outer = ('{"code_review":{"commit_sha":"%s","has_unresolved_findings":false,"status":"completed"},'
                 '"code_review":{"commit_sha":"%s","has_unresolved_findings":false,"status":"completed"}}' % (HEAD, HEAD))
        for raw in (inner, outer):
            with self.subTest(raw=raw):
                self.holds(note(f"<!-- codex-review-state:v1 {raw} -->"))
        claude = '{"commit_sha":"%s","has_unresolved_findings":true,"has_unresolved_findings":false}' % HEAD
        self.holds(note(f"<!-- claude-review-state:v1 {claude} -->", user=OWNER),
                   branch="codex/x", commits=[commit("codex")])

    # -- blocker 4: missing or unusable ordering metadata ----------------------------------------------
    def test_finding_without_order_metadata_holds(self):
        clear = note(marker(), at="2026-12-06T00:00:00Z", cid=10)
        f = marker(unresolved=True)
        self.holds(clear, note(f, at=None, cid=11), label="no created_at")
        self.holds(clear, note(f, at="2026-12-06T00:00:00Z", cid=False), label="same second, no id")
        self.holds(clear, note(f, at="2026-12-06T01:00:00Z", cid=False), label="later, no id")
        self.holds(clear, note(f, at="not a time", cid=11), label="unparseable created_at")
        self.holds(clear, note(f, at="2026-12-06T01:00:00Z", cid=True), label="boolean id")
        self.holds(clear, note(f, at="2026-12-06T01:00:00Z", cid="11"), label="string id")
        self.holds(note(marker(), at=None, cid=10), label="clear without created_at")
        self.holds(note(marker(), cid=False), label="clear without id")

    def test_order_is_creation_time_then_id_only(self):
        c, f = marker(), marker(unresolved=True)
        self.check(fixture(comments=[note(f, cid=11), note(c, cid=10)]), False, "same second: id 11 is newer")
        self.check(fixture(comments=[note(f, cid=10), note(c, cid=11)]), True, "same second: id 11 is newer")
        self.check(fixture(comments=[note(c, cid=11), note(f, cid=10)]), True, "list order is irrelevant")
        edited = note(c, at="2026-12-06T00:00:00Z", cid=10, updated_at="2026-12-09T00:00:00Z")
        self.check(fixture(comments=[edited, note(f, at="2026-12-06T01:00:00Z", cid=11)]), False, "edit time")
        self.check(fixture(comments=[note(f, at="2026-12-06T00:00:00+00:00", cid=10),
                                     note(c, at="2026-12-06T00:00:01Z", cid=1)]), True, "offset form parses")

    # -- blocker 5: CodeRabbit ordering and conflicting review evidence -----------------------------------
    def rabbit(self, *reviews, comments=()):
        return fixture(branch="codex/x", commits=[commit("codex")], reviews=list(reviews), comments=list(comments))

    def test_coderabbit_order_is_time_then_id_not_list_position(self):
        self.check(self.rabbit(rabbit_review(11, "CHANGES_REQUESTED"), rabbit_review(10, "APPROVED")), False)
        self.check(self.rabbit(rabbit_review(10, "APPROVED"), rabbit_review(11, "CHANGES_REQUESTED")), False)
        self.check(self.rabbit(rabbit_review(11, "APPROVED"), rabbit_review(10, "CHANGES_REQUESTED")), True)
        self.check(self.rabbit(rabbit_review(10, "CHANGES_REQUESTED"), rabbit_review(11, "APPROVED")), True)

    def test_coderabbit_review_without_order_metadata_holds(self):
        approved = rabbit_review(10, "APPROVED")
        self.check(self.rabbit(approved, rabbit_review(11, "CHANGES_REQUESTED", at=None)), False, "no timestamp")
        self.check(self.rabbit(approved, rabbit_review(None, "CHANGES_REQUESTED")), False, "no id")
        self.check(self.rabbit(rabbit_review(None, "APPROVED")), False, "sole approval without id")
        self.check(self.rabbit(rabbit_review(10, "APPROVED", at=None)), False, "sole approval without time")
        self.check(self.rabbit(rabbit_review(10, "APPROVED", at="soon")), False, "sole approval, bad time")
        self.check(self.rabbit(rabbit_review(10, "APPROVED", commit_id="b" * 40),
                               rabbit_review(None, "CHANGES_REQUESTED", commit_id="b" * 40)), False,
                   "another commit's reviews never clear, and the head has no review")

    def test_newer_unclear_claude_state_holds_after_coderabbit_approval(self):
        approved = rabbit_review(10, "APPROVED", at="2026-12-06T00:00:00Z")
        for findings in (None, True, "unknown"):
            payload = {"commit_sha": HEAD, "has_unresolved_findings": findings}
            body = f"<!-- claude-review-state:v1 {json.dumps(payload)} -->"
            with self.subTest(findings=findings):
                self.check(self.rabbit(approved, comments=[note(body, user=OWNER, at="2026-12-06T01:00:00Z")]),
                           False)
        newer_clear = note(marker("claude"), user=OWNER, at="2026-12-06T01:00:00Z")
        self.check(self.rabbit(approved, comments=[newer_clear]), True, "control: newer clear Claude state")

    def test_clear_claude_state_then_newer_coderabbit_changes_requested_holds(self):
        clear = note(marker("claude"), user=OWNER, at="2026-12-06T00:00:00Z")
        self.check(self.rabbit(rabbit_review(10, "CHANGES_REQUESTED", at="2026-12-06T01:00:00Z"),
                               comments=[clear]), False)
        self.check(self.rabbit(rabbit_review(10, "CHANGES_REQUESTED", at="2026-12-05T00:00:00Z"),
                               comments=[clear]), True, "control: the finding is older than the clear state")

    def test_coderabbit_approval_never_covers_while_another_vendors_newest_state_is_unclear(self):
        """CodeRabbit's approval cannot paper over open findings, whichever came first (verdict blocker 5, and
        tests/test_pr_blockers.py:219 which used to expect the older-finding case to clear)."""
        approved = rabbit_review(10, "APPROVED", at="2026-12-06T00:00:00Z")
        for at in ("2026-12-05T00:00:00Z", "2026-12-07T00:00:00Z"):
            old_f = note(marker("claude", unresolved=True), user=OWNER, at=at)
            self.check(self.rabbit(approved, comments=[old_f]), False, at)
        newer_clear = note(marker("claude"), user=OWNER, at="2026-12-07T00:00:00Z")
        older_f = note(marker("claude", unresolved=True), user=OWNER, at="2026-12-05T00:00:00Z")
        self.check(self.rabbit(approved, comments=[older_f, newer_clear]), True, "the vendor's newest state is clear")

    def test_vendor_clear_then_newer_findings_from_either_vendor_holds_on_a_mixed_stack(self):
        mixed = [commit("claude", sha="1" * 40), commit("codex")]
        c1 = note(marker("codex"), at="2026-12-06T00:00:00Z")
        c2 = note(marker("claude"), user=OWNER, at="2026-12-06T00:30:00Z")
        for newer in (note(marker("codex", unresolved=True), at="2026-12-06T01:00:00Z"),
                      note(marker("claude", unresolved=True), user=OWNER, at="2026-12-06T01:00:00Z")):
            self.check(fixture(commits=mixed, comments=[c1, c2, newer]), False)
        self.check(fixture(commits=mixed, comments=[c1, c2]), True)

    # -- blocker 6: commit inventory and author metadata ---------------------------------------------------
    def stack(self, **overrides):
        data = fixture(comments=[note(marker())])
        data["pull_request"].update(overrides)
        return data

    def test_commit_count_must_be_an_integer_equal_to_the_list(self):
        data = self.stack()
        del data["pull_request"]["commits"]
        self.check(data, False, "count omitted")
        for bad in ("1", "2", None, 1.0, True, 2):
            with self.subTest(count=bad):
                self.check(self.stack(commits=bad), False)
        two = fixture(comments=[note(marker())], commits=[commit("claude", sha="1" * 40), commit("claude")])
        two["pull_request"]["commits"] = "2"
        self.check(two, False, "string count with a full list")
        two["pull_request"]["commits"] = 2
        self.check(two, True, "control: an integer count of 2")

    def test_duplicate_commit_shas_hold(self):
        data = fixture(comments=[note(marker())], commits=[commit("claude"), commit("claude")])
        self.assertEqual(data["pull_request"]["commits"], 2)
        self.check(data, False)

    def test_author_without_name_and_email_holds(self):
        for author in ({"name": "Someone"}, {"name": "Someone", "email": ""}, {"email": "a@x"},
                       {"name": "", "email": "a@x"}, {"name": None, "email": None}, {"name": 5, "email": "a@x"}):
            with self.subTest(author=author):
                c = commit("human")
                c["commit"]["author"] = author
                self.check(fixture(comments=[note(marker())], commits=[c]), False)
        self.check(fixture(comments=[note(marker())], commits=[commit("human")]), True, "control: complete identity")

    def test_non_string_login_holds_and_null_author_does_not(self):
        for login in (["openai"], {"login": "openai"}, 7, True):
            with self.subTest(login=login):
                c = commit("human")
                c["author"] = {"login": login}
                self.check(fixture(comments=[note(marker("claude"), user=OWNER)], commits=[c]), False)
        c = commit("human")
        c["author"] = {"login": "openai"}
        self.check(fixture(comments=[note(marker("claude"), user=OWNER)], commits=[c]), True, "control: string login")
        c = commit("human")
        c["author"] = None  # GitHub returns null for an author with no account
        self.check(fixture(comments=[note(marker("codex"))], commits=[c]), True, "null account is no login")
        c["author"] = "openai"
        self.check(fixture(comments=[note(marker("codex"))], commits=[c]), False, "author is not an object")

    def test_empty_branch_holds_in_both_gates(self):
        for ref in ("", None, 5):
            with self.subTest(ref=ref):
                data = fixture(comments=[note(marker())])
                data["pull_request"]["head"]["ref"] = ref
                self.check(data, False)
        data = fixture(comments=[note(marker())])
        del data["pull_request"]["head"]["ref"]
        self.check(data, False)

    def test_head_must_be_a_full_commit_sha(self):
        for head in ("abc", "A" * 40, "g" * 40, ""):
            with self.subTest(head=head):
                data = fixture(comments=[note(marker(sha=head))], commits=[commit("claude", sha=head)])
                data["pull_request"]["head"]["sha"] = head
                self.check(data, False)

    # -- blocker 7: the explicit no-merge label and title markers -----------------------------------------------
    def test_no_merge_label_and_title_variants_block_everywhere(self):
        for label in ("do-not-merge", "do not merge", "Do Not Merge", "DO_NOT_MERGE", "do_not-merge", " do  not  merge ",
                      "WIP", "wip", "Diagnostic"):
            with self.subTest(label=label):
                data = fixture(comments=[note(marker())], labels=[{"name": label}])
                self.assertEqual(review_gate.decide(data)[0], "HOLD")
                self.assertNotEqual(review_gate.status(data)["state"], "success")
                self.assertTrue(pr_blockers.is_wip(data["pull_request"]))
        for title in ("[do not merge] Review gate", "(do_not_merge) Review gate", "Do Not Merge: review gate",
                      "do_not_merge - review gate", "[Do-Not-Merge] gate", "WIP: gate", "[DIAGNOSTIC] gate"):
            with self.subTest(title=title):
                data = fixture(comments=[note(marker())], title=title)
                self.assertEqual(review_gate.decide(data)[0], "HOLD")
                self.assertNotEqual(review_gate.status(data)["state"], "success")
                self.assertTrue(pr_blockers.is_wip(data["pull_request"]))
        data = fixture(comments=[note(marker())], title="Add a do-not-merge checker", labels=[{"name": "needs review"}])
        self.assertEqual(review_gate.decide(data)[0], "MERGE", "control: the words inside a sentence")


class SuccessorWitnesses(unittest.TestCase):
    """One red witness per input in the OpenAI review of #842 at 34d9052 (842-review/verdict.md, R1, R2,
    G1-G4, R6), under A's ruling: the gate clears only on positive, fully attributed evidence.

    Every case is asserted in ``decide``, ``status`` (success) and ``pr_blockers.review_gate``; each
    group carries a control of the same shape that keeps its outcome."""

    ALL = ("decide", "status", "blockers")
    T0, T1, T2 = "2026-12-06T00:00:00Z", "2026-12-06T01:00:00Z", "2026-12-06T02:00:00Z"

    def outcomes(self, data):
        pr = data["pull_request"]
        return {"decide": review_gate.decide(data)[0] == "MERGE",
                "status": review_gate.status(data)["state"] == "success",
                "blockers": pr_blockers.review_gate(pr, data["issue_comments"], OWNER, data["reviews"],
                                                    data["commits"])[0]}

    def check(self, data, expected, label=""):
        self.assertEqual(self.outcomes(data), dict.fromkeys(self.ALL, expected), label)

    @staticmethod
    def bare(m):
        return m.removeprefix("<!-- ").removesuffix(" -->")

    @staticmethod
    def wrap(vendor, payload):
        return f"<!-- {vendor}-review-state:v1 {json.dumps(payload)} -->"

    def codex_branch(self, **kwargs):
        return fixture(branch="codex/x", commits=[commit("codex")], **kwargs)

    # -- R1: a later clear state never erases earlier malformed evidence from an authorized account ------
    def test_malformed_then_newer_clear_holds(self):
        c = marker()
        for name, body in {"null": "<!-- codex-review-state:v1 null -->",
                           "truncated": '<!-- codex-review-state:v1 {"code_review":',
                           "unknown-sha": marker(sha="unknown"),
                           "fenced-clear": "```\n" + c + "\n```",
                           "quoted-clear": "> " + c,
                           "no-close": c.removesuffix(" -->")}.items():
            with self.subTest(case=name):
                self.check(fixture(comments=[note(body, at=self.T0), note(c, at=self.T1)]), False)
        self.check(self.codex_branch(comments=[note("<!-- claude-review-state:v1 null -->", user=OWNER, at=self.T0),
                                               note(marker("claude"), user=OWNER, at=self.T1)]), False, "claude")

    def test_malformed_from_unrelated_account_stays_ignored(self):
        self.check(fixture(comments=[note("<!-- codex-review-state:v1 null -->", user="someone", at=self.T0),
                                     note(marker(), at=self.T1)]), True)
        self.check(fixture(comments=[note(marker(), at=self.T1)]), True, "control: the clear state alone")

    # -- R2: a newer adverse CodeRabbit review of the head holds on every branch -------------------------
    def test_newer_coderabbit_objection_holds_on_a_non_codex_branch(self):
        for verdict in ("CHANGES_REQUESTED", "COMMENTED"):
            with self.subTest(state=verdict):
                self.check(fixture(comments=[note(marker(), at=self.T0)],
                                   reviews=[rabbit_review(11, verdict, at=self.T1)]), False)

    def test_coderabbit_controls_on_a_non_codex_branch(self):
        self.check(fixture(comments=[note(marker(), at=self.T1)],
                           reviews=[rabbit_review(11, "CHANGES_REQUESTED", at=self.T0)]), True, "older objection")
        self.check(fixture(reviews=[rabbit_review(11, "APPROVED", at=self.T1)]), False, "approval alone never covers")
        self.check(fixture(comments=[note(marker(), at=self.T0)],
                           reviews=[rabbit_review(11, "CHANGES_REQUESTED", at=self.T1, commit_id="b" * 40)]), True,
                   "objection to another commit")

    # -- G1: a marker counts only as a standalone top-level line outside every context -------------------
    def test_marker_in_any_context_never_clears(self):
        c, b = marker(), self.bare(marker())
        bodies = {"pre-bare": "<pre>\n" + b + "\n</pre>", "pre-comment": "<pre>\n" + c + "\n</pre>",
                  "code": "<code>\n" + c + "\n</code>", "div": "<div>\n" + c + "\n</div>",
                  "details-blank-lines": "<details>\n\n" + c + "\n\n</details>",
                  "unclosed-pre": "<pre>\n\n" + c, "multiline-html-comment": "<!--\n" + b + "\n-->",
                  "list-lazy": "- item\n" + c, "quote-lazy": "> quoted\n" + c,
                  "paragraph-bare": "Text\n" + b, "setext-bare": b + "\n---", "bare-then-text": b + "\nmore",
                  "ordered-list": "1. " + c, "list-item": "- " + c}
        for name, body in bodies.items():
            with self.subTest(case=name):
                self.check(fixture(comments=[note(body)]), False)
                self.check(fixture(comments=[note(c, at=self.T0), note(body, at=self.T1)]), False)

    def test_marker_context_controls_still_clear(self):
        # "after-closed-details" and "inline-html" moved to DefensiveWitnesses: under A's G1 ruling
        # (orch-a-20261221-0015) any raw "<" before a marker holds it, whatever tag shape follows.
        c = marker()
        for name, body in {"inline-code-tag": "The `<pre>` tag is used.\n\n" + c,
                           "after-html-comment": "<!-- codex-pull-request-review-summary -->\n" + c,
                           "after-fence": "```\ncode\n```\n" + c,
                           "bare": self.bare(c),
                           "codex-real": state("codex")["body"]}.items():
            with self.subTest(case=name):
                self.check(fixture(comments=[note(body)]), True)

    # -- G2: one comment from an authorized account carries at most one marker token ---------------------
    def test_two_marker_tokens_in_one_authorized_comment_hold(self):
        c = marker()
        for name, body in {"clear-codex-then-claude-finding": c + "\n" + marker("claude", unresolved=True),
                           "clear-codex-then-claude-clear": c + "\n" + marker("claude"),
                           "claude-first": marker("claude") + "\n\n" + c,
                           "second-token-in-prose": c + "\n\nSee the claude-review-state: notes."}.items():
            with self.subTest(case=name):
                self.check(fixture(comments=[note(body)]), False)
        two_claude = note(marker("claude") + "\n" + marker("claude", unresolved=True), at=self.T1)
        self.check(fixture(comments=[note(c, at=self.T0), two_claude]), False, "codex account, two claude tokens")
        self.check(self.codex_branch(comments=[note(marker("claude") + "\n\n" + c, user=OWNER)]), False,
                   "owner comment with both vendors")

    def test_two_markers_from_unrelated_account_stay_ignored(self):
        self.check(fixture(comments=[note(marker(), at=self.T0),
                                     note(marker() + "\n" + marker("claude", unresolved=True), user="someone",
                                          at=self.T1)]), True)

    # -- G3: the payload is validated before the stale check ----------------------------------------------
    def test_malformed_payload_never_hides_as_stale(self):
        old, other = "b" * 40, "c" * 40
        good = {"commit_sha": old, "status": "completed", "has_unresolved_findings": True}
        codex = {"outer-stale-nested-null": {"commit_sha": old, "code_review": None},
                 "outer-and-nested-disagree": {"commit_sha": old, "code_review": dict(good, commit_sha=other)},
                 "outer-stale-no-review": {"commit_sha": old},
                 "nested-without-status": {"code_review": {"commit_sha": old, "has_unresolved_findings": True}},
                 "status-not-a-string": {"code_review": dict(good, status=1)},
                 "findings-not-a-verdict": {"code_review": dict(good, has_unresolved_findings="maybe")},
                 "completed-without-findings": {"code_review": {"commit_sha": old, "status": "completed"}},
                 "review-not-an-object": {"commit_sha": old, "code_review": [good]}}
        for name, payload in codex.items():
            with self.subTest(case=name):
                self.check(fixture(comments=[note(marker(), at=self.T0),
                                             note(self.wrap("codex", payload), at=self.T1)]), False)
        clear = note(marker("claude"), user=OWNER, at=self.T0)
        for name, payload in {"claude-without-findings": {"commit_sha": old},
                              "claude-findings-null": {"commit_sha": old, "has_unresolved_findings": None}}.items():
            with self.subTest(case=name):
                self.check(self.codex_branch(comments=[clear, note(self.wrap("claude", payload), user=OWNER,
                                                                   at=self.T1)]), False)

    def test_valid_stale_payload_stays_irrelevant(self):
        old = "b" * 40
        self.check(fixture(comments=[note(marker(sha=old))]), False, "stale alone never clears")
        self.check(fixture(comments=[note(marker(), at=self.T0), note(marker(sha=old, unresolved=True), at=self.T1)]),
                   True, "a valid stale finding")
        running = self.wrap("codex", {"code_review": {"commit_sha": old, "status": "running"}})
        self.check(fixture(comments=[note(marker(), at=self.T0), note(running, at=self.T1)]), True,
                   "a stale review still running")
        outer = self.wrap("codex", {"commit_sha": old, "code_review": {"commit_sha": old, "status": "completed",
                                                                      "has_unresolved_findings": "true"}})
        self.check(fixture(comments=[note(marker(), at=self.T0), note(outer, at=self.T1)]), True, "outer agrees")

    # -- G4: a non-clear CodeRabbit review without a usable commit id holds ----------------------------
    def test_unclear_coderabbit_review_without_usable_commit_id_holds(self):
        clear = note(marker("claude"), user=OWNER, at=self.T0)
        for commit_id in (None, "", "unknown", "B" * 40, "b" * 39, 5):
            for verdict in ("CHANGES_REQUESTED", "COMMENTED"):
                with self.subTest(commit_id=commit_id, state=verdict):
                    self.check(self.codex_branch(comments=[clear], reviews=[
                        rabbit_review(11, verdict, at=self.T1, commit_id=commit_id)]), False)
        missing = rabbit_review(11, "CHANGES_REQUESTED", at=self.T1)
        del missing["commit_id"]
        self.check(self.codex_branch(comments=[clear], reviews=[missing]), False, "no commit_id key")
        self.check(fixture(comments=[note(marker(), at=self.T0)],
                           reviews=[rabbit_review(11, "CHANGES_REQUESTED", at=self.T1, commit_id=None)]), False,
                   "non-codex branch")

    def test_coderabbit_commit_id_controls(self):
        clear = note(marker("claude"), user=OWNER, at=self.T0)
        self.check(self.codex_branch(comments=[clear], reviews=[
            rabbit_review(11, "CHANGES_REQUESTED", at=self.T1, commit_id="b" * 40)]), True, "valid stale SHA")
        self.check(self.codex_branch(comments=[clear], reviews=[
            rabbit_review(11, "APPROVED", at=self.T1, commit_id=None)]), True, "an approval without a commit id")
        self.check(self.codex_branch(reviews=[rabbit_review(11, "APPROVED", at=self.T1, commit_id=None)]), False,
                   "which never covers anything")

    # -- R6: a present account needs a string login; every inventory SHA is 40 lowercase hex -------------
    def test_present_account_without_string_login_holds(self):
        for account in ({"login": None}, {}):
            with self.subTest(account=account):
                c = commit("human")
                c["author"] = account
                self.check(fixture(comments=[note(marker())], commits=[c]), False)
        c = commit("human")
        c["author"] = None
        self.check(fixture(comments=[note(marker())], commits=[c]), True, "control: a null account")

    def test_every_inventory_sha_is_a_full_commit_sha(self):
        for sha in ("unknown", "abc1234", "B" * 40, "b" * 41, "g" * 40):
            with self.subTest(sha=sha):
                self.check(fixture(comments=[note(marker())], commits=[commit(sha=sha), commit()]), False)
        self.check(fixture(comments=[note(marker())], commits=[commit(sha="b" * 40), commit()]), True,
                   "control: two full SHAs")


class DefensiveWitnesses(unittest.TestCase):
    """Red witnesses for A's ruling on #842 HOLD 2 at b36c48c (orch-a-20261221-0015/842-ruling.md).

    R1: every state the gates read, the current head's included, passes the same field-type check that
    stale states already pass; malformed head evidence holds even when a later valid review follows.
    G1: a marker counts only when the comment text before it has no raw "<" outside a backtick code span
    or a fenced code block, whatever tag shape follows.  Every case is asserted in ``decide``,
    ``status`` and ``pr_blockers.review_gate``."""

    T0, T1, ALL = SuccessorWitnesses.T0, SuccessorWitnesses.T1, SuccessorWitnesses.ALL
    outcomes = SuccessorWitnesses.outcomes
    check = SuccessorWitnesses.check
    bare = staticmethod(SuccessorWitnesses.bare)
    wrap = staticmethod(SuccessorWitnesses.wrap)
    codex_branch = SuccessorWitnesses.codex_branch

    # -- R1: one validator for every state, current head included ----------------------------------------
    def test_malformed_current_head_codex_state_holds_beside_later_valid_review(self):
        cases = {"null-status": {"commit_sha": HEAD, "status": None, "has_unresolved_findings": False},
                 "missing-status": {"commit_sha": HEAD, "has_unresolved_findings": False},
                 "status-not-a-string": {"commit_sha": HEAD, "status": 1, "has_unresolved_findings": False},
                 "completed-null-findings": {"commit_sha": HEAD, "status": "completed",
                                             "has_unresolved_findings": None},
                 "completed-missing-findings": {"commit_sha": HEAD, "status": "completed"},
                 "completed-findings-not-a-verdict": {"commit_sha": HEAD, "status": "completed",
                                                      "has_unresolved_findings": "maybe"}}
        for name, review in cases.items():
            with self.subTest(case=name):
                bad = self.wrap("codex", {"code_review": review})
                self.check(fixture(comments=[note(bad, at=self.T0), note(marker(), at=self.T1)]), False)

    def test_malformed_current_head_claude_state_holds_beside_later_valid_review(self):
        for name, payload in {"null-findings": {"commit_sha": HEAD, "has_unresolved_findings": None},
                              "missing-findings": {"commit_sha": HEAD}}.items():
            with self.subTest(case=name):
                bad = note(self.wrap("claude", payload), user=OWNER, at=self.T0)
                self.check(self.codex_branch(comments=[bad, note(marker("claude"), user=OWNER, at=self.T1)]),
                           False)

    def test_r1_controls_still_clear(self):
        running = self.wrap("codex", {"code_review": {"commit_sha": HEAD, "status": "running"}})
        self.check(fixture(comments=[note(running, at=self.T0), note(marker(), at=self.T1)]), True,
                   "a head review still running, without findings, then a clear one")
        self.check(fixture(comments=[note(marker())]), True, "a clear head state alone")
        self.check(self.codex_branch(comments=[note(marker("claude"), user=OWNER)]), True, "a clear Claude state")

    # -- G1: no raw "<" before the marker outside a code span or fenced block ----------------------------
    def test_any_raw_angle_bracket_before_the_marker_holds(self):
        c, b = marker(), self.bare(marker())
        bodies = {
            # the reviewer's two refusal fixtures
            "multiline-pre-opening-tag": '<pre\n class="sample">\n\n' + b + "\n\n</pre>",
            "quoted-attribute-with-lt": '<pre title="a < b">\n\n' + b + "\n\n</pre>",
            # former controls, flipped by G1 ("whatever tag shape follows")
            "after-closed-details": "<details>x</details>\n\n" + c,
            "inline-html": "A <b>bold</b> word.\n\n" + c,
            # shapes the deleted tag regex never saw
            "plain-less-than": "Check that a < b.\n\n" + c,
            "autolink": "<https://example.com>\n\n" + c,
            "generic": "Example uses List<Item>.\n\n" + c,
            # the summary header is exempt only as the exact whole line
            "comment-closed-early": "<!--> <pre> -->\n" + c,
            "comment-then-tag": "<!-- a --> <pre> -->\n" + c,
            "summary-header-then-tag": "<!-- codex-pull-request-review-summary --> <pre>\n" + c,
            "other-comment": "<!-- note -->\n" + c,
            # text that only looks like a code span
            "escaped-backticks": "\\`<pre>\\`\n\n" + c,
            "unmatched-opening-run": "x`` <pre> `y`\n\n" + c,
            "span-across-lines": "x `\n` <pre> `\n\n" + c,
        }
        for name, body in bodies.items():
            with self.subTest(case=name):
                self.check(fixture(comments=[note(body)]), False)
                self.check(fixture(comments=[note(c, at=self.T0), note(body, at=self.T1)]), False)

    def test_g1_controls_still_clear(self):
        c = marker()
        for name, body in {"lt-inside-fence": "```\nList<Item> <pre>\n```\n\n" + c,
                           "lt-inside-tilde-fence": "~~~\n<details>\n~~~\n" + c,
                           "lt-in-code-span": "The `<pre>` tag and `a < b`.\n\n" + c,
                           "lt-in-double-backtick-span": "``a ` <pre>``\n\n" + c,
                           "lt-after-the-marker": c + "\n\n<details>x</details>",
                           "summary-header": "<!-- codex-pull-request-review-summary -->\n" + c,
                           "codex-real": state("codex")["body"]}.items():
            with self.subTest(case=name):
                self.check(fixture(comments=[note(body)]), True)

    # -- R6: a fence opened with 1-3 spaces of indent may sit in a list item and end early (orch-a-20261221-0415) --
    def test_any_indented_opening_fence_holds_every_later_marker(self):
        c, b = marker(), self.bare(marker())
        bodies = {f"list-item-fence-{n}": "- a\n\n" + " " * n + "```\n  x\n```\n\n" + b + "\n\n```"
                  for n in (1, 2, 3)}
        bodies.update({
            "list-item-tilde-fence": "- a\n\n  ~~~\n  x\n~~~\n\n" + b + "\n\n~~~",
            "closed-indented-fence": "  ```\nx\n  ```\n\n" + c,
            "after-a-later-column-zero-fence": " ```\nx\n ```\n\n```\ny\n```\n\n" + c,
        })
        for name, body in bodies.items():
            with self.subTest(case=name):
                self.check(fixture(comments=[note(body)]), False)
                self.check(fixture(comments=[note(c, at=self.T0), note(body, at=self.T1)]), False)

    def test_indented_fence_controls_still_clear(self):
        c = marker()
        for name, body in {"marker-before-indented-fence": c + "\n\n  ```\nx\n  ```",
                           "column-zero-fence": "```\nx\n```\n\n" + c,
                           "indented-line-inside-column-zero-fence": "```\n  ~~~\n```\n\n" + c,
                           "indented-closer-of-column-zero-fence": "```\nx\n  ```\n\n" + c}.items():
            with self.subTest(case=name):
                self.check(fixture(comments=[note(body)]), True)

    def test_markdown_blank_lines_require_ascii_whitespace(self):
        c = marker()
        b = self.bare(c)
        for body in (
            "```\ncode\n```\u00a0\n\n" + c,
            "Paragraph\n\u00a0\n" + c,
            b + "\n\u00a0",
        ):
            with self.subTest(body=body):
                self.check(fixture(comments=[note(body)]), False)

    def test_indented_code_does_not_remove_literal_backticks(self):
        for indent in ("\t", "    ", " \t", "   \t"):
            with self.subTest(indent=indent):
                body = indent + "`a < b`\n\n" + marker()
                self.check(fixture(comments=[note(body)]), False)

    def test_ascii_blank_line_and_inline_span_controls(self):
        c = marker()
        for body in (
            "```\ncode\n``` \t\n\n" + c,
            "Paragraph\n \t\n" + c,
            self.bare(c) + "\n \t",
            "Three spaces `a < b`\n\n" + c,
        ):
            with self.subTest(body=body):
                self.check(fixture(comments=[note(body)]), True)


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
        review = {"id": 1, "user": {"login": "coderabbitai[bot]"}, "commit_id": HEAD, "state": "APPROVED", "submitted_at": "2026-12-06T00:00:00Z"}
        self.assertEqual(review_gate.status(fixture(branch="codex/x", reviews=[review]))["state"], "success")

    def test_codex_branch_ignores_a_codex_review(self):
        self.assertEqual(review_gate.status(fixture(branch="codex/x", comments=[state()]))["state"], "pending")

    def test_codex_branch_with_claude_findings_fails(self):
        self.assertEqual(review_gate.status(fixture(branch="codex/x", comments=[state("claude", unresolved=True)]))["state"], "failure")

    def test_codex_branch_with_coderabbit_changes_requested_fails(self):
        review = {"id": 1, "user": {"login": "coderabbitai[bot]"}, "commit_id": HEAD, "state": "CHANGES_REQUESTED", "submitted_at": "2026-12-06T00:00:00Z"}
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


RESOLVED = "Fixed, thanks.\n\nReview thread resolved.\n\n<sub>note</sub>"


def thread_comment(ident, login="coderabbitai", body="finding", review=None):
    # In ReplyWrapperWitnesses.data comment 3 belongs to the wrapper review 50.
    review = (50 if ident == 3 else 40) if review is None else review
    return {"databaseId": ident, "author": {"login": login}, "body": body, "pullRequestReview": {"databaseId": review}}


def review_thread(*nodes, resolved=True, by="coderabbitai[bot]", total=None):
    return {"isResolved": resolved, "resolvedBy": {"login": by} if by else None,
            "comments": {"totalCount": len(nodes) if total is None else total, "nodes": list(nodes)}}


def inline(ident, review_id, reply_to=None, login="coderabbitai[bot]"):
    return {"id": ident, "pull_request_review_id": review_id, "in_reply_to_id": reply_to,
            "user": {"login": login}, "body": "x", "commit_id": "b" * 40}


class ReplyWrapperWitnesses(unittest.TestCase):
    """R34 (journal #849): CodeRabbit's reply "that is fixed" arrives as an empty COMMENTED review.

    Only that shape, fully evidenced, is ignored; every other case keeps the HOLD.  Each case is
    asserted in ``decide``, ``status`` and ``pr_blockers.review_gate``."""

    def data(self, **overrides):
        wrapper = dict(rabbit_review(50, "COMMENTED", at="2026-12-06T02:00:00Z"), body="")
        data = fixture(comments=[state()], reviews=[wrapper])
        data["review_comments"] = [inline(1, 40), inline(2, 41, 1, OWNER), inline(3, 50, 1)]
        data["review_threads"] = [review_thread(
            thread_comment(1), thread_comment(2, OWNER, "please re-check"), thread_comment(3, body=RESOLVED))]
        data.update(overrides)
        return data

    def check(self, data, expected):
        pr = data["pull_request"]
        got = {"decide": review_gate.decide(data)[0] == "MERGE",
               "status": review_gate.status(data)["state"] == "success",
               "blockers": pr_blockers.review_gate(
                   pr, data["issue_comments"], OWNER, data["reviews"], data["commits"],
                   data.get("review_comments"), data.get("review_threads"))[0]}
        self.assertEqual(got, dict.fromkeys(got, expected))

    def test_resolved_reply_wrapper_clears(self):
        self.check(self.data(), True)

    def test_disputing_reply_on_an_open_thread_holds(self):
        self.check(self.data(review_threads=[review_thread(
            thread_comment(1), thread_comment(3, body="Still broken."), resolved=False, by=None)]), False)

    def test_later_dispute_on_a_resolved_thread_holds(self):
        self.check(self.data(review_threads=[review_thread(
            thread_comment(1), thread_comment(3, body=RESOLVED), thread_comment(4, body="Still broken."))]), False)

    def test_resolution_quoted_or_fenced_is_not_a_statement(self):
        for body in ("> Review thread resolved.\n\nNo.", "```\nReview thread resolved.\n```\nNo."):
            with self.subTest(body=body):
                self.check(self.data(review_threads=[review_thread(
                    thread_comment(1), thread_comment(3, body=body))]), False)

    def test_thread_resolved_by_someone_else_holds(self):
        self.check(self.data(review_threads=[review_thread(
            thread_comment(1), thread_comment(3, body=RESOLVED), by=OWNER)]), False)

    def test_new_root_finding_with_empty_body_holds(self):
        self.check(self.data(review_comments=[inline(3, 50)]), False)

    def test_reply_mixed_with_a_root_finding_holds(self):
        self.check(self.data(review_comments=[inline(3, 50, 1), inline(9, 50)]), False)

    def test_no_inline_comments_holds(self):
        self.check(self.data(review_comments=[inline(1, 40)]), False)

    def test_missing_or_partial_evidence_holds(self):
        for key in ("review_comments", "review_threads"):
            for value in (None, []):
                with self.subTest(key=key, value=value):
                    self.check(self.data(**{key: value}), False)
        for nodes, total in (([thread_comment(1), thread_comment(3, body=RESOLVED)], 3),
                             ([thread_comment(3, body=RESOLVED)], None),
                             ([thread_comment(1, body=RESOLVED)], None)):
            with self.subTest(nodes=nodes, total=total):
                self.check(self.data(review_threads=[review_thread(*nodes, total=total)]), False)

    def test_review_body_must_be_present_and_empty(self):
        for body in (None, "One finding outside the diff."):
            data = self.data()
            data["reviews"][0]["body"] = body
            with self.subTest(body=body):
                self.check(data, False)

    def test_earlier_changes_requested_still_holds(self):
        data = self.data()
        data["reviews"].insert(0, dict(rabbit_review(40, "CHANGES_REQUESTED", at="2026-12-06T01:00:00Z"), body="x"))
        self.check(data, False)

    def test_wrapper_alone_covers_nothing(self):
        self.check(self.data(issue_comments=[]), False)

    def test_resolution_inside_html_or_before_more_text_is_not_a_statement(self):
        for body in ("<blockquote>\nReview thread resolved.\n</blockquote>\n\nStill broken.",
                     "<blockquote>\n\nReview thread resolved.", "<!--\n\nReview thread resolved.",
                     "Review thread resolved.\n\nStill broken.", "> old words\nReview thread resolved."):
            with self.subTest(body=body):
                self.check(self.data(review_threads=[review_thread(
                    thread_comment(1), thread_comment(3, body=body))]), False)

    def test_footer_shape_coderabbit_really_posts_is_accepted(self):
        body = ("<details>\n<summary>Analysis</summary>\n\n```shell\necho '<blockquote>'\n```\n\n</details>\n\n"
                "Checked.\n\nReview thread resolved.\n\n<sub><i>You are interacting with an AI system.</i></sub>\n\n"
                "<!-- This is an auto-generated reply by CodeRabbit -->")
        self.check(self.data(review_threads=[review_thread(thread_comment(1), thread_comment(3, body=body))]), True)

    def test_a_comment_missing_from_the_rest_listing_holds(self):
        threads = self.data()["review_threads"]
        threads.append(review_thread(thread_comment(9, review=50), resolved=False, by=None))
        self.check(self.data(review_threads=threads), False)

    def test_one_partly_read_thread_holds(self):
        threads = self.data()["review_threads"]
        threads.append(review_thread(thread_comment(9), total=2))
        self.check(self.data(review_threads=threads), False)

    def evidence_calls(self, data, threads_reply):
        rest = {"pulls/5": data["pull_request"], "issues/5/comments": data["issue_comments"],
                "pulls/5/reviews": data["reviews"], "pulls/5/commits": data["commits"],
                "pulls/5/comments": data["review_comments"]}
        calls = []

        def fake(endpoint):
            calls.append(endpoint.split("?")[0])
            return rest[endpoint.split("?")[0].split("{repo}/")[1]]

        with mock.patch.object(review_gate, "_gh", fake), \
                mock.patch.object(review_gate, "_gh_graphql", threads_reply):
            return review_gate.fetch(5), calls

    def test_fetch_reads_threads_only_for_a_candidate_wrapper(self):
        data = self.data()
        reply = {"data": {"repository": {"pullRequest": {"reviewThreads": {
            "pageInfo": {"hasNextPage": False}, "nodes": data["review_threads"]}}}}}
        got, _ = self.evidence_calls(data, lambda query, variables: reply)
        self.assertEqual(review_gate.decide(got)[0], "MERGE")
        data["reviews"] = [rabbit_review(1, "APPROVED")]
        got, calls = self.evidence_calls(data, lambda query, variables: self.fail("no candidate"))
        self.assertNotIn("repos/{owner}/{repo}/pulls/5/comments", calls)

    def test_unreadable_threads_hold_without_crashing(self):
        def boom(query, variables):
            raise RuntimeError("HTTP 502")

        page = {"pageInfo": {"hasNextPage": True}, "nodes": self.data()["review_threads"]}
        partial = {"data": {"repository": {"pullRequest": {"reviewThreads": page}}}}
        def cut(query, variables):
            raise http.client.IncompleteRead(b"")

        for reply in (boom, cut, lambda q, v: {"errors": [{"message": "no"}]}, lambda q, v: {"data": None},
                      lambda q, v: partial):
            got, _ = self.evidence_calls(self.data(), reply)
            self.assertEqual(review_gate.decide(got)[0], "HOLD")


if __name__ == "__main__":
    unittest.main()
