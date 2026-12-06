#!/usr/bin/env python3
"""List unittest skips and enforce the committed skip budget (issue #647).

    python3 tools/skip_budget.py                         # run tests/ discovery
    python3 tools/skip_budget.py --input unittest.txt    # inspect saved verbose output
    python3 tools/skip_budget.py --input shard-*.txt     # combine shard output

The integer in tools/skip-budget.json is a ceiling, not a value this tool rewrites when fewer
tests skip. Skips whose exact reason is in ``allowed_reasons`` are listed but do not consume the
ceiling. Exit 0 means the chargeable count is within budget; exit 1 means it is over; exit 2 means
the configuration or supplied output could not be read. A discovery test failure also exits 1.
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BUDGET = ROOT / "tools" / "skip-budget.json"
SKIP_LINE = re.compile(r"^(.*?) \.\.\. skipped (.+?)\s*$")
TEST_IDENTITY = re.compile(r"^\S+ \([^()]+\)$")


def parse_output(text):
    """Return ``[(test name, reason)]`` from unittest's ``-v`` output."""
    found = []
    preceding_identity = None
    for line in text.splitlines():
        stripped = line.strip()
        match = SKIP_LINE.match(stripped)
        if match:
            try:
                reason = ast.literal_eval(match.group(2))
            except (SyntaxError, ValueError):
                continue
            if isinstance(reason, str):
                description = match.group(1)
                identity = description if TEST_IDENTITY.fullmatch(description) else preceding_identity
                found.append((identity or description, reason))
        elif TEST_IDENTITY.fullmatch(stripped):
            preceding_identity = stripped
    return found


def load_budget(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read budget {path}: {exc}") from exc
    if not isinstance(data, dict) or type(data.get("budget")) is not int or data["budget"] < 0:
        raise ValueError("budget file needs a non-negative integer 'budget'")
    reasons = data.get("allowed_reasons", [])
    if not isinstance(reasons, list) or any(not isinstance(reason, str) or not reason for reason in reasons):
        raise ValueError("budget file 'allowed_reasons' must be a list of non-empty strings")
    if len(reasons) != len(set(reasons)):
        raise ValueError("budget file has duplicate allowed reasons")
    return data["budget"], set(reasons)


class RecordingResult(unittest.TextTestResult):
    """The normal verbose result, with stable skip records retained for the report."""

    def addSkip(self, test, reason):  # noqa: N802 - unittest API
        super().addSkip(test, reason)


def discover(root):
    stream = io.StringIO()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    suite = unittest.defaultTestLoader.discover(str(root / "tests"), pattern="test_*.py")
    result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=RecordingResult).run(suite)
    sys.stdout.write(stream.getvalue())
    return [(str(test), reason) for test, reason in result.skipped], result.wasSuccessful()


def assess(skips, budget, allowed):
    chargeable = [(test, reason) for test, reason in skips if reason not in allowed]
    for test, reason in sorted(skips):
        suffix = " [listed reason]" if reason in allowed else ""
        print(f"SKIP {test}: {reason}{suffix}")
    print(f"skip-budget: {len(chargeable)} chargeable, {len(skips)} total, budget {budget}")
    if len(chargeable) > budget:
        print(f"skip-budget: FAIL: chargeable skips exceed budget by {len(chargeable) - budget}")
        return False
    print("skip-budget: PASS")
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", action="extend", nargs="+", default=[], metavar="FILE", help="saved unittest -v output; several files (a shell glob) or repeat the option")
    parser.add_argument("--budget", default=str(DEFAULT_BUDGET), help="budget JSON (default: tools/skip-budget.json)")
    parser.add_argument("--root", default=str(ROOT), help="repository root for discovery")
    args = parser.parse_args(argv)
    try:
        budget, allowed = load_budget(args.budget)
        if args.input:
            skips = []
            for name in args.input:
                text = sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8")
                skips.extend(parse_output(text))
            tests_ok = True
        else:
            skips, tests_ok = discover(Path(args.root))
    except (OSError, ValueError) as exc:
        print(f"skip-budget: refused: {exc}", file=sys.stderr)
        return 2
    budget_ok = assess(skips, budget, allowed)
    return 0 if tests_ok and budget_ok else 1


if __name__ == "__main__":
    sys.exit(main())
