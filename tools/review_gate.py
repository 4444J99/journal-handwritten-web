#!/usr/bin/env python3
"""Decide MERGE or HOLD from saved pull-request review data (#587).

    python3 tools/review_gate.py PR.json
    python3 tools/review_gate.py --fetch N
    python3 tools/review_gate.py --fetch N --status-json   # the `cross-vendor-review` commit status

The input contains the pull request (head SHA and branch, draft flag, title and
labels), issue comments, and reviews.  --fetch obtains those three records with
REST-only ``gh api`` calls.  This tool is read-only and never merges a pull
request.  It does not inspect or print repository content.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

# The marker sits on a line of its own, bare or inside an HTML comment, anywhere in a longer body.
# A quoted line (starting with ">") never matches.
STATE_RE = re.compile(
    r"^[ \t]*(?:<!--[ \t]*)?(codex|claude)-review-state:v1[ \t]+(\{[^\r\n]*?\})[ \t]*(?:-->)?[ \t]*$",
    re.MULTILINE)
BLOCKING = {"do-not-merge", "diagnostic", "wip"}
# Who may post a review state: Codex's bot; Claude's reviewer runs under the owner's account.
# Known limit: Codex Cloud opens its PRs under that same account, so for a codex/ branch a
# Claude marker is only as trustworthy as the account; a dedicated reviewer account would fix it.
AUTHORS = {"codex": {"chatgpt-codex-connector[bot]", "chatgpt-codex-connector"},
           "claude": {"4444j99", "claude[bot]"}}
# A title marks the pull request only as a prefix (WIP: ..., [diagnostic] ...) or in brackets.
# A bare leading word ("Diagnostic page for X") is not a marker; it needs a colon or dash, or brackets.
TITLE_MARK_RE = re.compile(r"^\s*(do-not-merge|diagnostic|wip)\s*[:\-–—]|[\[(](do-not-merge|diagnostic|wip)[\])]", re.I)
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
CODERABBIT = {"coderabbitai", "coderabbitai[bot]", "coderabbit[bot]"}


def _outside_fences(body: str) -> str:
    """The body without closed fenced code blocks, so a quoted marker inside a fence never counts.

    A fence that never closes hides nothing: Markdown can end it at a container boundary (a list
    ending), so its lines stay visible and a real verdict after it cannot disappear."""
    kept, held, fence = [], [], None
    for line in body.replace("\r\n", "\n").split("\n"):
        m = FENCE_RE.match(line)
        if fence is None:
            # A backtick fence's info string cannot contain a backtick: ```code``` is inline code.
            if m and not (m.group(1)[0] == "`" and "`" in line[m.end():]):
                fence, held = m.group(1), [line]
            else:
                kept.append(line)
        else:
            held.append(line)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line.strip().strip(fence[0]):
                fence, held = None, []
    return "\n".join(kept + held)


def _pr(data: dict[str, Any]) -> dict[str, Any]:
    return data.get("pull_request") or data.get("pr") or data


def _head(pr: dict[str, Any]) -> tuple[str, str]:
    head = pr.get("head") or {}
    return (pr.get("head_sha") or head.get("sha") or "",
            pr.get("branch") or pr.get("head_branch") or head.get("ref") or "")


def _labels(pr: dict[str, Any]) -> set[str]:
    out = set()
    for label in pr.get("labels") or []:
        value = label.get("name", "") if isinstance(label, dict) else label
        out.add(str(value).strip().lower())
    return out


def _login(item: dict[str, Any]) -> str:
    user = item.get("user") or {}
    return str(user.get("login") if isinstance(user, dict) else user).lower()


def _stamp(item: dict[str, Any]) -> str:
    return str(item.get("updated_at") or item.get("created_at") or item.get("submitted_at") or "")


def _latest(items: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The newest item by timestamp; list order breaks ties (and orders items without one)."""
    best = None
    for item in items:
        if best is None or _stamp(item) >= _stamp(best):
            best = item
    return best


def head_states(comments: list[dict], vendor: str, accounts: set[str], head_sha: str) -> list[dict]:
    """Parse head-specific verdicts in creation order for both review tools.

    A malformed state associated with the head (or without an identifiable SHA)
    must supersede an older verdict. A properly identified stale state is irrelevant.
    """
    states = []
    for comment in comments:
        if _login(comment) not in accounts:
            continue
        for match in STATE_RE.finditer(_outside_fences(str(comment.get("body") or ""))):
            if match.group(1) != vendor:
                continue
            try:
                payload = json.loads(match.group(2))
            except (json.JSONDecodeError, TypeError):
                payload = {}
            review = payload.get("code_review") if vendor == "codex" else payload
            outer = payload.get("commit_sha")
            inner = review.get("commit_sha") if isinstance(review, dict) else None
            shas = {sha for sha in (outer, inner) if isinstance(sha, str) and sha}
            if shas and head_sha not in shas:
                continue
            malformed = (not isinstance(review, dict) or inner != head_sha
                         or ("commit_sha" in payload and outer != head_sha))
            done = not malformed and (vendor != "codex" or review.get("status") == "completed")
            unresolved = review.get("has_unresolved_findings") if isinstance(review, dict) else None
            clear = done and (unresolved is False or unresolved == "false")
            states.append({"created_at": comment.get("created_at") or "",
                           "id": comment.get("id") or 0, "payload": payload,
                           "done": done, "clear": clear, "malformed": malformed})
    return sorted(states, key=lambda state: (state["created_at"], state["id"]))


def _head_state(data: dict[str, Any], vendor: str, head_sha: str) -> dict[str, Any] | None:
    comments = data.get("issue_comments", data.get("comments", [])) or []
    states = head_states(comments, vendor, AUTHORS[vendor], head_sha)
    return states[-1] if states else None


def _coderabbit_clear(data: dict[str, Any], head_sha: str) -> bool:
    mine = [r for r in data.get("reviews", []) or []
            if _login(r) in CODERABBIT and r.get("commit_id") == head_sha]
    latest = _latest(mine)
    # A REST review has no finding collection.  APPROVED is CodeRabbit's
    # unambiguous no-actionable-findings result; COMMENTED is not enough.
    return bool(latest and str(latest.get("state") or "").upper() == "APPROVED")


VENDORS = ("claude", "codex")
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

    An author without a vendor signal counts as ``default``, the vendor the branch implies;
    trailers can add vendors but cannot replace that author. Co-authors come from Git's own
    trailer parse (``coauthor_trailers``).
    Returns None when the commit lacks the metadata needed to tell, or when Git cannot parse it."""
    if not isinstance(commit, dict) or not commit.get("sha"):
        return None
    inner = commit.get("commit")
    if not isinstance(inner, dict) or not isinstance(inner.get("message"), str):
        return None
    author = inner.get("author")
    if not isinstance(author, dict) or not (author.get("name") or author.get("email")):
        return None
    login = (commit.get("author") or {}).get("login") if isinstance(commit.get("author"), dict) else ""
    found = _hint_vendors(f"{author.get('name') or ''} {author.get('email') or ''} {login or ''}")
    if not found:
        found = {default}
    coauthors = coauthor_trailers(inner["message"])
    if coauthors is None:
        return None
    for value in coauthors:
        found |= _hint_vendors(value)
    return found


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
    commits = data.get("commits")
    pr = _pr(data)
    if not isinstance(commits, list) or not commits:
        return "HOLD", "pull request commit list is missing or empty"
    expected = pr.get("commits")
    if isinstance(expected, int) and expected != len(commits):
        return "HOLD", f"fetched {len(commits)} of {expected} pull request commits"
    if not isinstance(commits[-1], dict) or commits[-1].get("sha") != head_sha:
        return "HOLD", "fetched commits do not end at the head SHA"
    default = "codex" if branch.startswith("codex/") else "claude"
    states = {v: _head_state(data, v, head_sha) for v in VENDORS}
    if any(state and state["malformed"] for state in states.values()):
        return "HOLD", "malformed review state for the current head"
    clear = {v for v, state in states.items() if state and state["clear"]}
    rabbit = branch.startswith("codex/") and _coderabbit_clear(data, head_sha)
    by_rabbit = by_review = False
    for commit in commits:
        authors = commit_vendors(commit, default)
        if authors is None:
            return "HOLD", "commit metadata is incomplete"
        if clear - authors:
            by_review = True
            continue
        if rabbit and authors == {default}:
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
    if not head_sha or not branch:
        return "HOLD", "pull request head SHA or branch is missing"
    if pr.get("draft") is True:
        return "HOLD", "pull request is a draft"
    title = str(pr.get("title") or "").strip()
    labels = _labels(pr)
    marked = TITLE_MARK_RE.search(title)
    blocked = sorted((BLOCKING & labels) | ({(marked.group(1) or marked.group(2)).lower()} if marked else set()))
    if blocked:
        return "HOLD", f"pull request is marked {blocked[0]}"

    covered = _coverage(data, head_sha, branch)
    if covered:
        return covered
    return "MERGE", "every commit has a clear different-vendor review of the head with no unresolved findings"


STATUS_CONTEXT = "cross-vendor-review"


def _coderabbit_latest(data: dict[str, Any], head_sha: str) -> dict[str, Any] | None:
    mine = [r for r in data.get("reviews", []) or []
            if _login(r) in CODERABBIT and r.get("commit_id") == head_sha]
    return _latest(mine)


def status(data: dict[str, Any]) -> dict[str, str]:
    """The commit status for the head: success (merge), pending (a review is awaited), failure (findings
    are unresolved, or the pull request is marked or has no usable head).  Never approves or merges."""
    verdict, reason = decide(data)
    pr = _pr(data)
    head_sha, branch = _head(pr)
    if verdict == "MERGE":
        state = "success"
    elif not head_sha or not branch or reason.startswith(("pull request is marked", "malformed review state")):
        state = "failure"
    elif pr.get("draft") is True:
        state = "pending"
    else:
        rabbit = _coderabbit_latest(data, head_sha) if branch.startswith("codex/") else None
        rabbit_bad = bool(rabbit) and str(rabbit.get("state") or "").upper() == "CHANGES_REQUESTED"
        bad = False
        for vendor in VENDORS:
            latest = _head_state(data, vendor, head_sha)
            # A same-vendor finding never blocks: only reviewers who could clear a commit count.
            if latest and latest["done"] and not latest["clear"] and _reviews_a_commit(data, vendor, branch):
                bad = True
        if bad or rabbit_bad:
            state, reason = "failure", "review of the head has unresolved findings"
        else:
            state = "pending"
    return {"sha": head_sha, "context": STATUS_CONTEXT, "state": state,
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


def fetch(number: int) -> dict[str, Any]:
    """Fetch a PR and its review inputs using GitHub REST endpoints only."""
    pr = _gh(f"repos/{{owner}}/{{repo}}/pulls/{number}")
    comments = _gh_pages(f"repos/{{owner}}/{{repo}}/issues/{number}/comments")
    reviews = _gh_pages(f"repos/{{owner}}/{{repo}}/pulls/{number}/reviews")
    commits = _gh_pages(f"repos/{{owner}}/{{repo}}/pulls/{number}/commits")
    return {"pull_request": pr, "issue_comments": comments, "reviews": reviews, "commits": commits}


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
