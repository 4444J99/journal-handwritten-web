#!/usr/bin/env python3
"""Report every open pull request and its blockers through GitHub REST (JHW #591).

    python3 tools/pr_blockers.py [--repo OWNER/REPO] [--now ISO_TIME] [--fixture FILE]

The live command uses only GitHub REST endpoints and prints deterministic Markdown. ``--fixture``
reads a saved JSON object whose keys are REST paths, allowing the report to be reproduced offline.
The review gate requires a non-author approval for the current head; branches beginning ``codex/``
or ``claude/`` additionally require the opposite vendor's login. A current-head request for changes
keeps the gate closed. Draft, WIP-labelled/titled, non-clean merge state and unsuccessful completed
check runs are reported independently.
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


def opposite_vendor_ok(branch: str, login: str) -> bool:
    login = login.lower()
    if branch.startswith("codex/"):
        return "claude" in login
    if branch.startswith("claude/"):
        return "codex" in login
    return True


def review_gate(pr: dict, reviews: list[dict]) -> tuple[bool, str]:
    head, author, branch = pr["head"]["sha"], pr["user"]["login"].lower(), pr["head"]["ref"]
    current = [r for r in reviews if r.get("commit_id") == head and r.get("state") in {"APPROVED", "CHANGES_REQUESTED"}]
    latest: dict[str, dict] = {}
    for review in sorted(current, key=lambda r: (r.get("submitted_at", ""), r.get("id", 0))):
        latest[review["user"]["login"].lower()] = review
    changes = sorted(login for login, review in latest.items() if review["state"] == "CHANGES_REQUESTED")
    approvals = sorted(login for login, review in latest.items()
                       if review["state"] == "APPROVED" and login != author and opposite_vendor_ok(branch, login))
    if changes:
        return False, "changes requested by " + ", ".join(changes)
    if not approvals:
        vendor = "opposite-vendor " if branch.startswith(("codex/", "claude/")) else ""
        return False, f"no {vendor}approval on current head"
    return True, "approved on current head by " + ", ".join(approvals)


def collect(client: Client, repo: str, now: dt.datetime) -> list[dict]:
    pulls = client.get(f"repos/{repo}/pulls?state=open&per_page=100")
    rows = []
    for summary in pulls:
        number = summary["number"]
        pr = client.get(f"repos/{repo}/pulls/{number}")
        sha = pr["head"]["sha"]
        checks = client.get(f"repos/{repo}/commits/{sha}/check-runs?per_page=100").get("check_runs", [])
        reviews = client.get(f"repos/{repo}/pulls/{number}/reviews?per_page=100")
        commit = client.get(f"repos/{repo}/commits/{sha}")
        failing = sorted({c["name"] for c in checks if c.get("status") == "completed"
                          and c.get("conclusion") not in {"success", "neutral", "skipped"}})
        pending = sorted({c["name"] for c in checks if c.get("status") != "completed"})
        gate, gate_detail = review_gate(pr, reviews)
        labels = [x["name"] for x in pr.get("labels", [])]
        wip = bool(re.search(r"(?:^|\W)wip(?:\W|$)", pr["title"], re.I) or
                   any(x.lower() in {"wip", "do-not-merge", "do not merge"} for x in labels))
        stamp = commit["commit"].get("committer", {}).get("date") or commit["commit"]["author"]["date"]
        rows.append({"number": number, "title": pr["title"], "url": pr["html_url"],
                     "draft": bool(pr.get("draft")), "wip": wip,
                     "merge_state": pr.get("mergeable_state") or "unknown",
                     "failing_checks": failing, "pending_checks": pending,
                     "review_gate": gate, "review_detail": gate_detail,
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
