#!/usr/bin/env python3
"""Uncertain and illegible readings: the one marking, its check and its counts (JHW #280).

A transcription marks a reading it cannot settle inline, in the line's own text, with
one of two forms (docs/uncertain-readings.md):

    [[?]]            illegible: something is written here that cannot be read
    [[? reading]]    uncertain: the reading given is the best one, but not certain

Exactly one space follows the ``?`` of an uncertain reading, and the reading has no
leading or trailing space and is not empty. An uncertain reading may hold struck or
inserted text (``[[struck: ..]]``, ``[[ins: ..]]``) but never another ``[[?``. A
``[[?]]`` may sit inside struck or inserted text; ``[[struck: ?]]`` and ``[[ins: ?]]`` are its
short form there (an illegible struck or inserted passage) and count as illegible.

Anything else that looks like an uncertainty mark is refused by ``python3 tools/check.py``:
``[[?x]]`` (no space), ``[[?  x]]``, ``[[? ]]``, ``[[? x ]]``, ``[[ ?]]``, an unclosed
``[[?``, a nested uncertain reading, and the bracket forms ``[?]``, ``[illegible]``,
``[unclear]``, ``[[illegible``, ``[[unclear``.

The per-page ``u`` notes of the machine transcription (prose beside the text, e.g. which
letters a word resembles) are review notes, not a marking of the text; they are not
counted here (docs/uncertain-readings.md says why they are not converted).

    python3 tools/uncertain_readings.py check
    python3 tools/uncertain_readings.py report [--json] [--pieces p001,p002]

``report`` counts, per piece, the marks in the text the piece currently reads: the
author's correction where the canonical review is a current correction, else the machine
reading. Read-only; deterministic.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CANONICAL = Path("source/canonical.json")
REVIEW = Path("studio/data/review.json")
READER = Path("site/data/j.json")

KINDS = ("illegible", "uncertain")
# Bracket forms that other transcription conventions use; this repository uses none of them.
FOREIGN = re.compile(r"(?<!\[)\[\?\](?!\])|\[illegible\]|\[unclear\]|\[\[\s*(?:illegible|unclear)|\[\[\s+\?")


def _close(s: str, i: int) -> int:
    """Index of the ``]]`` closing the ``[[`` at ``i``, or -1 when it is never closed."""
    j, d = i + 2, 1
    while j < len(s):
        if s.startswith("[[", j):
            d += 1
            j += 2
        elif s.startswith("]]", j):
            d -= 1
            if d == 0:
                return j
            j += 2
        else:
            j += 1
    return -1


def scan(s: str, inside_uncertain: bool = False):
    """(marks, problems) for one text. marks: [{"kind", "reading"}] in reading order."""
    marks, problems = [], []
    i = 0
    while i < len(s):
        if not s.startswith("[[", i):
            i += 1
            continue
        j = _close(s, i)
        if j < 0:
            if s.startswith("[[?", i):
                problems.append("unclosed [[?")
            break
        inner = s[i + 2:j]
        if inner.startswith("?"):
            if inside_uncertain:
                problems.append("an uncertain reading inside an uncertain reading")
            if inner == "?":
                marks.append({"kind": "illegible", "reading": None})
            elif inner.startswith("? ") and len(inner) > 2 and inner[2:] == inner[2:].strip():
                reading = inner[2:]
                marks.append({"kind": "uncertain", "reading": reading})
                sub_marks, sub_problems = scan(reading, True)
                marks += sub_marks
                problems += sub_problems
            else:
                # never echo the text: a problem names the kind of fault only (location comes from the caller)
                problems.append("malformed uncertainty mark: use [[?]] or [[? reading]]")
        else:
            m = re.match(r"^(struck|ins):\s?", inner)
            if m and inner[m.end():] == "?":
                # [[struck: ?]] / [[ins: ?]]: an illegible struck or inserted passage (the short form)
                marks.append({"kind": "illegible", "reading": None})
            elif m:
                sub_marks, sub_problems = scan(inner[m.end():], inside_uncertain)
                marks += sub_marks
                problems += sub_problems
        i = j + 2
    if not inside_uncertain:
        for m in FOREIGN.finditer(s):
            problems.append("foreign uncertainty form: use [[?]] or [[? reading]]")
    return marks, problems


def marks(s: str) -> list[dict]:
    return scan(s or "")[0]


def problems(s: str) -> list[str]:
    return scan(s or "")[1]


def counts(texts) -> dict:
    """{"illegible": n, "uncertain": n, "total": n} over an iterable of texts."""
    out = {"illegible": 0, "uncertain": 0}
    for t in texts:
        for m in marks(t):
            out[m["kind"]] += 1
    out["total"] = out["illegible"] + out["uncertain"]
    return out


# ------------------------------------------------------------------ repository

def current_text(reviews: dict, line: dict) -> str:
    """The text a line reads now: a current correction, else the machine reading (tools/prosody.py rule)."""
    rv = reviews.get(line["id"])
    original = line.get("originalText") or ""
    if isinstance(rv, dict) and rv.get("original") == original and rv.get("status") == "corrected" \
            and isinstance(rv.get("text"), str):
        return rv["text"]
    return original


def piece_line_ids(canon: dict) -> dict:
    """piece id -> its line ids across every version, in version and page order, each once."""
    blocks = {b["id"]: b for b in canon["blocks"]}
    out = {}
    for v in canon["versions"]:
        ids = out.setdefault(v["pieceId"], [])
        for member in v.get("members") or []:
            for bid in member.get("blockIds") or []:
                for lid in blocks[bid]["lineIds"]:
                    if lid not in ids:
                        ids.append(lid)
    return out


def report(canon: dict, pieces=None) -> list[dict]:
    """Per piece: line count and the marks in its current text, in canonical piece order."""
    lines = {ln["id"]: ln for ln in canon["lines"]}
    reviews = (canon.get("reviews") or {}).get("current") or {}
    by_piece = piece_line_ids(canon)
    order = [p["id"] for p in canon["pieces"]]
    rows = []
    for pid in order:
        if pieces and pid not in pieces:
            continue
        ids = by_piece.get(pid, [])
        texts = [current_text(reviews, lines[i]) for i in ids]
        c = counts(texts)
        rows.append({"piece": pid, "lines": len(ids), "illegible": c["illegible"],
                     "uncertain": c["uncertain"], "total": c["total"],
                     "linesWithMarks": sum(1 for t in texts if marks(t))})
    return rows


def _texts(root: Path):
    """(where, text) for every transcription text the repository holds."""
    canon_path = root / CANONICAL
    if canon_path.is_file():
        canon = json.loads(canon_path.read_text(encoding="utf-8"))
        for ln in canon["lines"]:
            yield f"{CANONICAL} line {ln['id']}", ln.get("originalText") or ""
            if ln.get("readerOriginalText") not in (None, ln.get("originalText")):
                yield f"{CANONICAL} line {ln['id']} (reader)", ln["readerOriginalText"]
        for lid, rv in ((canon.get("reviews") or {}).get("current") or {}).items():
            if isinstance(rv, dict) and isinstance(rv.get("text"), str):
                yield f"{CANONICAL} review {lid}", rv["text"]
    review_path = root / REVIEW
    if review_path.is_file():
        data = json.loads(review_path.read_text(encoding="utf-8"))
        for pg in data.get("pages", []):
            for b in pg.get("blocks", []):
                for ln in b.get("lines", []):
                    yield f"{REVIEW} line {ln['id']}", ln.get("tx") or ""
    reader_path = root / READER
    if reader_path.is_file():
        data = json.loads(reader_path.read_text(encoding="utf-8"))
        for pg in data.get("pages", []):
            for bi, b in enumerate(pg.get("B") or []):
                for li, t in enumerate(b.get("L") or []):
                    yield f"{READER} {pg['id']} block {bi} line {li + 1}", t
        for lid, t in (data.get("acceptedReadings") or {}).items():
            if isinstance(t, str):
                yield f"{READER} accepted reading {lid}", t


def check(root: Path) -> list[str]:
    """Problems for tools/check.py: every uncertainty mark in the repository's texts is well formed.
    Locations only; the text itself is never printed."""
    out = []
    for where, text in _texts(Path(root)):
        for p in problems(text):
            out.append(f"{where}: {p}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="every uncertainty mark is well formed")
    r = sub.add_parser("report", help="uncertain and illegible readings per piece")
    r.add_argument("--json", action="store_true")
    r.add_argument("--pieces", help="comma-separated piece ids")
    a = ap.parse_args(argv)
    root = Path(a.root)
    if a.cmd == "check":
        found = check(root)
        for p in found:
            print(p)
        print(f"uncertain readings: {len(found)} problem(s)")
        return 1 if found else 0
    canon = json.loads((root / CANONICAL).read_text(encoding="utf-8"))
    rows = report(canon, set(a.pieces.split(",")) if a.pieces else None)
    if a.json:
        sys.stdout.write(json.dumps(rows, indent=1) + "\n")
        return 0
    tot = {k: sum(r[k] for r in rows) for k in ("illegible", "uncertain", "total")}
    print(f"{tot['total']} marks in {sum(1 for r in rows if r['total'])} of {len(rows)} pieces "
          f"({tot['uncertain']} uncertain, {tot['illegible']} illegible)")
    for row in rows:
        if row["total"]:
            print(f"{row['piece']}  {row['uncertain']} uncertain  {row['illegible']} illegible  "
                  f"in {row['linesWithMarks']} of {row['lines']} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
