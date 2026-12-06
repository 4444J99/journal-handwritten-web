#!/usr/bin/env python3
"""Build the public-safe issue body for the scheduled queue-runway alert (#623).

    python3 tools/queue_runway_alert.py REPORT [--github-output FILE] [--body FILE]

REPORT is the JSON emitted by queue_runway.py, or a JSON object whose status is
``cannot-assess``.  Output is limited to status, counts, ids, pages, days and
reasons; the tool never copies any other report field into the issue body.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def issue(report: dict) -> tuple[str, str]:
    """Return (LOW|OK|CANNOT_ASSESS, safe Markdown body)."""
    if report.get("status") == "cannot-assess":
        return "CANNOT_ASSESS", "Status: cannot assess\n\nReason: committed runway inputs are unavailable or invalid.\n"

    required = ("ready", "days", "per_day", "warn_days", "blocked", "low")
    if any(key not in report for key in required):
        raise ValueError("runway report is missing required fields")
    state = "LOW" if report["low"] else "OK"
    pace = str(report["per_day"])
    lines = [
        f"Status: {state}", "",
        f"Ready pages: {int(report['ready'])}",
        f"Days at 1/2/3 per day: {int(report['days']['1'])} / {int(report['days']['2'])} / {int(report['days']['3'])}",
        f"Alert pace: {int(report['per_day'])} per day",
        f"Days at alert pace: {int(report['days'][pace])}",
        f"Warn below: {int(report['warn_days'])} days", "",
        "Blocked pages:",
    ]
    blocked = report["blocked"]
    if not blocked:
        lines.append("- none")
    for item in blocked:
        # Deliberately enumerate the only fields permitted in the public issue.
        lines.append(f"- {item['id']} — {item['page']} — {item['kind']}: {item['reason']}")
    return state, "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("report", type=Path)
    ap.add_argument("--github-output", type=Path)
    ap.add_argument("--body", type=Path)
    args = ap.parse_args(argv)
    state, body = issue(json.loads(args.report.read_text(encoding="utf-8")))
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as f:
            f.write(f"state={state}\n")
    if args.body:
        args.body.write_text(body, encoding="utf-8")
    else:
        print(body, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
