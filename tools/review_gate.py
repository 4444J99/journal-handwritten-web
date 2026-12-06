#!/usr/bin/env python3
"""Decide MERGE or HOLD from saved pull-request review data (#587).

    python3 tools/review_gate.py PR.json
    python3 tools/review_gate.py --fetch N

The input contains the pull request (head SHA and branch, draft flag, title and
labels), issue comments, and reviews.  --fetch obtains those three records with
REST-only ``gh api`` calls.  This tool is read-only and never merges a pull
request.  It does not inspect or print repository content.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

STATE_RE = re.compile(r"\A[ \t]*(codex|claude)-review-state:v1[ \t]+(\{[^\r\n]*\})[ \t]*\Z")
BLOCKING = {"do-not-merge", "diagnostic", "wip"}
CODERABBIT = {"coderabbitai", "coderabbitai[bot]", "coderabbit[bot]"}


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


def _state_comments(data: dict[str, Any], vendor: str, head_sha: str) -> list[dict[str, Any]]:
    valid = []
    comments = data.get("issue_comments", data.get("comments", [])) or []
    for comment in comments:
        match = STATE_RE.fullmatch(str(comment.get("body") or ""))
        if not match or match.group(1) != vendor:
            continue
        try:
            payload = json.loads(match.group(2))
        except (json.JSONDecodeError, TypeError):
            continue
        review = payload.get("code_review") if isinstance(payload, dict) else None
        if not isinstance(review, dict):
            continue
        if (review.get("status") == "completed"
                and review.get("commit_sha") == head_sha
                and review.get("has_unresolved_findings") is False):
            valid.append(comment)
    return valid


def _coderabbit_clear(data: dict[str, Any], head_sha: str) -> bool:
    for review in data.get("reviews", []) or []:
        user = review.get("user") or {}
        login = str(user.get("login") if isinstance(user, dict) else user).lower()
        if login not in CODERABBIT or review.get("commit_id") != head_sha:
            continue
        state = str(review.get("state") or "").upper()
        # A REST review has no finding collection.  APPROVED is CodeRabbit's
        # unambiguous no-actionable-findings result; COMMENTED is not enough.
        if state == "APPROVED":
            return True
    return False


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
    title_words = set(re.findall(r"[a-z]+(?:-[a-z]+)*", title.lower()))
    blocked = sorted(BLOCKING & (labels | title_words))
    if blocked:
        return "HOLD", f"pull request is marked {blocked[0]}"

    if branch.startswith("codex/"):
        if _state_comments(data, "claude", head_sha):
            return "MERGE", "Claude review is complete for the head with no unresolved findings"
        if _coderabbit_clear(data, head_sha):
            return "MERGE", "CodeRabbit approved the head with no actionable findings"
        return "HOLD", "codex/ branch lacks a clear Claude or CodeRabbit review of the head"

    if _state_comments(data, "codex", head_sha):
        return "MERGE", "Codex review is complete for the head with no unresolved findings"
    return "HOLD", "no complete Codex review of the head with no unresolved findings"


def _gh(endpoint: str) -> Any:
    proc = subprocess.run(["gh", "api", endpoint], check=False, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip() or f"gh api {endpoint} failed")
    return json.loads(proc.stdout)


def fetch(number: int) -> dict[str, Any]:
    """Fetch a PR and its review inputs using GitHub REST endpoints only."""
    pr = _gh(f"repos/{{owner}}/{{repo}}/pulls/{number}")
    comments = _gh(f"repos/{{owner}}/{{repo}}/issues/{number}/comments?per_page=100")
    reviews = _gh(f"repos/{{owner}}/{{repo}}/pulls/{number}/reviews?per_page=100")
    return {"pull_request": pr, "issue_comments": comments, "reviews": reviews}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("json_file", nargs="?", type=Path)
    parser.add_argument("--fetch", type=int, metavar="N")
    args = parser.parse_args(argv)
    if (args.json_file is None) == (args.fetch is None):
        parser.error("provide exactly one of PR.json or --fetch N")
    try:
        data = fetch(args.fetch) if args.fetch is not None else json.loads(args.json_file.read_text(encoding="utf-8"))
        verdict, reason = decide(data)
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"HOLD: input error: {exc}")
        return 2
    print(f"{verdict}: {reason}")
    return 0 if verdict == "MERGE" else 1


if __name__ == "__main__":
    sys.exit(main())
