#!/usr/bin/env python3
"""Report every open pull request and its blockers through GitHub REST (JHW #591).

    python3 tools/pr_blockers.py [--repo OWNER/REPO] [--now ISO_TIME] [--fixture FILE]

The live command uses only GitHub REST endpoints and prints deterministic Markdown. ``--fixture``
reads a saved JSON object whose keys are REST paths, allowing the report to be reproduced offline.
The review gate reads the state markers reviewers post as issue comments and, for ``codex/``
branches, CodeRabbit's REST reviews, and every pull-request commit (matching the merge gate in
``tools/review_gate.py``): each commit needs a clear review of the head from a vendor other than
its own (Claude: ``claude-review-state:v1`` from the owner or ``claude[bot]``; Codex: a completed,
clear ``codex-review-state:v1`` from ``chatgpt-codex-connector[bot]``), so a mixed stack needs both;
on a ``codex/`` branch a latest ``APPROVED`` CodeRabbit review of the head also satisfies it. The
newest state per vendor wins. Draft, WIP-labelled/titled, non-clean merge state and unsuccessful
completed check runs are reported independently.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_gate import VENDORS, _outside_fences, commit_vendors  # noqa: E402


def parse_time(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(dt.timezone.utc)


class Client:
    def __init__(self, fixture: dict | None = None) -> None:
        self.fixture = fixture

    def get(self, path: str):
        if self.fixture is not None:
            if path not in self.fixture:
                raise ValueError(f"fixture has no response for {path}")
            return self.fixture[path]
        req = urllib.request.Request("https://api.github.com/" + path, headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {os.environ.get('GITHUB_TOKEN') or os.environ.get('GH_TOKEN', '')}",
            "User-Agent": "versforms-pr-blockers/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)

    def pages(self, path: str) -> list:
        """All pages of a list endpoint, with per_page=100&page=N until a short page."""
        out: list = []
        page = 1
        while True:
            separator = "&" if "?" in path else "?"
            chunk = self.get(f"{path}{separator}per_page=100&page={page}")
            out += chunk
            if len(chunk) < 100:
                return out
            page += 1

    def object_pages(self, path: str, key: str) -> list:
        """All pages of a collection nested under ``key`` in an object response."""
        out: list = []
        page = 1
        while True:
            separator = "&" if "?" in path else "?"
            chunk = self.get(f"{path}{separator}per_page=100&page={page}").get(key, [])
            out += chunk
            if len(chunk) < 100:
                return out
            page += 1


CODEX_BOT = "chatgpt-codex-connector[bot]"
CLAUDE_ACCOUNTS = {"claude[bot]"}
STATE_LINE = re.compile(r"^\s*(?:<!--\s*)?(codex|claude)-review-state:v1\s+(\{.*?\})\s*(?:-->)?\s*$")


def states(comments: list[dict], vendor: str, accounts: set[str], head: str) -> list[dict]:
    """State markers for ``head`` posted by ``accounts``; quoted lines never count."""
    found = []
    for comment in comments:
        if (comment.get("user") or {}).get("login", "").lower() not in accounts:
            continue
        for line in _outside_fences(str(comment.get("body") or "")).splitlines():
            m = STATE_LINE.match(line)
            if not m or m.group(1) != vendor:
                continue
            try:
                payload = json.loads(m.group(2))
            except json.JSONDecodeError:
                continue
            if not isinstance(payload, dict):
                continue
            nested = payload.get("code_review")
            sha = payload.get("commit_sha") or (nested.get("commit_sha") if isinstance(nested, dict) else None)
            if sha == head:
                found.append({"at": comment.get("created_at") or "",
                              "id": comment.get("id", 0), "payload": payload})
    return sorted(found, key=lambda x: (x["at"], x["id"]))


def _vendor_result(vendor: str, comments: list[dict], owner: str, head: str) -> tuple[bool, str, bool]:
    """(clear, reason, found) for the newest state this vendor posted for the head."""
    if vendor == "claude":
        accounts, name = CLAUDE_ACCOUNTS | ({owner.lower()} if owner else set()), "Claude"
    else:
        accounts, name = {CODEX_BOT}, "Codex"
    found = states(comments, vendor, accounts, head)
    if not found:
        return False, f"no {name} review state for the current head", False
    payload = found[-1]["payload"]
    review = payload.get("code_review")
    if vendor == "codex" and not isinstance(review, dict):
        return False, "Codex review state for the current head is malformed", True
    if vendor == "codex" and review.get("status") != "completed":
        return False, "Codex review of the current head is not completed", True
    unresolved = review.get("has_unresolved_findings") if vendor == "codex" \
        else payload.get("has_unresolved_findings")
    # Both vendors have emitted JSON booleans and the strings "true"/"false".
    # Normalize only those explicit values; absent and unfamiliar values remain blocking.
    if unresolved is False or unresolved == "false":
        return True, f"{name} review state on the current head is clear", True
    if unresolved is not True and unresolved != "true":
        return False, f"{name} review of the current head has unknown findings state", True
    return False, f"{name} review of the current head has unresolved findings", True


def review_gate(
    pr: dict,
    comments: list[dict],
    owner: str = "",
    reviews: list[dict] | None = None,
    commits: list[dict] | None = None,
) -> tuple[bool, str]:
    """Same rules as the merge gate (``tools/review_gate.py``).

    Every commit of the pull request (``commits``, the fetched ``pulls/N/commits`` list) must be
    covered by a clear review of the head from a vendor other than the commit's own vendor, read
    from author metadata and Co-authored-by trailers (``review_gate.commit_vendors``). A mixed
    Claude/Codex stack therefore needs both vendors' clear states. On ``codex/`` branches a latest
    ``APPROVED`` CodeRabbit review of the head also covers a commit, but only one authored by Codex
    alone (the branch default vendor); a Claude-only or mixed Claude/Codex commit still needs a
    different-vendor review. A missing, empty or short commit list, a tip that is not the head, or
    incomplete commit metadata blocks.
    """
    head, branch = pr["head"]["sha"], pr["head"]["ref"]
    is_codex_branch = branch.startswith("codex/")
    default = "codex" if is_codex_branch else "claude"
    if not isinstance(commits, list) or not commits:
        return False, "pull request commit list is missing or empty"
    expected = pr.get("commits")
    if isinstance(expected, int) and expected != len(commits):
        return False, f"fetched {len(commits)} of {expected} pull request commits"
    if not isinstance(commits[-1], dict) or commits[-1].get("sha") != head:
        return False, "fetched commits do not end at the head SHA"
    authors = [commit_vendors(c, default) for c in commits]
    if any(a is None for a in authors):
        return False, "commit metadata is incomplete"
    results = {v: _vendor_result(v, comments, owner, head) for v in VENDORS}
    clear = {v for v in VENDORS if results[v][0]}
    uncovered = [a for a in authors if not (clear - a)]
    if not uncovered:
        if len(clear) == 1:
            return True, results[next(iter(clear))][1]
        return True, "every commit has a clear different-vendor review of the current head"
    rabbit = is_codex_branch and bool(reviews) and coderabbit_status(reviews, head)[0] == "satisfied"
    if rabbit and all(a == {default} for a in uncovered):
        return True, "CodeRabbit approved the current head"
    needed = sorted({v for a in uncovered for v in VENDORS if v not in a})
    if not needed:
        return False, "a commit is authored by both vendors; no different-vendor review can clear it"
    reasons = [results[v][1] for v in needed if not results[v][0]]
    if is_codex_branch and needed == ["claude"] and not results["claude"][2]:
        reasons = ["no Claude review state or CodeRabbit approval for the current head"]
    return False, "; ".join(reasons)


CODERABBIT_ACCOUNTS = {"coderabbitai", "coderabbitai[bot]", "coderabbit[bot]"}


def coderabbit_status(reviews: list[dict], head: str) -> tuple[str, str]:
    """Describe CodeRabbit's latest REST review of this head (also satisfies the gate on ``codex/`` branches)."""
    matching = [r for r in reviews if ((r.get("user") or {}).get("login") or "").lower() in CODERABBIT_ACCOUNTS
                and r.get("commit_id") == head]
    if not matching:
        return "missing", "no CodeRabbit review for the current head"
    latest = sorted(matching, key=lambda r: (r.get("submitted_at") or r.get("created_at") or "",
                                              r.get("id") or 0))[-1]
    if str(latest.get("state") or "").upper() == "APPROVED":
        return "satisfied", "CodeRabbit approved the current head"
    return "pending", "CodeRabbit has not approved the current head"


def collect(client: Client, repo: str, now: dt.datetime) -> list[dict]:
    pulls = client.pages(f"repos/{repo}/pulls?state=open")
    rows = []
    for summary in pulls:
        number = summary["number"]
        pr = client.get(f"repos/{repo}/pulls/{number}")
        sha = pr["head"]["sha"]
        checks = client.object_pages(f"repos/{repo}/commits/{sha}/check-runs", "check_runs")
        comments = client.pages(f"repos/{repo}/issues/{number}/comments")
        reviews = client.pages(f"repos/{repo}/pulls/{number}/reviews")
        commit = client.get(f"repos/{repo}/commits/{sha}")
        statuses = client.object_pages(f"repos/{repo}/commits/{sha}/status", "statuses")
        latest_status: dict[str, str] = {}
        for st in sorted(statuses, key=lambda x: (x.get("updated_at") or "", x.get("id", 0))):
            latest_status[st["context"]] = st["state"]
        failing = sorted({c["name"] for c in checks if c.get("status") == "completed"
                          and c.get("conclusion") not in {"success", "neutral", "skipped"}}
                         | {k for k, v in latest_status.items() if v in {"failure", "error"}})
        pending = sorted({c["name"] for c in checks if c.get("status") != "completed"}
                         | {k for k, v in latest_status.items() if v == "pending"})
        commits = client.pages(f"repos/{repo}/pulls/{number}/commits")
        gate, gate_detail = review_gate(pr, comments, repo.split('/')[0], reviews, commits)
        rabbit, rabbit_detail = coderabbit_status(reviews, sha)
        labels = [x["name"] for x in pr.get("labels", [])]
        wip = bool(re.search(r"(?:^|\W)wip(?:\W|$)", pr["title"], re.I) or
                   any(x.lower() in {"wip", "do-not-merge", "do not merge", "diagnostic"} for x in labels) or
                   bool(re.search(r"(?:^|\W)(?:diagnostic|do-not-merge)(?:\W|$)", pr["title"], re.I)))
        stamp = commit["commit"].get("committer", {}).get("date") or commit["commit"]["author"]["date"]
        rows.append({"number": number, "title": pr["title"], "url": pr["html_url"],
                     "draft": bool(pr.get("draft")), "wip": wip,
                     "merge_state": pr.get("mergeable_state") or "unknown",
                     "failing_checks": failing, "pending_checks": pending,
                     "review_gate": gate, "review_detail": gate_detail,
                     "coderabbit": rabbit, "coderabbit_detail": rabbit_detail,
                     "head_age_days": max(0, (now - parse_time(stamp)).days)})
    return sorted(rows, key=lambda x: x["number"])


def render(rows: list[dict], now: dt.datetime) -> str:
    lines = ["<!-- pr-blockers-report -->", "## Open pull request blockers", "",
             f"Updated {now.strftime('%Y-%m-%d %H:%M UTC')}. Open pull requests: {len(rows)}.", ""]
    if not rows:
        return "\n".join(lines + ["No open pull requests.", ""])
    for row in rows:
        flags = [x for x, yes in (("draft", row["draft"]), ("WIP", row["wip"])) if yes] or ["none"]
        lines += [f"### [#{row['number']} — {row['title']}]({row['url']})",
                  f"- Draft/WIP: {', '.join(flags)}",
                  f"- Merge state: `{row['merge_state']}`",
                  f"- Failing checks: {', '.join(f'`{x}`' for x in row['failing_checks']) or 'none'}",
                  f"- Pending checks: {', '.join(f'`{x}`' for x in row['pending_checks']) or 'none'}",
                  f"- Review gate: {'satisfied' if row['review_gate'] else 'blocked'} — {row['review_detail']}",
                  f"- CodeRabbit: {row['coderabbit']} — {row['coderabbit_detail']}",
                  f"- Head commit age: {row['head_age_days']} day(s)", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    ap.add_argument("--now", help="fixed ISO-8601 report time")
    ap.add_argument("--fixture", help="saved REST responses as one JSON object")
    args = ap.parse_args(argv)
    if not args.repo:
        ap.error("--repo or GITHUB_REPOSITORY is required")
    try:
        now = parse_time(args.now) if args.now else dt.datetime.now(dt.timezone.utc)
        fixture = json.load(open(args.fixture, encoding="utf-8")) if args.fixture else None
        print(render(collect(Client(fixture), args.repo, now), now), end="")
        return 0
    except (OSError, ValueError, KeyError, json.JSONDecodeError, urllib.error.URLError) as exc:
        print(f"pr_blockers: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
