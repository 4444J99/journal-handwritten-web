#!/usr/bin/env python3
"""Report section drift between the repository plan and the Project plan (issue #556).

    python3 tools/plan_sync.py             # list sections present in only one plan
    python3 tools/plan_sync.py --check     # fail when a difference is not allow-listed

The comparison uses Markdown ATX section headings (levels 2 through 6). The title is
not a section. Exact heading text and level identify a section; section bodies are not
compared, so this tool never attempts to reconcile or rewrite the author's statements.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLANS = {"docs_only": "docs/plan.md", "claude_only": "claude/plan.md"}
ALLOW = "tools/plan_sync_allow.json"
HEADING = re.compile(r"^ {0,3}(#{2,6})[ \t]+(.+?)[ \t]*$")
CLOSING_HASHES = re.compile(r"[ \t]+#+$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def sections(path: Path) -> list[str]:
    """Return stable section identifiers, retaining the Markdown heading level.

    Headings inside fenced code blocks are ignored. A closing run of hashes is removed
    only when whitespace separates it from the text (so `## C#` keeps its hash).
    """
    found = []
    fence = None
    for line in path.read_text(encoding="utf-8").splitlines():
        marker = FENCE.match(line)
        if fence:
            if marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence) \
                    and not line.strip().strip(fence[0]):
                fence = None
            continue
        if marker:
            fence = marker.group(1)
            continue
        match = HEADING.match(line)
        if match:
            text = match.group(2)
            text = "" if set(text) == {"#"} else CLOSING_HASHES.sub("", text)
            found.append(f"{'#' * len(match.group(1))} {text.rstrip()}".rstrip())
    return found


def drift(root: Path) -> dict[str, list[str]]:
    # Presence, not occurrence counts: a heading repeated in one plan is not drift
    # when the other plan has it at least once.
    docs = sections(root / PLANS["docs_only"])
    claude = sections(root / PLANS["claude_only"])
    return {
        "docs_only": sorted(set(docs) - set(claude), key=docs.index),
        "claude_only": sorted(set(claude) - set(docs), key=claude.index),
    }


def read_allowlist(root: Path) -> tuple[dict[str, dict[str, str]], list[str]]:
    problems = []
    try:
        raw = json.loads((root / ALLOW).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {side: {} for side in PLANS}, [f"cannot read {ALLOW}: {exc}"]
    allowed = {side: {} for side in PLANS}
    if not isinstance(raw, dict):
        return allowed, [f"{ALLOW} must be a JSON object"]
    for side in PLANS:
        entries = raw.get(side, [])
        if not isinstance(entries, list):
            problems.append(f"{ALLOW}: {side} must be a list")
            continue
        for number, entry in enumerate(entries, 1):
            if not isinstance(entry, dict) or set(entry) != {"section", "reason"}:
                problems.append(f"{ALLOW}: {side} entry {number} needs only section and reason")
                continue
            section, reason = entry["section"], entry["reason"]
            if not isinstance(section, str) or not section.startswith("##"):
                problems.append(f"{ALLOW}: {side} entry {number} has an invalid section")
            elif not isinstance(reason, str) or not reason.strip():
                problems.append(f"{ALLOW}: {side} entry {number} needs a reason")
            elif section in allowed[side]:
                problems.append(f"{ALLOW}: duplicate {side} section: {section}")
            else:
                allowed[side][section] = reason.strip()
    return allowed, problems


def evaluate(root: Path) -> tuple[dict[str, list[str]], dict[str, dict[str, str]], list[str]]:
    differences = drift(root)
    allowed, problems = read_allowlist(root)
    for side, entries in differences.items():
        for section in entries:
            if section not in allowed[side]:
                problems.append(f"unlisted {side} section: {section}")
        for section in allowed[side]:
            if section not in entries:
                problems.append(f"stale allow-list entry (no longer one-sided): {side}: {section}")
    return differences, allowed, problems


def run_check(root: Path = ROOT) -> list[str]:
    return evaluate(Path(root))[2]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    differences, allowed, problems = evaluate(Path(args.root))
    for side, path in PLANS.items():
        other = PLANS["claude_only" if side == "docs_only" else "docs_only"]
        print(f"{path} only (absent from {other}):")
        if not differences[side]:
            print("  (none)")
        for section in differences[side]:
            reason = allowed[side].get(section)
            print(f"  {section}" + (f"  [allowed: {reason}]" if reason else "  [UNLISTED]"))
    if args.check:
        for problem in problems:
            print(f"PLAN-SYNC {problem}", file=sys.stderr)
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
