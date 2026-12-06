#!/usr/bin/env python3
"""Report remote branches already merged into main; never delete anything (issue #558).

    python3 tools/branches.py [--remote origin] [--main main] [--json] [--local]

By default the report reads branches and associated pull requests through GitHub's REST API by
running ``gh api``. ``--local`` uses only remote-tracking refs and Git's ancestry test; it cannot
show pull-request numbers. A branch is included when an associated pull request is merged or its
tip is an ancestor of the selected main ref. Age is the number of whole UTC days since the PR was
merged, or (for an ancestry-only result) since the tip commit. The report only prints commands for
an operator to review and run; it has no deletion operation.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shlex
import subprocess
import sys


def run(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(command, text=True, capture_output=True, check=check)


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return run(["git", *args], check=check)


def api(path: str) -> object:
    result = run(["gh", "api", "--paginate", path])
    # --paginate concatenates JSON arrays when jq is not used.
    decoder, values, pos = json.JSONDecoder(), [], 0
    while pos < len(result.stdout):
        while pos < len(result.stdout) and result.stdout[pos].isspace():
            pos += 1
        if pos == len(result.stdout):
            break
        value, pos = decoder.raw_decode(result.stdout, pos)
        values.extend(value if isinstance(value, list) else [value])
    return values


def repository(remote: str) -> str:
    url = git("remote", "get-url", remote).stdout.strip()
    match = re.search(r"github\.com[/:]([^/]+/[^/]+?)(?:\.git)?$", url)
    if not match:
        raise ValueError(f"cannot determine GitHub owner/repository from remote {remote!r}: {url!r}")
    return match.group(1)


def local_branches(remote: str) -> list[dict]:
    fmt = "%(refname:strip=3)%00%(objectname)%00%(committerdate:iso-strict)"
    out = git("for-each-ref", f"refs/remotes/{remote}", f"--format={fmt}").stdout
    rows = []
    for line in out.splitlines():
        name, sha, date = line.split("\0")
        if name != "HEAD":
            rows.append({"name": name, "sha": sha, "date": date})
    return rows


def is_ancestor(remote: str, name: str, main: str) -> bool:
    return git("merge-base", "--is-ancestor", f"refs/remotes/{remote}/{name}",
               f"refs/remotes/{remote}/{main}", check=False).returncode == 0


def parse_time(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def age_days(value: str, now: dt.datetime) -> int:
    return max(0, (now.astimezone(dt.timezone.utc) - parse_time(value).astimezone(dt.timezone.utc)).days)


def collect(remote: str, main: str, local_only: bool, now: dt.datetime | None = None) -> list[dict]:
    now = now or dt.datetime.now(dt.timezone.utc)
    local = {row["name"]: row for row in local_branches(remote)}
    if local_only:
        branches = list(local.values())
        repo = None
    else:
        repo = repository(remote)
        branches = [{"name": row["name"], "sha": row["commit"]["sha"], "date": None}
                    for row in api(f"repos/{repo}/branches?per_page=100")]
    report = []
    for branch in branches:
        name = branch["name"]
        if name == main:
            continue
        # In API mode the remote may have advanced since the last fetch.  Never use ancestry
        # from a stale remote-tracking ref as evidence that the API's current tip is merged.
        ancestor = (name in local and (local_only or local[name]["sha"] == branch["sha"])
                    and is_ancestor(remote, name, main))
        pulls = [] if local_only else api(f"repos/{repo}/commits/{branch['sha']}/pulls?per_page=100")
        merged = [p for p in pulls
                  if p.get("merged_at")
                  and (p.get("head") or {}).get("ref") == name
                  and ((p.get("head") or {}).get("repo") or {}).get("full_name") == repo
                  and (p.get("base") or {}).get("ref") == main
                  and ((p.get("base") or {}).get("repo") or {}).get("full_name") == repo]
        pr = max(merged, key=lambda p: p["merged_at"]) if merged else None
        if not ancestor and not pr:
            continue
        when = pr["merged_at"] if pr else branch.get("date") or local.get(name, {}).get("date")
        if not when and not local_only:
            commit = api(f"repos/{repo}/commits/{branch['sha']}")[0]
            when = commit["commit"]["committer"]["date"]
        report.append({
            "branch": name,
            "pr": pr.get("number") if pr else None,
            "age_days": age_days(when, now),
            "reason": "merged_pull_request" if pr else "tip_ancestor_of_main",
            "delete_command": (f"git push {shlex.quote(remote)} --delete "
                               f"{shlex.quote(f'refs/heads/{name}')}"),
        })
    return sorted(report, key=lambda row: (-row["age_days"], row["branch"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--main", default="main")
    parser.add_argument("--local", action="store_true", help="use local remote-tracking refs only")
    parser.add_argument("--json", action="store_true", help="write a JSON array")
    args = parser.parse_args(argv)
    try:
        rows = collect(args.remote, args.main, args.local)
    except (ValueError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        detail = exc.stderr.strip() if isinstance(exc, subprocess.CalledProcessError) and exc.stderr else str(exc)
        print(f"branches: {detail}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(rows, indent=2, sort_keys=True))
        return 0
    if not rows:
        print("No merged remote branches found.")
        return 0
    print("Merged remote branches (report only; review commands before running):")
    for row in rows:
        pr = f"PR #{row['pr']}" if row["pr"] is not None else "no associated merged PR"
        print(f"- {row['branch']}: {pr}; {row['age_days']} days; {row['reason']}")
    print("\nOperator delete commands (not run):")
    for row in rows:
        print(row["delete_command"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
