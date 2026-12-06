#!/usr/bin/env python3
"""Report a gap in recorded facsimile posts without changing the record (#644).

    python3 tools/posting_gap.py [--posted FILE] [--threshold FILE] [--now YYYY-MM-DD]
                                  [--github-output FILE] [--body FILE]

Dates are calendar dates in America/New_York.  The report contains only dates and
counts suitable for the public ``Posting gap`` issue; this tool only reads files.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
from pathlib import Path
from zoneinfo import ZoneInfo

import release_list


ROOT = Path(__file__).resolve().parent.parent
POSTED = ROOT / "release" / "facsimile" / "posted.json"
THRESHOLD = ROOT / "release" / "facsimile" / "posting-gap-days.txt"


def read_threshold(path: Path) -> int:
    text = path.read_text(encoding="utf-8").strip()
    try:
        days = int(text)
    except ValueError:
        raise ValueError(f"{path}: threshold must be one whole number of days") from None
    if days < 0:
        raise ValueError(f"{path}: threshold must not be negative")
    return days


def assess(doc: dict, today: dt.date, threshold: int) -> tuple[str, str]:
    """Return (GAP|OK, public-safe issue body) for a parsed posting record."""
    problems = release_list.problems(doc)
    if problems:
        raise ValueError("; ".join(problems))
    dates = [dt.date.fromisoformat(day) for _page, day, _kind in release_list.postings(doc)]
    if not dates:
        return "GAP", f"Status: GAP\n\nNo facsimile post is recorded.\nThreshold: {threshold} days\n"
    newest = max(dates)
    gap = (today - newest).days
    if gap < 0:
        raise ValueError("the newest recorded post is later than today")
    state = "GAP" if gap > threshold else "OK"
    body = (f"Status: {state}\n\nNewest recorded post: {newest.isoformat()}\n"
            f"Whole days since post: {gap}\nThreshold: {threshold} days\n")
    return state, body


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--posted", type=Path, default=POSTED)
    ap.add_argument("--threshold", type=Path, default=THRESHOLD)
    ap.add_argument("--now", help="fixed America/New_York date (for an offline check)")
    ap.add_argument("--github-output", type=Path)
    ap.add_argument("--body", type=Path)
    args = ap.parse_args(argv)
    for name, out in (("--body", args.body), ("--github-output", args.github_output)):
        for src in (args.posted, args.threshold):
            if out and out.exists() and src.exists() and os.path.samefile(out, src):
                raise SystemExit(f"posting_gap: {name} must not be the input file {src}")
    today = (dt.date.fromisoformat(args.now) if args.now else
             dt.datetime.now(ZoneInfo("America/New_York")).date())
    doc = release_list.parse(args.posted.read_text(encoding="utf-8"))
    state, body = assess(doc, today, read_threshold(args.threshold))
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as out:
            out.write(f"state={state}\n")
    if args.body:
        args.body.write_text(body, encoding="utf-8")
    else:
        print(body, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
