#!/usr/bin/env python3
"""Record tests and jobs that fail and later pass on the same commit (#697).

    python3 tools/flake_ledger.py --repo OWNER/REPO --limit 100

The GitHub API responses are handed to ``build_ledger`` as ordinary dictionaries; the
analysis therefore has no network dependency and is covered by recorded fixtures.  The
command only reads Actions runs, jobs and retained logs, then creates or edits the single
open ``Flaky tests ledger`` issue.  It never dispatches or reruns a workflow.
"""
import argparse
import json
import os
import re
import subprocess
from collections import defaultdict
from datetime import datetime, timezone

TITLE = "Flaky tests ledger"


def flatten_pages(value):
    """Flatten gh --paginate --slurp output without depending on its page count."""
    if isinstance(value, dict):
        return value.get("workflow_runs", value.get("jobs", []))
    out = []
    for page in value:
        if isinstance(page, dict):
            out.extend(page.get("workflow_runs", page.get("jobs", [])))
        elif isinstance(page, list):
            out.extend(page)
    return out


def failed_test_names(log):
    """Extract the failed-test list format printed by ci_local.py (and raw test output)."""
    names = []
    for line in log.splitlines():
        match = re.match(r"\s*(?:-\s+)?((?:FAIL|ERROR):\s+.+)$", line)
        if not match:
            match = re.match(r"\s*(?:-\s+)?(not ok \d+ - .+)$", line)
        if match and match.group(1) not in names:
            names.append(match.group(1))
    return names


def _when(run):
    return run.get("run_started_at") or run.get("created_at") or ""


def build_ledger(runs, jobs_by_run, logs_by_job):
    """Return ledger rows from plain API dictionaries.

    A row is evidence only when a completed failure has a later completed success for the
    same job name and head SHA.  Cancelled runs and failures without such a rerun disappear.
    """
    eligible = [r for r in runs if r.get("status") == "completed" and
                (r.get("event") == "pull_request" or r.get("head_branch") == "main") and
                r.get("conclusion") != "cancelled"]
    grouped = defaultdict(list)
    for run in eligible:
        grouped[run.get("head_sha")].append(run)
    facts = {}
    for same_sha in grouped.values():
        same_sha.sort(key=_when)
        for index, failed_run in enumerate(same_sha):
            for failed_job in jobs_by_run.get(str(failed_run.get("id")), jobs_by_run.get(failed_run.get("id"), [])):
                if failed_job.get("conclusion") != "failure":
                    continue
                later_pass = any(
                    job.get("name") == failed_job.get("name") and job.get("conclusion") == "success"
                    for later in same_sha[index + 1:]
                    for job in jobs_by_run.get(str(later.get("id")), jobs_by_run.get(later.get("id"), []))
                )
                if not later_pass:
                    continue
                seen = (_when(failed_run) or "")[:10]
                url = failed_run.get("html_url", "")
                keys = [("Job", failed_job.get("name", "unknown job"))]
                keys += [("Test", name) for name in failed_test_names(logs_by_job.get(str(failed_job.get("id")), logs_by_job.get(failed_job.get("id"), "")))]
                for key in keys:
                    fact = facts.setdefault(key, {"kind": key[0], "name": key[1], "count": 0,
                                                       "first": seen, "last": seen, "runs": []})
                    fact["count"] += 1
                    fact["first"] = min(fact["first"], seen)
                    fact["last"] = max(fact["last"], seen)
                    if url and url not in fact["runs"]:
                        fact["runs"].append(url)
    return sorted(facts.values(), key=lambda row: (-row["count"], row["kind"], row["name"]))


def render(rows):
    """Render the issue body."""
    stamp = datetime.now(timezone.utc).date().isoformat()
    lines = ["Failures that passed on a later `suites` run of the same commit.", "",
             "| Type | Test or job | Failures that later passed | First seen | Last seen | Runs |",
             "|---|---|---:|---|---|---|"]
    for row in rows:
        name = row["name"].replace("|", "\\|").replace("\n", " ")
        links = ", ".join(f"[run {i + 1}]({url})" for i, url in enumerate(row["runs"]))
        lines.append(f'| {row["kind"]} | `{name}` | {row["count"]} | {row["first"]} | {row["last"]} | {links} |')
    lines.extend(["", f"Updated {stamp} UTC. This ledger reports evidence only; it never reruns jobs."])
    return "\n".join(lines) + "\n"


def gh_json(endpoint, *fields):
    cmd = ["gh", "api", "--paginate", "--slurp", endpoint]
    for field in fields:
        cmd.extend(["-f", field])
    return flatten_pages(json.loads(subprocess.check_output(cmd, text=True)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args(argv)
    if not args.repo:
        parser.error("--repo or GITHUB_REPOSITORY is required")
    runs = gh_json(f"repos/{args.repo}/actions/workflows/suites.yml/runs?status=completed&per_page=100")[:args.limit]
    jobs, logs = {}, {}
    for run in runs:
        run_jobs = gh_json(f"repos/{args.repo}/actions/runs/{run['id']}/jobs?per_page=100")
        jobs[str(run["id"])] = run_jobs
        for job in run_jobs:
            if job.get("conclusion") == "failure":
                proc = subprocess.run(["gh", "api", f"repos/{args.repo}/actions/jobs/{job['id']}/logs"],
                                      text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                if proc.returncode == 0:
                    logs[str(job["id"])] = proc.stdout
    rows = build_ledger(runs, jobs, logs)
    if not rows:
        print("No failures later passed; ledger issue left untouched.")
        return 0
    issues = gh_json(f"repos/{args.repo}/issues?state=open&per_page=100")
    issue = next((item for item in issues if item.get("title") == TITLE and "pull_request" not in item), None)
    body = render(rows)
    if issue:
        subprocess.run(["gh", "api", "-X", "PATCH", f"repos/{args.repo}/issues/{issue['number']}",
                        "-f", f"body={body}"], check=True)
    else:
        subprocess.run(["gh", "api", "-X", "POST", f"repos/{args.repo}/issues",
                        "-f", f"title={TITLE}", "-f", f"body={body}"], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
