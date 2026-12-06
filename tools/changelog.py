#!/usr/bin/env python3
"""Keep CHANGELOG.md current from the first-parent history of main (issue #425).

    python3 tools/changelog.py            # print the generated sections
    python3 tools/changelog.py --write    # rewrite the generated part of CHANGELOG.md
    python3 tools/changelog.py --check    # exit 1 if CHANGELOG.md lacks a merged subject

What it reads: every first-parent commit of `--ref` (default origin/main, else main, else HEAD)
after BASE_COMMIT, the commit that wrote the last hand-written section (`v2026.11.05`). A
squash merge contributes its subject as written, `(#N)` included. A GitHub merge commit
("Merge pull request #N from owner/branch") contributes the first line of its message body,
which GitHub fills with the pull request title, followed by ` (#N)`; with no body, its subject.
Nothing is summarised or reworded.

How it groups: by week, Monday to Sunday, of the commit (merge) time in America/New_York, newest
week first; inside a week, by area in the order of AREAS, each entry `- YYYY-MM-DD subject`,
newest first. The area is the one whose keyword (KEYWORDS below, a fixed table) appears
earliest in the subject's prefix (the text before the first ": "), else earliest in the whole
subject; a longer keyword wins a tie; no keyword gives "Other".

What it keeps: the title above the generated block and every hand-written section from
`## v2026.11.05` to the end of the file, byte for byte. --check also fails when those older
sections no longer hash to HAND_SHA256.

Exit status: 0 fine; 1 --check found a missing subject or altered older sections;
2 refused (history does not reach BASE_COMMIT, e.g. a shallow clone; CHANGELOG.md has no
`## v2026.11.05` section; unknown ref).
"""
import argparse
import datetime as dt
import hashlib
import re
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("America/New_York")
# The commit that wrote the `v2026.11.05` section; everything merged after it is generated.
BASE_COMMIT = "2744d7a62928f590410e4b006b2a7e4491652377"
HAND_HEADING = "## v2026.11.05"
# sha256 of CHANGELOG.md from HAND_HEADING to the end of the file, as written by hand.
HAND_SHA256 = "babbc97f060a6765e8f03655902e2af1dd2f600aaba72a89473584cc454775be"
BEGIN = "<!-- changelog.py: generated from the first-parent history of main; edit with tools/changelog.py --write -->"
END = "<!-- changelog.py: end of generated sections; older sections below are hand-written -->"

AREAS = ("Studio", "Reader", "Facsimile", "Variorum", "Audio", "Docs", "Tests and gate", "Other")
KEYWORDS = {
    "Studio": ("studio", "studio-cf", "verify tab", "cut tab", "release tab", "playground", "ingest-photo",
               "waiting list"),
    "Reader": ("reader", "site", "verify_site", "broadside", "cite", "short links", "share images", "edition",
               "public build", "public site", "feeds", "permanent identifiers", "links and stable addresses",
               "alive prototype", "notebook map", "scan tier", "scans", "images", "arrangement", "switch probe",
               "notes"),
    "Facsimile": ("facsimile", "hand-off batch", "release day", "grid preview", "profile grid", "post", "posted",
                  "posting", "typeset post", "cadence", "card", "catalogue card", "package", "palette", "tags",
                  "reel", "avatar", "media", "production kit", "sharpness", "press"),
    "Variorum": ("variorum", "witness", "witnesses", "tei", "chronology", "tokenizer", "cut-up", "date ranges",
                 "uncertain readings", "corrections", "translations"),
    "Audio": ("audio", "voice", "voice banks", "voice engine", "prosody", "diphone", "pronunciation", "midi"),
    "Docs": ("docs", "record", "readme", "changelog", "runbook"),
    "Tests and gate": ("test", "tests", "check", "ci", "ci_local", "gate", "manifest", "guard", "speed budget",
                       "live check", "leak check", "accessibility", "lint", "public-content guard"),
}
MERGE_PR = re.compile(r"^Merge pull request #(\d+) from \S+$")
ENTRY = re.compile(r"^- \d{4}-\d{2}-\d{2} (.+)$")


def _kw_patterns():
    out = []
    for area, words in KEYWORDS.items():
        for w in words:
            out.append((area, w, re.compile(r"(?<![A-Za-z0-9])" + re.escape(w) + r"(?![A-Za-z])", re.I)))
    return out


KW = _kw_patterns()


def area_of(subject):
    """The area whose keyword appears earliest in the prefix, else in the whole subject."""
    prefix = subject.split(": ", 1)[0] if ": " in subject else ""
    for text in (prefix, subject):
        best = None
        for area, word, rx in KW:
            m = rx.search(text)
            if m and (best is None or (m.start(), -len(word)) < best[0]):
                best = ((m.start(), -len(word)), area)
        if best:
            return best[1]
    return "Other"


def git(root, *args):
    p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr.strip()


def default_ref(root):
    for ref in ("origin/main", "main"):
        if git(root, "rev-parse", "--verify", "-q", ref + "^{commit}")[0] == 0:
            return ref
    return "HEAD"


def branch_point(root, ref):
    """The commit a branch was cut from: where the work under test meets `ref`.

    A pull-request checkout is a merge commit (main's tip plus the branch), so the branch side is its
    second parent, but only when its first parent is already part of `ref` (that is what a pull-request
    checkout looks like). An ordinary merge on a feature branch, whose first parent is the branch's own
    work, is judged from HEAD. When HEAD is `ref` (a run on main) the answer is `ref`."""
    rc, head, _ = git(root, "rev-parse", "--verify", "-q", "HEAD^{commit}")
    rc2, tip, _ = git(root, "rev-parse", "--verify", "-q", ref + "^{commit}")
    if rc or rc2:
        return ref
    if head.strip() == tip.strip():
        return ref
    side = "HEAD"
    if (git(root, "rev-parse", "--verify", "-q", "HEAD^2^{commit}")[0] == 0
            and git(root, "merge-base", "--is-ancestor", "HEAD^1", ref)[0] == 0):
        side = "HEAD^2"
    rc, out, _ = git(root, "merge-base", ref, side)
    return out.strip() if rc == 0 and out.strip() else ref


def merged(root, ref, base):
    """[(datetime NY, subject)] for first-parent commits of ref after base, newest first."""
    rc, _, err = git(root, "merge-base", "--is-ancestor", base, ref)
    if rc:
        raise SystemExit(f"refused: {base[:12]} is not an ancestor of {ref} here (shallow clone? run "
                         f"`git fetch --unshallow`). {err}".strip())
    rc, out, err = git(root, "log", "--first-parent", "--format=%ct%x1f%s%x1f%b%x1e", f"{base}..{ref}")
    if rc:
        raise SystemExit(f"refused: git log failed: {err}")
    rows = []
    for rec in out.split("\x1e"):
        rec = rec.strip("\n")
        if not rec:
            continue
        ct, subject, body = rec.split("\x1f", 2)
        m = MERGE_PR.match(subject)
        if m:
            title = next((ln.strip() for ln in body.splitlines() if ln.strip()), "")
            if title:
                subject = f"{title} (#{m.group(1)})"
        rows.append((dt.datetime.fromtimestamp(int(ct), TZ), subject))
    return rows


def render(rows):
    """The generated block, BEGIN to END inclusive, ending with a blank line."""
    weeks = {}
    for when, subject in rows:
        monday = when.date() - dt.timedelta(days=when.weekday())
        weeks.setdefault(monday, []).append((when, subject))
    lines = [BEGIN, ""]
    for monday in sorted(weeks, reverse=True):
        sunday = monday + dt.timedelta(days=6)
        lines += [f"## Week of {monday.isoformat()} to {sunday.isoformat()}", ""]
        by_area = {}
        for when, subject in weeks[monday]:
            by_area.setdefault(area_of(subject), []).append((when, subject))
        for area in AREAS:
            if area not in by_area:
                continue
            lines += [f"### {area}", ""]
            for when, subject in sorted(by_area[area], key=lambda r: r[0], reverse=True):
                lines.append(f"- {when.date().isoformat()} {subject}")
            lines.append("")
    lines += [END, ""]
    return "\n".join(lines) + "\n"


def split(text):
    """(title, hand-written tail) of a CHANGELOG.md; the generated block between them is dropped."""
    i = text.find("\n" + HAND_HEADING)
    if i < 0:
        raise SystemExit(f"refused: CHANGELOG.md has no `{HAND_HEADING}` section")
    head, tail = text[:i + 1], text[i + 1:]
    j = head.find(BEGIN)
    if j >= 0:
        head = head[:j]
    return head, tail


def build(text, rows):
    head, tail = split(text)
    return head + render(rows) + tail


def check(text, rows, hand_sha=HAND_SHA256, lag=0):
    """Problems: subjects missing from the generated entries, and an altered hand-written tail.

    The `lag` newest merged subjects may be missing: a merge adds its own subject after the
    changelog it merged, so the newest few cannot be there yet."""
    problems = []
    head, tail = split(text)
    if hashlib.sha256(tail.encode()).hexdigest() != hand_sha:
        problems.append(f"the hand-written sections from `{HAND_HEADING}` on have changed")
    block = text[len(head):len(text) - len(tail)]
    have = {m.group(1) for m in map(ENTRY.match, block.splitlines()) if m}
    for _, subject in rows[lag:]:
        if subject not in have:
            problems.append(f"missing: {subject}")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true", help="rewrite the generated part of CHANGELOG.md")
    g.add_argument("--check", action="store_true", help="exit 1 if CHANGELOG.md lacks a merged subject")
    ap.add_argument("--lag", type=int, default=0, metavar="N",
                    help="with --check: tolerate a missing subject among the N newest merges (default 0)")
    ap.add_argument("--merge-base", action="store_true",
                    help="with --check: compare against the commit the branch was cut from, not the moving "
                         "tip of --ref, so a merge to main after the branch was cut does not fail it (issue #586)")
    ap.add_argument("--root", default=str(ROOT), help="repository (default: this one)")
    ap.add_argument("--ref", help="history to read (default origin/main, else main, else HEAD)")
    ap.add_argument("--base", default=BASE_COMMIT, help=argparse.SUPPRESS)
    ap.add_argument("--hand-sha256", default=HAND_SHA256, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    ref = a.ref or default_ref(root)
    if git(root, "rev-parse", "--verify", "-q", ref + "^{commit}")[0]:
        print(f"refused: unknown ref {ref}", file=sys.stderr)
        return 2
    path = root / "CHANGELOG.md"
    if a.merge_base and a.check:
        ref = branch_point(root, ref)
    try:
        rows = merged(root, ref, a.base)
        text = path.read_text()
        if a.check:
            problems = check(text, rows, a.hand_sha256, a.lag)
            for p in problems:
                print(p)
            print(f"changelog: {len(rows)} merged subjects through {ref}; "
                  + (f"{len(problems)} problem(s); run python3 tools/changelog.py --write" if problems else "all present"))
            return 1 if problems else 0
        new = build(text, rows)
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 2
    if a.write:
        if new != text:
            path.write_text(new)
        print(f"changelog: {len(rows)} merged subjects through {ref} written")
    else:
        sys.stdout.write(render(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
