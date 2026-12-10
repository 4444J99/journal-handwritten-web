#!/usr/bin/env python3
"""Keep one `Main is red: suites` issue current, with what failed (issue #761).

    python3 tools/suites_report.py --repo OWNER/NAME --sha SHA --run-id N --run-url URL
        [--event push] [--needs-json FILE | NEEDS_JSON in the environment] [--dry-run]

Run by the `report-main` job of .github/workflows/suites.yml with the `needs` context as JSON. Per failed
job the issue body gives: the names of the failing tests parsed from the job log (node `not ok` lines,
pytest `FAILED` lines, unittest `FAIL:`/`ERROR:` lines), the last 40 lines of the failing step, the
commit's author login and merged pull request number, and whether the same job failed on the previous
push to main. When a log cannot be fetched the body says so and still links the run.
Only one open issue is kept: it is edited in place (never a second one), and closed with a comment when
every job passed. The body is cut under GitHub's 65536-character limit with a note; every log line passes
through `redact` first, so a secret in a log never reaches the issue.
Exit codes: 0 done; 64 usage.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

TITLE = "Main is red: suites"
MARKER = "<!-- main-is-red-suites -->"
WORKFLOW_FILE = "suites.yml"
BODY_LIMIT = 60000  # GitHub allows 65536; leave room for the note and for multi-byte text
TAIL_LINES = 40
MAX_TESTS = 40
MAX_LINE = 400

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_STAMP = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ?")

# Secrets are replaced by [redacted]; the patterns are joined from pieces so this file does not match itself.
_PEM = re.compile("-----" + r"BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----" + r"END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)
_REDACT = [
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),  # JWT
    re.compile(r"(?i)\b(bearer|basic|token)\s+[A-Za-z0-9._~+/=-]{16,}"),
]
_USERINFO = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@")
_ASSIGN = re.compile(
    r"(?i)\b([A-Za-z0-9_.-]*(?:secret|token|passw(?:or)?d|api[_-]?key|private[_-]?key|credential|auth)[A-Za-z0-9_.-]*)"
    r"([\"']?\s*[=:]\s*)(?:\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|[^\s\"']+)")
_MASK = re.compile(r"::add-mask::\S*")


def redact(text):
    text = _PEM.sub("[redacted]", text)
    text = _MASK.sub("::add-mask::[redacted]", text)
    text = _USERINFO.sub(r"\1[redacted]@", text)
    for pat in _REDACT:
        text = pat.sub(lambda m: (m.group(1) + " [redacted]") if m.lastindex else "[redacted]", text)
    return _ASSIGN.sub(lambda m: m.group(1) + m.group(2) + "[redacted]", text)


def clean_log(raw):
    """Log text without ANSI colours, timestamps or carriage returns, as a list of lines."""
    out = []
    for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        out.append(_STAMP.sub("", _ANSI.sub("", line)).rstrip())
    return out


_NODE = re.compile(r"^\s*not ok \d+ - (.+?)\s*(?:#.*)?$")
_NODE_SKIP = re.compile(r"#\s*(?:SKIP|TODO)\b", re.I)
_PYTEST = re.compile(r"^\s*FAILED ((?=\S*(?:::|\.py))\S.*?)(?: - .*)?$")
_UNITTEST = re.compile(r"^(?:FAIL|ERROR): (\S.*)$")
# the receipt tools/ci_local.py prints for a failed suite: `failed: NAME -- first error line`
_GATE = re.compile(r"^\s*failed: (\S.*?)(?: -- .*)?$")
_GATE_UNITTEST = re.compile(r"^(?:FAIL|ERROR): (\S.*)$")


def parse_failures(lines):
    """Names of failing tests, in log order, without repeats."""
    seen, names = set(), []
    for line in lines:
        m = None
        if " # " in line and _NODE_SKIP.search(line):
            continue
        g = _GATE.match(line)
        if g:
            u = _GATE_UNITTEST.match(g.group(1))
            name = f"unittest: {u.group(1).strip()}" if u else f"node: {g.group(1).strip()}"
            if name not in seen:
                seen.add(name)
                names.append(name)
            continue
        for rx, kind in ((_NODE, "node"), (_PYTEST, "pytest"), (_UNITTEST, "unittest")):
            m = rx.match(line)
            if m:
                name = f"{kind}: {m.group(1).strip()}"
                if name not in seen:
                    seen.add(name)
                    names.append(name)
                break
    return names


def failing_step_tail(lines, count=TAIL_LINES):
    """The last `count` lines of the step that failed: from its `##[group]` line to the last `##[error]` line."""
    err = None
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].startswith("##[error]"):
            err = i
            break
    if err is None:
        return [l for l in lines if l][-count:]
    start = 0
    for i in range(err, -1, -1):
        if lines[i].startswith("##[group]"):
            start = i
            break
    region = [l for l in lines[start:err + 1] if not l.startswith(("##[group]", "##[endgroup]"))]
    return region[-count:]


def _fence(text):
    # a log line that holds backticks must not close the block early
    return text.replace("```", "'''")


def job_section(job_id, job, log, previous, count=TAIL_LINES, limit=None):
    """Markdown for one failed job. `job` is the API job (or None), `log` the raw log text (or None).
    With a `limit` (characters) the test list and the excerpt shrink, line by line, until the section fits,
    so the code fence is never cut open."""
    name = (job or {}).get("name") or job_id
    out = [f"### {name}", ""]
    url = (job or {}).get("html_url")
    if url:
        out.append(f"Job: {url}")
    out.append(f"Failed on the previous push: {previous}")
    if log is None:
        out += ["", "The log of this job could not be fetched (expired, or the API refused); see the run link below."]
        return "\n".join(out)
    # redact the whole log first: a multi-line secret (a private key) must go before the log is split or cut
    lines = redact("\n".join(clean_log(log))).split("\n")
    names = parse_failures(lines)

    def render(show, rows):
        o = list(out)
        o += ["", f"Failing tests ({len(names)}):" if names else "Failing tests: none found in the log (the job failed outside a test)."]
        for n in names[:show]:
            o.append(f"- `{n[:MAX_LINE].replace('`', chr(39))}`")
        if len(names) > show:
            o.append(f"- ... and {len(names) - show} more")
        tail = [l[:MAX_LINE] for l in failing_step_tail(lines, rows)] if rows else []
        if tail:
            o += ["", f"Last {len(tail)} lines of the failing step:", "", "```", _fence("\n".join(tail)), "```"]
        else:
            o += ["", "The log excerpt was left out to keep the issue under GitHub's size limit; see the run link."]
        return "\n".join(o)

    text = render(MAX_TESTS, count)
    for show, rows in ((MAX_TESTS, 20), (20, 10), (10, 5), (5, 2), (0, 0)):
        if limit is None or len(text) <= limit:
            break
        text = render(show, rows)
    return text


def cut(text, limit=BODY_LIMIT):
    if len(text) <= limit:
        return text
    note = f"\n\n[Body cut at {limit} characters; the run link has the full logs.]"
    return text[: limit - len(note)] + note


def body_for(sha, event, run_url, who, pr, sections, links):
    """`sections` are strings or functions of a character limit (see job_section)."""
    head = [MARKER, f"Failed jobs on main ({event}, commit {sha}):", ""]
    head += [f"- {j}" for j in links] + [""]
    head += [f"Commit author: {who or 'unknown'}", f"Merged pull request: {('#' + str(pr)) if pr else 'none found'}", ""]
    tail = ["", f"Run: {run_url}"]
    top, bottom = "\n".join(head) + "\n", "\n".join(tail) + "\n"
    room = BODY_LIMIT - len(top) - len(bottom) - 2 * len(sections)
    share = max(300, room // max(1, len(sections)))
    parts = [x(share) if callable(x) else x for x in sections]
    # the run link stays: only the middle is cut, and only when the shrunken sections still do not fit
    return top + cut("\n\n".join(parts), max(room, 0)) + bottom


def failed_jobs(needs):
    return sorted(k for k, v in needs.items() if isinstance(v, dict) and v.get("result") == "failure")


def any_cancelled(needs):
    return any(isinstance(v, dict) and v.get("result") == "cancelled" for v in needs.values())


def match_jobs(job_id, api_jobs):
    """API jobs for a needs key: `py-tests` has jobs `py-tests (1/6)` ... and only failed ones count."""
    return [j for j in api_jobs if (j.get("name") == job_id or str(j.get("name", "")).startswith(job_id + " ("))
            and j.get("conclusion") == "failure"]


def gh_json(args, payload=None):
    """`gh api ARGS`; a payload is sent as JSON on stdin (the write calls pass `--input -`)."""
    p = subprocess.run(["gh", "api", *args], capture_output=True, text=True,
                       input=json.dumps(payload) if payload is not None else None)
    if p.returncode:
        raise RuntimeError(f"gh api {' '.join(args)} failed: {redact(p.stderr.strip())[:300]}")
    return json.loads(p.stdout) if p.stdout.strip() else None


def gh_text(path):
    p = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"gh api {path} failed: {redact(p.stderr.strip())[:300]}")
    return p.stdout


def previous_failed_jobs(repo, run_id, call):
    """-> (set of failed job names on the previous completed push run to main, or None when unknown)."""
    try:
        runs = call(["-X", "GET", f"repos/{repo}/actions/workflows/{WORKFLOW_FILE}/runs",
                     "-f", "branch=main", "-f", "event=push", "-f", "status=completed", "-f", "per_page=30"]) or {}
        prev = next((r for r in runs.get("workflow_runs", []) if int(r["id"]) < int(run_id)
                     and r.get("conclusion") in ("success", "failure")), None)
        if prev is None:
            return None
        jobs = call(["-X", "GET", f"repos/{repo}/actions/runs/{prev['id']}/jobs", "-f", "per_page=100"]) or {}
        return {j["name"] for j in jobs.get("jobs", []) if j.get("conclusion") == "failure"}
    except (RuntimeError, KeyError, ValueError, TypeError):
        return None


def commit_info(repo, sha, call):
    """-> (author login or name, merged pull request number or None)."""
    who, pr = None, None
    try:
        c = call([f"repos/{repo}/commits/{sha}"]) or {}
        who = (c.get("author") or {}).get("login") or ((c.get("commit") or {}).get("author") or {}).get("name")
        m = re.search(r"\(#(\d+)\)\s*$", ((c.get("commit") or {}).get("message") or "").split("\n")[0])
        pr = int(m.group(1)) if m else None
    except (RuntimeError, ValueError, TypeError):
        pass
    try:
        pulls = call(["-X", "GET", f"repos/{repo}/commits/{sha}/pulls"]) or []
        merged = [p["number"] for p in pulls if p.get("merged_at")]
        if merged:
            pr = merged[0]
    except (RuntimeError, KeyError, TypeError):
        pass
    return who, pr


def build(repo, sha, run_id, run_url, event, needs, call=gh_json, text=gh_text):
    failed = failed_jobs(needs)
    try:
        jobs = (call(["-X", "GET", f"repos/{repo}/actions/runs/{run_id}/jobs", "-f", "per_page=100"]) or {}).get("jobs", [])
    except (RuntimeError, ValueError, TypeError):
        jobs = []
    prev = previous_failed_jobs(repo, run_id, call)
    who, pr = commit_info(repo, sha, call)
    sections, links = [], []
    for job_id in failed:
        matched = match_jobs(job_id, jobs) or [None]
        for job in matched:
            name = (job or {}).get("name") or job_id
            links.append(name)
            if prev is None:
                was = "unknown (the previous push run could not be read)"
            else:
                was = "yes" if name in prev else "no"
            log = None
            if job:
                try:
                    log = text(f"repos/{repo}/actions/jobs/{job['id']}/logs")
                except RuntimeError:
                    log = None
            sections.append(lambda lim, a=(job_id, job, log, was): job_section(*a, limit=lim))
    return body_for(sha, event, run_url, who, pr, sections, links)


def find_open(repo, call=gh_json):
    page = 1
    while True:
        items = call(["-X", "GET", f"repos/{repo}/issues", "-f", "state=open", "-f", "per_page=100", "-f", f"page={page}"]) or []
        for it in items:
            if it.get("title") == TITLE and "pull_request" not in it:
                return it
        if len(items) < 100:
            return None
        page += 1


def plan(needs, body, existing, run_url):
    """-> dict(action, body, comment); action: none | open | update | close."""
    if failed_jobs(needs):
        return {"action": "update" if existing else "open", "body": body, "comment": None}
    if existing and not any_cancelled(needs):
        return {"action": "close", "body": None, "comment": f"Main is green again: {run_url}"}
    return {"action": "none", "body": None, "comment": None}


def apply(repo, p, existing, call=gh_json):
    taken = []
    if p["action"] == "open":
        call([f"repos/{repo}/issues", "--input", "-"], {"title": TITLE, "body": p["body"]})
        taken.append("open")
    elif p["action"] == "update":
        call(["-X", "PATCH", f"repos/{repo}/issues/{existing['number']}", "--input", "-"], {"body": p["body"]})
        taken.append("update")
    elif p["action"] == "close":
        n = existing["number"]
        call([f"repos/{repo}/issues/{n}/comments", "--input", "-"], {"body": p["comment"]})
        call(["-X", "PATCH", f"repos/{repo}/issues/{n}", "--input", "-"], {"state": "closed"})
        taken += ["comment", "close"]
    return taken


def main(argv=None, call=gh_json, text=gh_text, environ=None):
    environ = os.environ if environ is None else environ
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--sha", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--run-url", required=True)
    ap.add_argument("--event", default="push")
    ap.add_argument("--needs-json", help="file holding the needs context; default: the NEEDS_JSON variable")
    ap.add_argument("--dry-run", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 64
    try:
        raw = open(a.needs_json, encoding="utf-8").read() if a.needs_json else environ.get("NEEDS_JSON", "")
        needs = json.loads(raw)
        if not isinstance(needs, dict):
            raise ValueError("not an object")
    except (OSError, ValueError) as e:
        print(f"suites_report: no readable needs context ({type(e).__name__})", file=sys.stderr)
        return 64
    body = build(a.repo, a.sha, a.run_id, a.run_url, a.event, needs, call, text) if failed_jobs(needs) else None
    existing = find_open(a.repo, call)
    p = plan(needs, body, existing, a.run_url)
    if a.dry_run:
        print(json.dumps(p, indent=2))
        return 0
    print("issue actions: " + (", ".join(apply(a.repo, p, existing, call)) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
