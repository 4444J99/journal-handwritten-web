#!/usr/bin/env python3
"""Create chat-record scaffolds and resolve README table conflicts (issue #646).

    python3 tools/chat_record.py new SLUG --date YYYY-MM-DD
    python3 tools/chat_record.py resolve

`new` writes docs/chats/YYYY-MM-DD-SLUG.md and inserts its row in the newest-first chat table.
`resolve` repairs docs/chats/README.md after a Git conflict in that table. It keeps each record row
once (identity is the linked record filename), including rows stranded outside the table, and
refuses conflict markers whose contents are not chat-table rows. Neither command stages files.

Exit status: 0 done; 1 refused because an input or README is invalid; 2 filesystem error; 64 usage.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = "| Date | Chat | Status |"
SEPARATOR = "|---|---|---|"
ROW = re.compile(
    r"^\| (\d{4}-\d{2}-\d{2}) \| \[([^\]]+)\]\((\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*\.md)\) \| (.*) \|$"
)
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
START, BASE, MID, END = "<<<<<<<", "|||||||", "=======", ">>>>>>>"


class Refused(ValueError):
    pass


def table_separator(lines: list[str]) -> int:
    matches = [i for i, line in enumerate(lines) if line == SEPARATOR and i and lines[i - 1] == HEADER]
    if len(matches) != 1:
        raise Refused("docs/chats/README.md must contain exactly one chat table")
    return matches[0]


def record_name(row: str) -> str:
    match = ROW.fullmatch(row)
    if not match:
        raise Refused(f"not a chat-record row: {row!r}")
    return match.group(3)


def insert_row(text: str, row: str) -> str:
    lines = text.splitlines()
    sep = table_separator(lines)
    date = ROW.fullmatch(row).group(1)
    at = sep + 1
    while at < len(lines) and ROW.fullmatch(lines[at]):
        if ROW.fullmatch(lines[at]).group(1) <= date:
            break
        at += 1
    lines.insert(at, row)
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


def scaffold(date: str, slug: str) -> str:
    return f"""# Chat record: {slug}

Date: {date} (America/New_York).

## Produced

- Session record created.

## Author decisions

None stated in this session.

## Plan / next steps

- No next step recorded.

## Status

Work in progress.
"""


def new(root: Path, slug: str, date: str) -> tuple[Path, Path]:
    if not SLUG.fullmatch(slug):
        raise Refused("SLUG must contain only lowercase letters, digits, and single or repeated hyphens")
    try:
        dt.date.fromisoformat(date)
    except ValueError as exc:
        raise Refused("--date must be a real date in YYYY-MM-DD form") from exc
    chats = root / "docs" / "chats"
    record = chats / f"{date}-{slug}.md"
    readme = chats / "README.md"
    if record.exists():
        raise Refused(f"{record.relative_to(root)} already exists")
    old = readme.read_text(encoding="utf-8")
    row = f"| {date} | [Chat record: {slug}]({record.name}) | Work in progress. |"
    updated = insert_row(old, row)
    record.write_text(scaffold(date, slug), encoding="utf-8")
    readme.write_text(updated, encoding="utf-8")
    return record, readme


def conflict_rows(lines: list[str]) -> tuple[list[str], set[int]]:
    """Return rows from both conflict sides and indexes occupied by marker blocks."""
    rows: list[str] = []
    occupied: set[int] = set()
    i = 0
    while i < len(lines):
        if not lines[i].startswith(START):
            i += 1
            continue
        begin, state = i, "ours"
        i += 1
        saw_mid = False
        while i < len(lines) and not lines[i].startswith(END):
            line = lines[i]
            if line.startswith(BASE):
                state = "base"
            elif line == MID:
                state, saw_mid = "theirs", True
            elif line.startswith((START, END)):
                raise Refused("nested or malformed conflict markers")
            elif line.strip() and not ROW.fullmatch(line):
                raise Refused("conflict is not confined to chat-table rows")
            elif state != "base" and ROW.fullmatch(line):
                rows.append(line)
            i += 1
        if i == len(lines) or not saw_mid:
            raise Refused("incomplete conflict markers")
        occupied.update(range(begin, i + 1))
        i += 1
    if not occupied:
        raise Refused("docs/chats/README.md has no conflict markers")
    # Any marker left over was not the start of a valid block.
    for i, line in enumerate(lines):
        if i not in occupied and line.startswith((BASE, MID, END)):
            raise Refused("incomplete conflict markers")
    return rows, occupied


def resolved(text: str) -> str:
    lines = text.splitlines()
    sep = table_separator(lines)
    rows, occupied = conflict_rows(lines)
    if min(occupied) <= sep or any(
        i not in occupied and lines[i].strip() and not ROW.fullmatch(lines[i])
        for i in range(sep + 1, max(occupied))
    ):
        raise Refused("conflict is outside the chat table")

    # Existing rows, including accidentally stranded rows, are part of the same set.
    all_rows = [line for i, line in enumerate(lines) if i not in occupied and ROW.fullmatch(line)] + rows
    unique: dict[str, str] = {}
    for row in all_rows:
        unique.setdefault(record_name(row), row)

    # The table is newest-first. Sorting only by date is deliberately stable so
    # rows from the same day retain their order from the unaffected table and
    # then from the conflict sides.
    ordered = sorted(unique.values(), key=lambda row: ROW.fullmatch(row).group(1), reverse=True)

    clean = [line for i, line in enumerate(lines) if i not in occupied and not ROW.fullmatch(line)]
    clean_sep = table_separator(clean)
    clean[clean_sep + 1:clean_sep + 1] = ordered
    return "\n".join(clean) + ("\n" if text.endswith("\n") else "")


def resolve(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    path.write_text(resolved(text), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("new")
    create.add_argument("slug")
    create.add_argument("--date", required=True)
    sub.add_parser("resolve")
    try:
        args = parser.parse_args(argv)
        if args.command == "new":
            paths = new(args.root, args.slug, args.date)
            print("\n".join(str(p.relative_to(args.root)) for p in paths))
        else:
            path = args.root / "docs" / "chats" / "README.md"
            resolve(path)
            print(path.relative_to(args.root))
        return 0
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
