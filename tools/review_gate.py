#!/usr/bin/env python3
"""Decide MERGE or HOLD from saved pull-request review data (#587).

    python3 tools/review_gate.py PR.json
    python3 tools/review_gate.py --fetch N
    python3 tools/review_gate.py --fetch N --status-json   # the `cross-vendor-review` commit status

The input contains the pull request (head SHA and branch, draft flag, title and
labels), issue comments, reviews and commits.  --fetch obtains those records with
REST ``gh api`` calls.  Only when CodeRabbit left an empty COMMENTED review of the
head does it also read the inline review comments (REST) and the review threads
(one GraphQL query: REST has no "resolved" field).  This tool is read-only and
never merges a pull request.  It does not inspect or print repository content.
"""
from __future__ import annotations

import argparse
import datetime as dt
import http.client
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

# Review-state markers (#842).  ONE strict, fail-closed grammar shared by both gates.  The gate
# clears only on positive, fully attributed evidence; anything else that looks like a review holds.
# These rules read only comments from the vendor's authorized accounts; other accounts are ignored.
#   * A comment with a ``-review-state:`` token is a state.  It must carry exactly ONE token in the
#     whole comment (any vendor), on a line that is exactly ``<!-- codex|claude-review-state:v1 {JSON} -->``
#     (or the bare form without both delimiters) in column 0, standing alone at the top level: not in
#     a code fence, a quote, a list or a paragraph, and with no raw ``<`` before it outside a code span
#     or fenced block, whatever tag shape follows (``_marker_lines``; no HTML parsing).  Nor may any
#     opening fence indented 1-3 spaces precede it, closed or not (R6; no list parsing).
#     Anything else is a MALFORMED state.  A lone token of the other vendor is that vendor's business.
#   * A malformed state that bears on the head holds the gate even when a newer clear state follows;
#     the recovery is to edit or delete the comment (the gate re-reads live comments on every run).
#   * Every payload, the head's included, is validated in full before the stale check: the required
#     nested SHA is 40 lowercase hex, the outer SHA agrees with it, the types are right (a null or
#     missing status or completed verdict fails).  Only a fully valid state for another SHA is stale
#     and ignored.  A duplicate JSON key is malformed.
#   * Order is (created_at, id) of the comment, never list position, edit time or the review body.
#     A state comment or CodeRabbit review without a usable timestamp and integer id holds the gate.
#   * A CodeRabbit review that is not APPROVED and has no usable commit_id holds the gate.
#   * R34: GitHub records CodeRabbit's "that is fixed" thread reply as an empty COMMENTED review.
#     It is dropped (never counted as clear) only when ``_reply_wrapper`` finds every fact present.
SHA_RE = re.compile(r"[0-9a-f]{40}")
_LINE_BREAK_RE = re.compile(r"\r\n|\r|\n")
_TOKEN_RE = re.compile(r"(\w*)-review-state:", re.IGNORECASE)
_MARKER_LINE_RE = re.compile(
    r"(?:<!--[ \t]*(?P<v1>codex|claude)-review-state:v1[ \t]+(?P<j1>\{.*\})[ \t]*-->"
    r"|(?P<v2>codex|claude)-review-state:v1[ \t]+(?P<j2>\{.*\}))[ \t]*")
# A label or title marker ignores case and treats spaces, hyphens and underscores alike.
BLOCKING = {"do-not-merge", "diagnostic", "wip"}
# Who may post a review state: Codex's bot; Claude's reviewer runs under the owner's account.
# Known limit: Codex Cloud opens its PRs under that same account, so for a codex/ branch a
# Claude marker is only as trustworthy as the account; a dedicated reviewer account would fix it.
AUTHORS = {"codex": {"chatgpt-codex-connector[bot]", "chatgpt-codex-connector"},
           "claude": {"4444j99", "claude[bot]"}}
# A title marks the pull request only as a prefix (WIP: ..., [diagnostic] ...) or in brackets.
# A bare leading word ("Diagnostic page for X") is not a marker; it needs a colon or dash, or brackets.
_MARK = r"(do[\s_-]*not[\s_-]*merge|diagnostic|wip)"
TITLE_MARK_RE = re.compile(rf"^\s*{_MARK}\s*[:\-–—]|[\[(]{_MARK}[\])]", re.I)
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
# G1 (A's ruling, orch-a-20261221-0015): no HTML parsing.  A raw "<" before a marker, outside a code
# span or fenced block, holds it.  A code span opens only on a whole backtick run that no backtick or
# backslash precedes and closes on the next run of the same length on that line.  A backtick left
# over on any line could pair across lines, so then every "<" before the marker counts.
_CODE_SPAN_RE = re.compile(r"(?<![`\\])(`+)(?!`).*?(?<!`)\1(?!`)")
# The one exception: Codex's own header line, exactly, which its review body puts before the marker.
CODEX_SUMMARY_LINE = "<!-- codex-pull-request-review-summary -->"
CODERABBIT = {"coderabbitai", "coderabbitai[bot]", "coderabbit[bot]"}
VENDORS = ("claude", "codex")
# Reasons that name a defect in the review evidence; the commit status reports them as failures.
FAIL_PREFIXES = ("pull request is marked", "pull request head", "malformed review state",
                 "review evidence", "conflicting review")


class EvidenceError(ValueError):
    """Review evidence that cannot be ordered or read safely; the gate holds."""


def _norm_label(value: Any) -> str:
    return re.sub(r"[\s_-]+", "-", str(value).strip().lower())


def _pr(data: dict[str, Any]) -> dict[str, Any]:
    return data.get("pull_request") or data.get("pr") or data


def _head(pr: dict[str, Any]) -> tuple[Any, Any]:
    head = pr.get("head")
    head = head if isinstance(head, dict) else {}
    return (pr.get("head_sha") or head.get("sha") or "",
            pr.get("branch") or pr.get("head_branch") or head.get("ref") or "")


def head_problem(head_sha: Any, branch: Any) -> str | None:
    """Why the pull request head cannot be reviewed, or None.  Both gates start here."""
    if not head_sha or not branch:
        return "pull request head SHA or branch is missing"
    if not isinstance(head_sha, str) or not SHA_RE.fullmatch(head_sha):
        return "pull request head SHA is not a full lowercase commit SHA"
    if not isinstance(branch, str) or not branch.strip():
        return "pull request head branch is not a branch name"
    return None


def _labels(pr: dict[str, Any]) -> set[str]:
    out = set()
    for label in pr.get("labels") or []:
        out.add(_norm_label(label.get("name", "") if isinstance(label, dict) else label))
    return out


def marked(pr: dict[str, Any]) -> str | None:
    """The first do-not-merge / diagnostic / wip marker in the labels or the title, normalised, or None."""
    title = str(pr.get("title") or "").strip()
    hit = TITLE_MARK_RE.search(title)
    found = (BLOCKING & _labels(pr)) | ({_norm_label(hit.group(1) or hit.group(2))} if hit else set())
    return sorted(found)[0] if found else None


def _login(item: Any) -> str:
    user = item.get("user") if isinstance(item, dict) else None
    login = user.get("login") if isinstance(user, dict) else user
    return login.lower() if isinstance(login, str) else ""


def _parse_time(value: Any) -> dt.datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        when = dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return when.astimezone(dt.timezone.utc) if when.tzinfo else None


def _order(item: dict[str, Any], field: str) -> tuple[dt.datetime, int] | None:
    """(time, id) of a comment (``created_at``) or review (``submitted_at``); None when unusable."""
    when, ident = _parse_time(item.get(field)), item.get("id")
    if when is None or isinstance(ident, bool) or not isinstance(ident, int) or ident < 1:
        return None
    return when, ident


def _marker_lines(body: str) -> list[tuple[str, str, bool]]:
    """(vendor, raw JSON, in_context) for every line that is exactly a marker.

    ``in_context`` is False only for a standalone top-level line: outside every code fence (an
    unclosed fence runs to the end); with no raw "<" in the text before it outside fences and code
    spans (G1; ``CODEX_SUMMARY_LINE`` exactly is the one exempt line); preceded by the start of the
    body, a blank line, a closed fence, ``CODEX_SUMMARY_LINE`` or another marker line, so it is no
    list, quote or paragraph continuation; and, in the bare form, followed by a blank line or the
    end, so it is no paragraph or heading.  An opening fence indented 1-3 spaces puts every later
    marker in context: it may sit in a list item that a column-0 fence ends, which opens a new block
    where this scan reads a close. Only ASCII spaces and tabs make a blank line or
    trail a fence closer. Backticks in indented code are literal. A marker in context
    can only hold the gate."""
    found, fence, fresh = [], None, True
    lt_outside_spans = lt_anywhere = stray_tick = indented_fence = False
    lines = _LINE_BREAK_RE.split(body)
    for index, line in enumerate(lines):
        m = FENCE_RE.match(line)
        hit = _MARKER_LINE_RE.fullmatch(line)
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line.strip(" \t").strip(fence[0]):
                fence, fresh = None, True
            elif hit:
                found.append((hit.group("v1") or hit.group("v2"), hit.group("j1") or hit.group("j2"), True))
            continue
        if m and not (m.group(1)[0] == "`" and "`" in line[m.end():]):
            fence = m.group(1)
            indented_fence = indented_fence or m.start(1) > 0
            continue
        if hit:
            bare = hit.group("v2") is not None
            following = lines[index + 1] if index + 1 < len(lines) else ""
            raw_lt = lt_outside_spans or (stray_tick and lt_anywhere)
            standalone = fresh and not raw_lt and not indented_fence and not (bare and following.strip(" \t"))
            found.append((hit.group("v1") or hit.group("v2"), hit.group("j1") or hit.group("j2"), not standalone))
        summary = line == CODEX_SUMMARY_LINE
        if not summary:
            expanded = line.expandtabs(4)
            indent_columns = len(expanded) - len(expanded.lstrip(" "))
            rest = line if indent_columns >= 4 else _CODE_SPAN_RE.sub("", line)
            lt_outside_spans = lt_outside_spans or "<" in rest
            lt_anywhere = lt_anywhere or "<" in line
            stray_tick = stray_tick or "`" in rest
        fresh = not line.strip(" \t") or summary or (hit is not None and hit.group("v1") is not None)
    return found


def _strict_json(raw: str) -> Any:
    def pairs(items):
        keys = [key for key, _ in items]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate JSON key")
        return dict(items)

    def constant(name):
        raise ValueError(f"non-JSON constant {name}")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


_MISSING = object()


def _complete(vendor: str, review: dict[str, Any]) -> bool:
    """True when a structurally valid review also has the value types every state needs, the head's
    included (A's R1): a string status (Codex) and, once completed (a Claude state always is), a
    findings verdict that is a boolean or "true"/"false".  A null or missing value fails."""
    status = review.get("status") if vendor == "codex" else "completed"
    if not isinstance(status, str):
        return False
    findings = review.get("has_unresolved_findings", _MISSING)
    if findings is _MISSING:
        return status != "completed"
    return findings is True or findings is False or findings in ("true", "false")


def _verdict(vendor: str, payload: Any, head_sha: str) -> dict[str, Any] | None:
    """Judge one marker payload, validated in full BEFORE the stale check (#842 G3).

    The nested review must be an object whose ``commit_sha`` is 40 lowercase hex, a Codex outer
    ``commit_sha``, when present, must equal it, and the field types must pass ``_complete``: one
    check for every state, the head's included (A's R1).  None (irrelevant) only for a fully valid
    state of another commit; anything else is malformed."""
    malformed = {"payload": {}, "done": False, "clear": False, "malformed": True}
    if not isinstance(payload, dict):
        return malformed
    review = payload.get("code_review") if vendor == "codex" else payload
    if not isinstance(review, dict):
        return malformed
    sha = review.get("commit_sha")
    if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
        return malformed
    if vendor == "codex" and "commit_sha" in payload and payload["commit_sha"] != sha:
        return malformed
    if not _complete(vendor, review):
        return malformed
    if sha != head_sha:
        return None
    done = vendor != "codex" or review.get("status") == "completed"
    unresolved = review.get("has_unresolved_findings")
    return {"payload": payload, "done": done, "malformed": False,
            "clear": done and (unresolved is False or unresolved == "false")}


def head_states(comments: list[dict], vendor: str, accounts: set[str], head_sha: str) -> list[dict]:
    """Every state of ``vendor`` that bears on the head, oldest first by (created_at, id).

    Raises EvidenceError when a state comment cannot be ordered.  This one function serves both gates."""
    states = []
    for comment in comments or []:
        if not isinstance(comment, dict) or _login(comment) not in accounts:
            continue
        body = comment.get("body")
        body = body if isinstance(body, str) else ""
        # Every token of every vendor counts (G2): one comment carries at most one state.
        tokens = [m.group(1).lower() for m in _TOKEN_RE.finditer(body)]
        if not tokens or (len(tokens) == 1 and tokens[0] in VENDORS and tokens[0] != vendor):
            continue
        order = _order(comment, "created_at")
        if order is None:
            raise EvidenceError(f"state comment {comment.get('id')!r} lacks a usable created_at or integer id")
        lines = [(raw, in_context) for v, raw, in_context in _marker_lines(body) if v == vendor]
        verdict = {"payload": {}, "done": False, "clear": False, "malformed": True}
        # A marker in any context (G1) is malformed whatever its SHA: code samples never clear.
        if len(tokens) == 1 and len(lines) == 1 and not lines[0][1]:
            try:
                verdict = _verdict(vendor, _strict_json(lines[0][0]), head_sha)
            except (ValueError, RecursionError):
                pass
            if verdict is None:
                continue
        states.append({"created_at": comment["created_at"], "id": comment["id"], "key": order,
                       "source": vendor, **verdict})
    states.sort(key=lambda state: state["key"])
    for a, b in zip(states, states[1:]):
        if a["key"] == b["key"]:
            raise EvidenceError(f"two {vendor} states share created_at and id {a['id']}")
    return states


RESOLVED_LINE = "Review thread resolved."


def _is_wrapper_candidate(review: Any, head_sha: str) -> bool:
    return (isinstance(review, dict) and _login(review) in CODERABBIT and review.get("commit_id") == head_sha
            and str(review.get("state") or "").upper() == "COMMENTED" and review.get("body") == "")


_FOOTER_RE = re.compile(r"<sub>(?:(?!</sub>).)*</sub>|<!--(?:(?!-->).)*-->")


def _states_resolution(body: Any) -> bool:
    """True when ``RESOLVED_LINE`` is the last line before CodeRabbit's one-line footers, stands after
    a blank line (no lazy quote continuation), outside every code fence, with no quoting element or
    comment left open before it."""
    if not isinstance(body, str):
        return False
    lines = [line.rstrip(" \t") for line in _LINE_BREAK_RE.split(body)]
    while lines and (not lines[-1] or _FOOTER_RE.fullmatch(lines[-1])):
        lines.pop()
    if not lines or lines[-1] != RESOLVED_LINE or (len(lines) > 1 and lines[-2]):
        return False
    fence, prose = None, []
    for line in lines[:-1]:
        m = FENCE_RE.match(line)
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line.strip(" \t").strip(fence[0]):
                fence = None
        elif m:
            fence = m.group(1)
        else:
            prose.append(_CODE_SPAN_RE.sub("", line))
    text = "\n".join(prose).lower()
    return (fence is None and text.count("<!--") == text.count("-->")
            and all(len(re.findall(rf"<{tag}(?![\w-])", text)) == text.count(f"</{tag}>")
                    for tag in ("blockquote", "details", "pre", "code")))


def _thread_nodes_read_in_full(thread: Any) -> list[dict] | None:
    comments = thread.get("comments") if isinstance(thread, dict) else None
    nodes = comments.get("nodes") if isinstance(comments, dict) else None
    if not isinstance(nodes, list) or not nodes or comments.get("totalCount") != len(nodes):
        return None
    return nodes if all(isinstance(node, dict) for node in nodes) else None


def _thread_settles(thread: Any, root: int, reply: int) -> bool:
    """True when this fully read thread holds both comments, CodeRabbit itself resolved it, and its
    last comment is CodeRabbit's statement that it did: a later dispute takes that place."""
    if not isinstance(thread, dict) or thread.get("isResolved") is not True:
        return False
    nodes = _thread_nodes_read_in_full(thread)
    if nodes is None:
        return False
    ids = [node.get("databaseId") for node in nodes]
    last = nodes[-1]
    return (root in ids and reply in ids
            and _login({"user": thread.get("resolvedBy")}) in CODERABBIT
            and _login({"user": last.get("author")}) in CODERABBIT
            and _states_resolution(last.get("body")))


def _reply_wrapper(review: dict[str, Any], head_sha: str, review_comments: Any, threads: Any) -> bool:
    """R34: an empty COMMENTED CodeRabbit review of the head that is only replies, each in a thread
    CodeRabbit resolved.  Anything missing or unreadable is False, which keeps the HOLD."""
    if not _is_wrapper_candidate(review, head_sha):
        return False
    if not isinstance(review_comments, list) or not isinstance(threads, list):
        return False
    inline = [c for c in review_comments
              if isinstance(c, dict) and c.get("pull_request_review_id") == review.get("id")]
    # The REST listing is paged and can skip a comment that moved between pages: the threads, read in
    # one query, must name exactly the same comments for this review.
    listed = [_thread_nodes_read_in_full(thread) for thread in threads]
    if any(nodes is None for nodes in listed):
        return False
    in_threads = {node.get("databaseId") for nodes in listed for node in nodes
                  if (node.get("pullRequestReview") or {}).get("databaseId") == review.get("id")}
    if in_threads != {comment.get("id") for comment in inline}:
        return False
    for comment in inline:
        root, reply = comment.get("in_reply_to_id"), comment.get("id")
        if _login(comment) not in CODERABBIT or not isinstance(root, int) or not isinstance(reply, int):
            return False
        if not any(_thread_settles(thread, root, reply) for thread in threads):
            return False
    return bool(inline)


def coderabbit_events(reviews: list[dict], head_sha: str, review_comments: Any = None,
                      threads: Any = None) -> list[dict]:
    """CodeRabbit's REST reviews of the head, oldest first by (submitted_at, id).

    Raises EvidenceError for one that cannot be ordered, and for one that is not APPROVED and has no
    usable ``commit_id`` (G4): it may be about the head.  An approval that cannot be placed is ignored,
    and a review of another valid SHA is irrelevant.  ``clear`` is APPROVED, CodeRabbit's
    unambiguous no-actionable-findings result; COMMENTED is not enough.  A reply wrapper (R34) is
    left out altogether, so it neither clears nor disputes."""
    events = []
    for review in reviews or []:
        if not isinstance(review, dict) or _login(review) not in CODERABBIT:
            continue
        verdict = str(review.get("state") or "").upper()
        commit_id = review.get("commit_id")
        if not isinstance(commit_id, str) or not SHA_RE.fullmatch(commit_id):
            if verdict == "APPROVED":
                continue
            raise EvidenceError(f"CodeRabbit review {review.get('id')!r} is not an approval and has no usable commit_id")
        if commit_id != head_sha:
            continue
        order = _order(review, "submitted_at")
        if order is None:
            raise EvidenceError(f"CodeRabbit review {review.get('id')!r} lacks a usable submitted_at or integer id")
        if _reply_wrapper(review, head_sha, review_comments, threads):
            continue
        events.append({"source": "coderabbit", "key": order, "id": review["id"], "state": verdict,
                       "clear": verdict == "APPROVED", "malformed": False, "done": True})
    events.sort(key=lambda event: event["key"])
    for a, b in zip(events, events[1:]):
        if a["key"] == b["key"]:
            raise EvidenceError(f"two CodeRabbit reviews share submitted_at and id {a['id']}")
    return events


class Evidence:
    """What both gates read: every head state per vendor (``history``) and the newest one (``states``),
    CodeRabbit's newest review of the head, whether its approval may cover commits, and any conflict."""

    def __init__(self, *, error: str | None = None, states: dict | None = None, rabbit: dict | None = None,
                 conflict: str | None = None, conflict_pending: bool = False, history: dict | None = None,
                 rabbit_may_cover: bool = False) -> None:
        self.error, self.conflict, self.conflict_pending = error, conflict, conflict_pending
        self.states = states or {v: None for v in VENDORS}
        self.history = history or {v: [s] if s else [] for v, s in self.states.items()}
        self.rabbit, self.rabbit_may_cover = rabbit, rabbit_may_cover

    def malformed_vendor(self, vendor: str) -> bool:
        """Any malformed state of ``vendor`` on the head, not only the newest (R1): a later clear state
        never erases it; editing or deleting the comment does."""
        return any(state["malformed"] for state in self.history.get(vendor, []))

    @property
    def malformed(self) -> bool:
        return any(self.malformed_vendor(v) for v in VENDORS)

    @property
    def clear(self) -> set[str]:
        return {v for v, state in self.states.items() if state and state["clear"]}

    @property
    def rabbit_clear(self) -> bool:
        return bool(self.rabbit and self.rabbit["clear"])

    def rabbit_covers(self, authors: set[str]) -> bool:
        """CodeRabbit's approval covers a commit only on a codex/ branch (``rabbit_may_cover``) and only
        while no vendor other than the commit's own has a newest head state that is not clear (findings,
        null, unknown, malformed or still running)."""
        unclear = {v for v, state in self.states.items() if state and not state["clear"]}
        return self.rabbit_may_cover and self.rabbit_clear and not (unclear - authors)


def review_evidence(comments: list[dict], reviews: list[dict] | None, head_sha: str, branch: str,
                    accounts: dict[str, set[str]], review_comments: Any = None, threads: Any = None) -> Evidence:
    """Parse and order every review of the head with ruling (a)-(d) of #842, for both gates.

    (d) A vendor state or CodeRabbit review of the head that is the newest of its source, is not
    clear, and is not older than some clear review is a conflict: the head is not covered.
    CodeRabbit is read on every branch, so its adverse reviews hold anywhere (R2); its approval
    covers commits only on a codex/ branch (``Evidence.rabbit_covers``)."""
    try:
        per_vendor = {v: head_states(comments, v, accounts[v], head_sha) for v in VENDORS}
        rabbit = coderabbit_events(reviews, head_sha, review_comments, threads)
    except EvidenceError as exc:
        return Evidence(error=str(exc))
    sources = {**per_vendor, "coderabbit": rabbit}
    everything = [event for events in sources.values() for event in events]
    conflicts = []
    for source, events in sources.items():
        latest = events[-1] if events else None
        if not latest or latest["clear"]:
            continue
        for other in everything:
            older = (other["key"] < latest["key"]) if other["source"] == source else \
                (other["key"][0] <= latest["key"][0])
            if other["clear"] and older:
                conflicts.append(latest)
                break
    conflict = None
    if conflicts:
        conflict = "conflicting review: " + ", ".join(
            sorted(f"{event['source']} is newer than a clear review and not clear" for event in conflicts))
    pending = bool(conflicts) and all(e["source"] != "coderabbit" and e["done"] is False and not e["malformed"]
                                      for e in conflicts)
    return Evidence(states={v: (per_vendor[v][-1] if per_vendor[v] else None) for v in VENDORS},
                    history=per_vendor, rabbit=rabbit[-1] if rabbit else None, conflict=conflict,
                    conflict_pending=pending, rabbit_may_cover=branch.startswith("codex/"))


def _evidence(data: dict[str, Any], head_sha: str, branch: str) -> Evidence:
    comments = data.get("issue_comments", data.get("comments", [])) or []
    return review_evidence(comments, data.get("reviews"), head_sha, branch, AUTHORS,
                           data.get("review_comments"), data.get("review_threads"))


VENDOR_HINTS = {"claude": ("claude", "anthropic"), "codex": ("codex", "chatgpt", "openai")}


def coauthor_trailers(message: str) -> list[str] | None:
    """The Co-authored-by trailer values of a commit message, exactly as Git itself parses them.

    Git decides what the trailer block is (folded and empty-first-line values, indented
    non-trailer lines, digit-leading keys, the 25% rule for blocks with Git's own trailers);
    ``--no-divider`` matches ``git log``'s ``%(trailers)`` on a stored commit, where a ``---``
    line is message text, not a patch divider.  Co-authored-by lines quoted in the body are not
    trailers and never count.  Git runs with no repository and no system, global or ``-c``
    configuration, so local ``trailer.*`` settings cannot change the answer.  Returns None when
    Git cannot be run, so the caller blocks instead of reading "no co-author"."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    try:
        result = subprocess.run(["git", "interpret-trailers", "--parse", "--no-divider"], input=message.encode("utf-8"),
                                capture_output=True, env=env,
                                cwd=os.path.abspath(os.sep), timeout=30, check=False)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None
    if result.returncode != 0:
        return None
    values = []
    try:
        parsed = result.stdout.decode("utf-8")
    except UnicodeError:
        return None
    for line in parsed.split("\n"):
        key, sep, value = line.partition(":")
        if sep and key.strip().lower() == "co-authored-by":
            values.append(value.strip())
    return values


def _hint_vendors(text: str) -> set[str]:
    text = text.lower()
    return {v for v, hints in VENDOR_HINTS.items() if any(h in text for h in hints)}


def commit_vendors(commit: dict[str, Any], default: str) -> set[str] | None:
    """The vendors that wrote one commit: its author metadata plus every Co-authored-by trailer.

    The author must carry a name AND an email (strings).  An author with a present identity but
    no vendor signal counts as ``default``, the vendor the branch implies; there is no fallback for
    missing metadata.  The associated account (``commit.author``) may be null, but an account object
    that is present must carry a string login (R6).  Trailers can add vendors but cannot replace the author. Co-authors
    come from Git's own trailer parse (``coauthor_trailers``).
    Returns None when the commit lacks the metadata needed to tell, or when Git cannot parse it."""
    if not isinstance(commit, dict) or not isinstance(commit.get("sha"), str) or not commit["sha"]:
        return None
    inner = commit.get("commit")
    if not isinstance(inner, dict) or not isinstance(inner.get("message"), str):
        return None
    author = inner.get("author")
    if not isinstance(author, dict):
        return None
    name, email = author.get("name"), author.get("email")
    if not (isinstance(name, str) and name.strip() and isinstance(email, str) and email.strip()):
        return None
    account = commit.get("author")
    if account is None:
        login = ""
    elif isinstance(account, dict):
        login = account.get("login")
        if not isinstance(login, str):
            return None
    else:
        return None
    found = _hint_vendors(f"{name} {email} {login}")
    if not found:
        found = {default}
    coauthors = coauthor_trailers(inner["message"])
    if coauthors is None:
        return None
    for value in coauthors:
        found |= _hint_vendors(value)
    return found


def commit_inventory(pr: dict[str, Any], commits: Any, head_sha: str, branch: str) -> tuple[list[set[str]] | None, str]:
    """(vendors of each commit, "") for a complete, consistent stack; else (None, why it is not).

    The PR commit count must be an integer equal to len(commits), every SHA 40 lowercase hex (R6) and
    unique, the tip the head."""
    if not isinstance(commits, list) or not commits:
        return None, "pull request commit list is missing or empty"
    expected = pr.get("commits")
    if isinstance(expected, bool) or not isinstance(expected, int):
        return None, "pull request commit count is missing or not an integer"
    if expected != len(commits):
        return None, f"fetched {len(commits)} of {expected} pull request commits"
    shas = [c.get("sha") if isinstance(c, dict) else None for c in commits]
    if any(not isinstance(sha, str) or not sha for sha in shas):
        return None, "commit metadata is incomplete"
    if any(not SHA_RE.fullmatch(sha) for sha in shas):
        return None, "a fetched commit SHA is not a full lowercase commit SHA"
    if len(set(shas)) != len(shas):
        return None, "fetched commits repeat a SHA"
    if shas[-1] != head_sha:
        return None, "fetched commits do not end at the head SHA"
    default = "codex" if branch.startswith("codex/") else "claude"
    authors = [commit_vendors(c, default) for c in commits]
    if any(a is None for a in authors):
        return None, "commit metadata is incomplete"
    return authors, ""


def _reviews_a_commit(data: dict[str, Any], vendor: str, branch: str) -> bool:
    """True when some commit is by a vendor other than ``vendor`` (or metadata is unusable)."""
    default = "codex" if branch.startswith("codex/") else "claude"
    for commit in data.get("commits") or []:
        authors = commit_vendors(commit, default)
        if authors is None or vendor not in authors or len(authors) > 1:
            return True
    return not data.get("commits")


def _coverage(data: dict[str, Any], head_sha: str, branch: str) -> tuple[str, str] | None:
    """None when every commit of the stack has a clean different-vendor review at or after it;
    ("MERGE", reason) when some commit is covered only by CodeRabbit's approval of the head (which
    counts solely for commits authored by the branch default vendor alone); otherwise (HOLD, reason).
    A clean review of the head postdates every earlier commit, so it covers a commit exactly when its
    vendor is not that commit's vendor."""
    authors_by_commit, why = commit_inventory(_pr(data), data.get("commits"), head_sha, branch)
    if authors_by_commit is None:
        return "HOLD", why
    default = "codex" if branch.startswith("codex/") else "claude"
    ev = _evidence(data, head_sha, branch)
    if ev.error:
        return "HOLD", f"review evidence is unusable: {ev.error}"
    if ev.malformed:
        return "HOLD", "malformed review state for the current head"
    if ev.conflict:
        return "HOLD", ev.conflict
    clear = ev.clear
    by_rabbit = by_review = False
    for commit, authors in zip(data["commits"], authors_by_commit):
        if clear - authors:
            by_review = True
            continue
        if authors == {default} and ev.rabbit_covers(authors):
            by_rabbit = True
            continue
        who = "/".join(sorted(authors))
        return "HOLD", f"commit {str(commit['sha'])[:7]} by {who} lacks a clear different-vendor review of the head"
    if by_rabbit and by_review:
        return "MERGE", (f"CodeRabbit approved the head for the {default}-only commits; every other commit "
                         "has a clear different-vendor review")
    if by_rabbit:
        return "MERGE", f"CodeRabbit approved the head and every commit is {default}-only"
    return None


def decide(data: dict[str, Any]) -> tuple[str, str]:
    """Return (MERGE|HOLD, a stable human-readable reason)."""
    pr = _pr(data)
    head_sha, branch = _head(pr)
    if (problem := head_problem(head_sha, branch)):
        return "HOLD", problem
    if pr.get("draft") is True:
        return "HOLD", "pull request is a draft"
    if (blocked := marked(pr)):
        return "HOLD", f"pull request is marked {blocked}"

    covered = _coverage(data, head_sha, branch)
    if covered:
        return covered
    return "MERGE", "every commit has a clear different-vendor review of the head with no unresolved findings"


STATUS_CONTEXT = "cross-vendor-review"


def status(data: dict[str, Any]) -> dict[str, str]:
    """The commit status for the head: success (merge), pending (a review is awaited), failure (findings
    are unresolved, or the pull request is marked or has no usable head).  Never approves or merges."""
    verdict, reason = decide(data)
    pr = _pr(data)
    head_sha, branch = _head(pr)
    if verdict == "MERGE":
        state = "success"
    elif head_problem(head_sha, branch) or reason.startswith(FAIL_PREFIXES):
        state = "failure"
        if reason.startswith("conflicting review") and _evidence(data, head_sha, branch).conflict_pending:
            state = "pending"
    elif pr.get("draft") is True:
        state = "pending"
    else:
        ev = _evidence(data, head_sha, branch)
        rabbit_bad = bool(ev.rabbit) and ev.rabbit["state"] == "CHANGES_REQUESTED"
        bad = False
        for vendor in VENDORS:
            latest = ev.states[vendor]
            # A same-vendor finding never blocks: only reviewers who could clear a commit count.
            if latest and latest["done"] and not latest["clear"] and _reviews_a_commit(data, vendor, branch):
                bad = True
        if bad or rabbit_bad:
            state, reason = "failure", "review of the head has unresolved findings"
        else:
            state = "pending"
    return {"sha": head_sha if isinstance(head_sha, str) else "", "context": STATUS_CONTEXT, "state": state,
            "description": f"{verdict}: {reason}"[:140], "verdict": verdict}


def _gh(endpoint: str) -> Any:
    proc = subprocess.run(["gh", "api", endpoint], check=False, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip() or f"gh api {endpoint} failed")
    return json.loads(proc.stdout)


def _gh_pages(endpoint: str) -> list[Any]:
    """Every page of a list endpoint: per_page=100&page=N until a page comes back short."""
    out: list[Any] = []
    page = 1
    while True:
        chunk = _gh(f"{endpoint}?per_page=100&page={page}")
        out.extend(chunk)
        if len(chunk) < 100:
            return out
        page += 1


THREADS_QUERY = """query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name){
pullRequest(number:$number){reviewThreads(first:100){pageInfo{hasNextPage} nodes{isResolved resolvedBy{login}
comments(first:100){totalCount nodes{databaseId body author{login} pullRequestReview{databaseId}}}}}}}}"""


def thread_nodes(response: Any) -> list[dict]:
    """The review threads of a ``THREADS_QUERY`` response; ValueError when it is not the whole list."""
    try:
        if response.get("errors"):
            raise ValueError("review thread query returned errors")
        found = response["data"]["repository"]["pullRequest"]["reviewThreads"]
        if found["pageInfo"]["hasNextPage"] is not False or not isinstance(found["nodes"], list):
            raise ValueError("review threads are incomplete")
        return found["nodes"]
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("review thread response is unreadable") from exc


def wrapper_evidence(reviews: list[dict], head_sha: str, read_comments, read_threads) -> tuple[Any, Any]:
    """(inline review comments, threads), read only when some review could be a reply wrapper.
    A failed read gives (None, None): the gate then holds as before and a sweep goes on."""
    if not any(_is_wrapper_candidate(review, head_sha) for review in reviews or []):
        return None, None
    try:
        return read_comments(), thread_nodes(read_threads())
    except (OSError, ValueError, RuntimeError, http.client.HTTPException) as exc:
        print(f"review thread evidence is unavailable: {exc}", file=sys.stderr)
        return None, None


def _gh_graphql(query: str, variables: dict[str, Any]) -> Any:
    """``gh`` fills the ``{owner}`` and ``{repo}`` placeholders in ``-F`` fields."""
    args = ["gh", "api", "graphql", "-f", f"query={query}"]
    for key, value in variables.items():
        args += ["-F", f"{key}={value}"]
    proc = subprocess.run(args, check=False, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip() or "gh api graphql failed")
    return json.loads(proc.stdout)


def fetch(number: int) -> dict[str, Any]:
    """Fetch a PR and its review inputs."""
    pr = _gh(f"repos/{{owner}}/{{repo}}/pulls/{number}")
    comments = _gh_pages(f"repos/{{owner}}/{{repo}}/issues/{number}/comments")
    reviews = _gh_pages(f"repos/{{owner}}/{{repo}}/pulls/{number}/reviews")
    commits = _gh_pages(f"repos/{{owner}}/{{repo}}/pulls/{number}/commits")
    head_sha, _ = _head(pr)
    review_comments, threads = wrapper_evidence(
        reviews, head_sha, lambda: _gh_pages(f"repos/{{owner}}/{{repo}}/pulls/{number}/comments"),
        lambda: _gh_graphql(THREADS_QUERY, {"owner": "{owner}", "name": "{repo}", "number": number}))
    return {"pull_request": pr, "issue_comments": comments, "reviews": reviews, "commits": commits,
            "review_comments": review_comments, "review_threads": threads}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("json_file", nargs="?", type=Path)
    parser.add_argument("--fetch", type=int, metavar="N")
    parser.add_argument("--status-json", action="store_true",
                        help="print the commit status (sha, context, state, description) as JSON; exit 0 unless input fails")
    args = parser.parse_args(argv)
    if (args.json_file is None) == (args.fetch is None):
        parser.error("provide exactly one of PR.json or --fetch N")
    try:
        data = fetch(args.fetch) if args.fetch is not None else json.loads(args.json_file.read_text(encoding="utf-8"))
        verdict, reason = decide(data)
        if args.status_json:
            print(json.dumps(status(data), sort_keys=True))
            return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"HOLD: input error: {exc}")
        return 2
    print(f"{verdict}: {reason}")
    return 0 if verdict == "MERGE" else 1


if __name__ == "__main__":
    sys.exit(main())
