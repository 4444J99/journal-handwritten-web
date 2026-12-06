#!/usr/bin/env python3
"""Keep one GitHub issue current from the scheduled public audit (issue #642).

    python3 tools/public_audit_issue.py --report REPORT.json --status N --repo OWNER/NAME [--run-url URL] [--dry-run]

Reads the JSON that `tools/public_audit.py --json` writes and the audit's exit status, then:
  status 0  clean: close the open issue titled exactly `Public audit findings` with a comment
            (nothing to do when none is open);
  status 2  findings: open that issue, or update its body and, when the findings changed, comment;
  other     the checker itself failed (inputs unreadable, network, no report): say so on the same
            issue, never as a finding about the site, and never close it.
Issue text holds finding messages and counts only (ids, never poem text). The GitHub calls go
through `gh api` (REST); the decision (`plan`) and the text are pure functions with offline tests.
Exit codes: 0 done; 64 usage.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

TITLE = "Public audit findings"
MARKER = "<!-- public-audit-findings -->"
MAX_FINDINGS = 60


def load_report(path):
    """-> (report dict, None) or ({}, reason) when the file is missing or not a report."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {}, f"the audit wrote no readable report ({type(e).__name__})"
    if not isinstance(doc, dict) or doc.get("tool") != "public_audit" or not isinstance(doc.get("findings"), list):
        return {}, "the audit's report is not in the expected form"
    return doc, None


def body_for(kind, report, reason, status, run_url, checked):
    """kind: findings | checker-error. The issue body (finding messages and counts only)."""
    if kind == "findings":
        head = "The scheduled public audit reached the live site and found a mismatch with the record."
        findings = [str(f) for f in report.get("findings", [])]
        shown = findings[:MAX_FINDINGS]
        lines = [f"- {f}" for f in shown]
        if len(findings) > len(shown):
            lines.append(f"- ... and {len(findings) - len(shown)} more (see the workflow artifact)")
        counts = report.get("counts") or {}
        summary = ["Lines: " + ", ".join(f"{k} {counts[k]}" for k in sorted(counts))] if counts else []
        result = f"findings (exit {status})"
    else:
        head = ("The scheduled public audit could not run (the checker itself failed, or the site or the "
                "export could not be read). The site was not judged; this is not a finding about the site.")
        detail = reason or report.get("error") or "no reason recorded; see the workflow run log"
        lines = [f"- {detail}"]
        summary, result = [], f"checker error (exit {status})"
    out = [MARKER, head, "", f"Checked: {checked}", f"URL: {report.get('url') or 'unknown'}", f"Result: {result}", ""]
    out += summary + (["", "Summary:"] if summary else ["Summary:"]) + lines
    if run_url:
        out += ["", f"Workflow run: {run_url}"]
    out += ["", "Run by hand: see docs/public-audit-schedule.md."]
    return "\n".join(out)


def plan(report, reason, status, existing, run_url="", checked="unknown"):
    """-> dict(action, body, comment). existing is the open issue (dict with number and body) or None.
    action: none | open | update | close."""
    if reason is None and status == 0:
        if existing is None:
            return {"action": "none", "body": None, "comment": None}
        return {"action": "close", "body": None,
                "comment": f"The latest scheduled public audit is clean (checked {checked}). Closing."
                           + (f"\n\nWorkflow run: {run_url}" if run_url else "")}
    if reason is None and status == 2:
        kind = "findings"
    else:
        kind = "checker-error"
    body = body_for(kind, report, reason, status, run_url, checked)
    if existing is None:
        return {"action": "open", "body": body, "comment": None}
    changed = _core(existing.get("body") or "") != _core(body)
    return {"action": "update", "body": body, "comment": body if changed else None}


def _core(text):
    """The body without its time and run lines, so an unchanged result is not re-announced."""
    return "\n".join(ln for ln in text.splitlines() if not ln.startswith(("Checked:", "Workflow run:")))


def gh(args, payload=None):
    cmd = ["gh", "api", *args]
    p = subprocess.run(cmd, input=json.dumps(payload) if payload is not None else None,
                       capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"gh api {' '.join(args)} failed: {p.stderr.strip()[:300]}")
    return json.loads(p.stdout) if p.stdout.strip() else None


def find_open(repo, call=gh):
    page = 1
    while True:
        items = call(["-X", "GET", f"repos/{repo}/issues", "-f", "state=open", "-f", "per_page=100", "-f", f"page={page}"]) or []
        for it in items:
            if it.get("title") == TITLE and "pull_request" not in it:
                return it
        if len(items) < 100:
            return None
        page += 1


def apply(repo, p, existing, call=gh):
    """Carry out a plan; returns the list of actions taken (for the log and the tests)."""
    taken = []
    if p["action"] == "open":
        call([f"repos/{repo}/issues", "--input", "-"], {"title": TITLE, "body": p["body"]})
        taken.append("open")
    elif p["action"] == "update":
        n = existing["number"]
        if (existing.get("body") or "") != p["body"]:
            call(["-X", "PATCH", f"repos/{repo}/issues/{n}", "--input", "-"], {"body": p["body"]})
            taken.append("update")
        if p["comment"]:
            call([f"repos/{repo}/issues/{n}/comments", "--input", "-"], {"body": p["comment"]})
            taken.append("comment")
    elif p["action"] == "close":
        n = existing["number"]
        call([f"repos/{repo}/issues/{n}/comments", "--input", "-"], {"body": p["comment"]})
        call(["-X", "PATCH", f"repos/{repo}/issues/{n}", "--input", "-"], {"state": "closed", "state_reason": "completed"})
        taken += ["comment", "close"]
    return taken


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(64)


def main(argv=None, call=gh, now=None):
    ap = _Parser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--report", required=True)
    ap.add_argument("--status", required=True, type=int, help="the audit's exit status")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--run-url", default="")
    ap.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 64
    report, reason = load_report(a.report)
    if reason is None and report.get("exit") not in (None, a.status):
        reason = f"the report says exit {report.get('exit')} but the audit exited {a.status}"
    if now is None:
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%MZ")
    existing = find_open(a.repo, call)
    p = plan(report, reason, a.status, existing, a.run_url, now)
    if a.dry_run:
        print(json.dumps(p, indent=2))
        return 0
    print("issue actions: " + (", ".join(apply(a.repo, p, existing, call)) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
