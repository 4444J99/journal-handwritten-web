#!/usr/bin/env python3
"""Keep one GitHub issue current from the weekly dependency audit (issue #757).

    python3 tools/dependency_audit_issue.py --report REPORT.json --status N --repo OWNER/NAME [--run-url URL] [--dry-run]

Reads the JSON that `tools/dependency_audit.py --json` writes and its exit status, then:
  status 0  clean: close the open issue titled exactly `Dependency audit findings` with a comment;
  status 2  findings: open that issue, or update it and comment when the findings changed;
  other     cannot assess (OSV unreachable, no report): say so on the same issue, never close it.
Same pattern as tools/public_audit_issue.py; the GitHub calls go through `gh api` (REST).
Exit codes: 0 done; 64 usage.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_audit_issue as base  # noqa: E402

TITLE = "Dependency audit findings"
MARKER = "<!-- dependency-audit-findings -->"
MAX_FINDINGS = 60


def load_report(path):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {}, f"the audit wrote no readable report ({type(e).__name__})"
    if not isinstance(doc, dict) or doc.get("tool") != "dependency_audit" or not isinstance(doc.get("findings"), list):
        return {}, "the audit's report is not in the expected form"
    return doc, None


def body_for(kind, report, reason, status, run_url, checked):
    if kind == "findings":
        head = "The weekly dependency audit found advisories or version drift."
        shown = [str(f) for f in report["findings"]][:MAX_FINDINGS]
        lines = [f"- {f}" for f in shown]
        if len(report["findings"]) > len(shown):
            lines.append(f"- ... and {len(report['findings']) - len(shown)} more (see the workflow artifact)")
        result = f"findings (exit {status})"
    else:
        head = ("The weekly dependency audit could not assess the dependencies (cannot assess). "
                "Nothing was judged; this is not a clean result.")
        lines = [f"- {reason or report.get('cannot_assess') or 'no reason recorded; see the workflow run log'}"]
        confirmed = [str(f) for f in report.get("findings") or []][:MAX_FINDINGS]
        if confirmed:
            lines += ["", "Confirmed findings (the scan was incomplete, so more may exist):"] + [f"- {f}" for f in confirmed]
        result = f"cannot assess (exit {status})"
    out = [MARKER, head, "", f"Checked: {checked}", f"Result: {result}", "", "Summary:"] + lines
    if run_url:
        out += ["", f"Workflow run: {run_url}"]
    out += ["", "Run by hand: python3 tools/dependency_audit.py (see docs/check.md)."]
    return "\n".join(out)


def plan(report, reason, status, existing, run_url="", checked="unknown"):
    if reason is None and status == 0:
        if existing is None:
            return {"action": "none", "body": None, "comment": None}
        return {"action": "close", "body": None,
                "comment": f"The latest dependency audit is clean (checked {checked}). Closing."
                           + (f"\n\nWorkflow run: {run_url}" if run_url else "")}
    kind = "findings" if reason is None and status == 2 else "cannot-assess"
    body = body_for(kind, report, reason, status, run_url, checked)
    if existing is None:
        return {"action": "open", "body": body, "comment": None}
    changed = base._core(existing.get("body") or "") != base._core(body)
    return {"action": "update", "body": body, "comment": body if changed else None}


def find_open(repo, call=base.gh):
    page = 1
    while True:
        items = call(["-X", "GET", f"repos/{repo}/issues", "-f", "state=open", "-f", "per_page=100", "-f", f"page={page}"]) or []
        for it in items:
            if it.get("title") == TITLE and "pull_request" not in it:
                return it
        if len(items) < 100:
            return None
        page += 1


def apply(repo, p, existing, call=base.gh):
    """Carry out a plan; returns the actions taken."""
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


def main(argv=None, call=base.gh, now=None):
    ap = base._Parser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--report", required=True)
    ap.add_argument("--status", required=True, type=int)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--run-url", default="")
    ap.add_argument("--dry-run", action="store_true")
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
