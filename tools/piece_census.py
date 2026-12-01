#!/usr/bin/env python3
"""How many complete poems there are: the piece catalog counted by kind and status (#10).

    python3 tools/piece_census.py                    # the summary table
    python3 tools/piece_census.py --json FILE        # the same counts as JSON ('-' for stdout)
    python3 tools/piece_census.py --list GROUP       # the ids in one group, one per line

The author asked how many complete poems he has. The answer is a count over the catalog in
studio/data/review.json (`items`: one entry per piece, with its `kind` and `status`). A piece
with several drafts is one entry, so drafts are counted once; the number of pieces with more
than one version is reported beside the groups.

Groups, in this order (every catalog entry falls in exactly one):
    complete-poems    kind 'poem', status 'complete'
    complete-songs    kind 'song lyric', status 'complete'
    drafts-fragments  kind 'poem' or 'song lyric', any other status ('fragment', 'draft-only')
    prose-letters     kind 'prose' or 'letter', any status
    note-pieces       kind 'notes', any status
    non-piece-items   kind 'other': writing on a page that is not a piece (ids start 'x-')
    unrecognised      any other kind; listed so a new kind is seen, never silently dropped

These are the catalog's calls as recorded, not the author's: he has not confirmed them, and the
borderline calls (a final version against drafts, possible pairs, lines that may echo other
sources) are his to settle. The tool reads only ids, kinds, statuses and version page lists. It
never reads or prints poem text (the catalog's `first` field is not touched).

Exit codes: 0 written, 3 the catalog cannot be read, 64 usage.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "studio" / "data" / "review.json"
EXIT_OK, EXIT_STOP, EXIT_USAGE = 0, 3, 64

GROUPS = ("complete-poems", "complete-songs", "drafts-fragments", "prose-letters",
          "note-pieces", "non-piece-items", "unrecognised")
LABELS = {
    "complete-poems": "Complete poems",
    "complete-songs": "Complete song lyrics",
    "drafts-fragments": "Drafts and fragments (poems and songs)",
    "prose-letters": "Prose and letters",
    "note-pieces": "Note pieces",
    "non-piece-items": "Non-piece items on pages",
    "unrecognised": "Unrecognised kind",
}
# the groups that are pieces (everything but the non-piece writing and unknown kinds)
PIECE_GROUPS = GROUPS[:5]


class Stop(Exception):
    """The catalog cannot be read."""


def group_of(kind: str, status: str) -> str:
    if kind == "poem":
        return "complete-poems" if status == "complete" else "drafts-fragments"
    if kind == "song lyric":
        return "complete-songs" if status == "complete" else "drafts-fragments"
    if kind in ("prose", "letter"):
        return "prose-letters"
    if kind == "notes":
        return "note-pieces"
    if kind == "other":
        return "non-piece-items"
    return "unrecognised"


def load_items(path: Path) -> list[dict]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Stop(f"cannot read the catalog {path.name}: {e.__class__.__name__}")
    items = doc.get("items") if isinstance(doc, dict) else None
    if not isinstance(items, list):
        raise Stop(f"{path.name} has no 'items' list")
    out, seen = [], set()
    for i, it in enumerate(items):
        if not isinstance(it, dict) or not isinstance(it.get("id"), str) or not it["id"]:
            raise Stop(f"{path.name} item {i} has no id")
        if it["id"] in seen:
            raise Stop(f"{path.name} names {it['id']} twice")
        seen.add(it["id"])
        versions = it.get("versions") if isinstance(it.get("versions"), list) else []
        out.append({"id": it["id"], "kind": str(it.get("kind") or ""),
                    "status": str(it.get("status") or ""), "versions": len(versions)})
    return out


def census(items: list[dict]) -> dict:
    groups = {g: [] for g in GROUPS}
    for it in items:
        groups[group_of(it["kind"], it["status"])].append(it["id"])
    pieces = [it for it in items if group_of(it["kind"], it["status"]) in PIECE_GROUPS]
    return {
        "source": "studio/data/review.json",
        "entries": len(items),
        "pieces": len(pieces),
        "groups": {g: {"label": LABELS[g], "count": len(ids), "ids": ids} for g, ids in groups.items()},
        "by_kind_status": [{"kind": k, "status": s, "count": n} for (k, s), n in
                           sorted(Counter((it["kind"], it["status"]) for it in items).items())],
        "pieces_with_several_versions": sum(1 for it in pieces if it["versions"] > 1),
        "note": "the catalog's calls, not confirmed by the author; drafts of one piece are counted once",
    }


def table(c: dict) -> str:
    width = max(len(v["label"]) for v in c["groups"].values())
    lines = [f"Piece catalog ({c['source']}): {c['entries']} entries, {c['pieces']} pieces", ""]
    for g in GROUPS:
        v = c["groups"][g]
        if g == "unrecognised" and not v["count"]:
            continue
        lines.append(f"  {v['label']:<{width}}  {v['count']:>4}")
    lines += ["", f"  Pieces with more than one version: {c['pieces_with_several_versions']} (each counted once)",
              "", "  By kind and status:"]
    for row in c["by_kind_status"]:
        lines.append(f"    {row['kind'] or '(none)'} / {row['status'] or '(none)'}: {row['count']}")
    lines += ["", "  " + c["note"].capitalize() + "."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--catalog", type=Path, default=CATALOG, help=argparse.SUPPRESS)
    out = ap.add_mutually_exclusive_group()
    out.add_argument("--json", metavar="FILE", help="write the counts as JSON ('-' for stdout)")
    out.add_argument("--list", metavar="GROUP", choices=GROUPS, help="print the ids in one group")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return EXIT_OK if e.code == 0 else EXIT_USAGE
    try:
        c = census(load_items(args.catalog))
    except Stop as e:
        print(f"piece_census: {e}", file=sys.stderr)
        return EXIT_STOP
    if args.list:
        sys.stdout.write("".join(i + "\n" for i in c["groups"][args.list]["ids"]))
    elif args.json:
        text = json.dumps(c, indent=2, ensure_ascii=False) + "\n"
        if args.json == "-":
            sys.stdout.write(text)
        else:
            Path(args.json).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(table(c))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
