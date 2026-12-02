#!/usr/bin/env python3
"""Progress toward 100 full poems, with every earlier version kept behind the newest (#63).

    python3 tools/hundred_goal.py                    # the progress table
    python3 tools/hundred_goal.py --json FILE        # the same report as JSON ('-' for stdout)
    python3 tools/hundred_goal.py --list GROUP       # the piece ids in one group, one per line

The author set the goal (2026-10-24, #63; restated 2026-11-28, #200): 100 full, finished poems,
made by editing the journal poems and writing new ones, with every edit and revision kept as a
version behind the newest. On 2026-11-25 the corpus became multi-lane and unbounded, so 100 is a
goal to reach, not a ceiling on piece identities: this report counts toward it and never caps or
numbers anything.

Inputs (ids, kinds, statuses and version membership only; poem text is never read):
    studio/data/review.json   `items`: each piece's catalog `kind` and `status`
    source/canonical.json     each piece's versions and the pages they sit on; a page whose
                              `origin` is 'preserved-existing-page' is a journal page, any other
                              origin is a later page (a new handwritten version, staged by
                              `tools/source_foundation.py ingest-photo`)

Groups (pieces of kind 'poem'; every one falls in exactly one):
    full-journal         status 'complete', has a journal version
    full-new             status 'complete', no journal version (a new poem)
    revising-fragments   not complete, has a journal version and at least one later version
    journal-fragments    not complete, journal versions only
    new-in-progress      not complete, no journal version
Full poems = full-journal + full-new; still needed = max(0, 100 - full poems).

Layer check: the author asked that earlier versions stay behind the newer ones, down to the
journal page. A piece fails the check when a later version is ordered below (before) one of its
journal versions, or when a piece that has later versions has lost every journal version while
the catalog still lists a journal page for it. Failures are listed and the exit code is 2.

'complete' is the catalog's call, not the author's: which version is final, and when a
fragment has become a full poem, are his to decide. Song lyrics are reported beside the goal and
not counted in it.

Exit codes: 0 written, 2 the layer check failed, 3 an input cannot be read, 64 usage.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "studio" / "data" / "review.json"
CANONICAL = ROOT / "source" / "canonical.json"
GOAL = 100
JOURNAL_ORIGIN = "preserved-existing-page"
EXIT_OK, EXIT_LAYERS, EXIT_STOP, EXIT_USAGE = 0, 2, 3, 64

GROUPS = ("full-journal", "full-new", "revising-fragments", "journal-fragments", "new-in-progress")
LABELS = {
    "full-journal": "Full poems from the journal",
    "full-new": "Full new poems",
    "revising-fragments": "Fragments with a later version over the journal page",
    "journal-fragments": "Fragments and drafts, journal page only",
    "new-in-progress": "New poems not yet complete",
}


class Stop(Exception):
    """An input cannot be read."""


def _load(path: Path) -> dict:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Stop(f"cannot read {path.name}: {e.__class__.__name__}")
    if not isinstance(doc, dict):
        raise Stop(f"{path.name} is not a JSON object")
    return doc


def load_catalog(path: Path) -> dict[str, dict]:
    items = _load(path).get("items")
    if not isinstance(items, list):
        raise Stop(f"{path.name} has no 'items' list")
    out: dict[str, dict] = {}
    for i, it in enumerate(items):
        if not isinstance(it, dict) or not isinstance(it.get("id"), str) or not it["id"]:
            raise Stop(f"{path.name} item {i} has no id")
        if it["id"] in out:
            raise Stop(f"{path.name} names {it['id']} twice")
        pages = [v.get("page") for v in it.get("versions") or [] if isinstance(v, dict)]
        out[it["id"]] = {"kind": str(it.get("kind") or ""), "status": str(it.get("status") or ""),
                         "pages": [p for p in pages if isinstance(p, str)]}
    return out


def load_layers(path: Path) -> dict[str, list[str]]:
    """{piece id: ['journal' | 'later', ...] in stack order, earliest first}."""
    doc = _load(path)
    try:
        origin = {p["id"]: p.get("origin") for p in doc["pages"]}
        versions = {v["id"]: v for v in doc["versions"]}
        out = {}
        for piece in doc["pieces"]:
            layers = []
            version_ids = piece["versionIds"]
            # With no reader.st the stack is chronological: newest version on top.
            stack = piece.get("reader", {}).get("st", list(reversed(range(len(version_ids)))))
            if (not isinstance(stack, list) or len(set(stack)) != len(stack)
                    or any(not isinstance(i, int) or i < 0 or i >= len(version_ids) for i in stack)):
                raise Stop(f"{path.name} piece {piece.get('id')} has an invalid reader stack")
            stack = [i for i in range(len(version_ids)) if i not in stack] + stack
            for vi in reversed(stack):  # reader.st is top first; this report describes bottom first
                vid = version_ids[vi]
                pages = [m["pageId"] for m in versions[vid]["members"]]
                journal = bool(pages) and all(origin.get(p) == JOURNAL_ORIGIN for p in pages)
                layers.append("journal" if journal else "later")
            out[piece["id"]] = layers
    except (KeyError, TypeError) as e:
        raise Stop(f"{path.name} is missing piece, version or page structure ({e.__class__.__name__})")
    return out


def group_of(complete: bool, layers: list[str]) -> str:
    journal, later = "journal" in layers, "later" in layers
    if complete:
        return "full-journal" if journal else "full-new"
    if not journal:
        return "new-in-progress"
    return "revising-fragments" if later else "journal-fragments"


def layer_problem(layers: list[str], catalog_pages: list[str], journal_pages: set[str]) -> str | None:
    if "journal" in layers and "later" in layers:
        first_later = layers.index("later")
        if any(l == "journal" for l in layers[first_later:]):
            return "a later version sits below a journal version"
    if "later" in layers and "journal" not in layers and any(p in journal_pages for p in catalog_pages):
        return "the journal version is no longer in the stack"
    return None


def report(catalog: dict[str, dict], layers: dict[str, list[str]], journal_pages: set[str]) -> dict:
    groups = {g: [] for g in GROUPS}
    songs_complete, problems = [], []
    for pid, item in catalog.items():
        if item["kind"] == "song lyric" and item["status"] == "complete":
            songs_complete.append(pid)
        if item["kind"] != "poem":
            continue
        # a piece the catalog lists but the canonical source does not carry is treated as journal-only
        stack = layers.get(pid, ["journal"])
        groups[group_of(item["status"] == "complete", stack)].append(pid)
        problem = layer_problem(stack, item["pages"], journal_pages)
        if problem:
            problems.append({"piece": pid, "problem": problem})
    for pid, stack in layers.items():
        if pid not in catalog:
            problems.append({"piece": pid, "problem": "in the canonical source but not in the catalog"})
    full = len(groups["full-journal"]) + len(groups["full-new"])
    return {
        "goal": GOAL,
        "sources": ["studio/data/review.json", "source/canonical.json"],
        "full_poems": full,
        "still_needed": max(0, GOAL - full),
        "groups": {g: {"label": LABELS[g], "count": len(ids), "ids": ids} for g, ids in groups.items()},
        "complete_song_lyrics_not_counted": len(songs_complete),
        "layer_problems": problems,
        "note": "'complete' is the catalog's call, not confirmed by the author; which version is final is his",
    }


def table(r: dict) -> str:
    width = max(len(v) for v in LABELS.values())
    g = r["groups"]
    lines = [f"Goal: {r['goal']} full poems (#63)", "",
             f"  {'Full poems now':<{width}}  {r['full_poems']:>4}",
             f"  {'Still needed':<{width}}  {r['still_needed']:>4}", ""]
    for key in GROUPS:
        lines.append(f"  {g[key]['label']:<{width}}  {g[key]['count']:>4}")
    lines += ["", f"  Complete song lyrics, not counted in the goal: {r['complete_song_lyrics_not_counted']}"]
    if r["layer_problems"]:
        lines += ["", "  Layer check FAILED (earlier versions must stay behind the newest):"]
        lines += [f"    {p['piece']}: {p['problem']}" for p in r["layer_problems"]]
    else:
        lines += ["", "  Layer check: every journal version sits below the later versions of its piece."]
    lines += ["", "  " + r["note"][0].upper() + r["note"][1:] + "."]
    return "\n".join(lines) + "\n"


def build(catalog_path: Path = CATALOG, canonical_path: Path = CANONICAL) -> dict:
    catalog = load_catalog(catalog_path)
    layers = load_layers(canonical_path)
    doc = _load(canonical_path)
    journal_pages = {p["id"] for p in doc.get("pages", []) if p.get("origin") == JOURNAL_ORIGIN}
    return report(catalog, layers, journal_pages)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--catalog", type=Path, default=CATALOG, help=argparse.SUPPRESS)
    ap.add_argument("--canonical", type=Path, default=CANONICAL, help=argparse.SUPPRESS)
    out = ap.add_mutually_exclusive_group()
    out.add_argument("--json", metavar="FILE", help="write the report as JSON ('-' for stdout)")
    out.add_argument("--list", metavar="GROUP", choices=GROUPS, help="print the piece ids in one group")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return EXIT_OK if e.code == 0 else EXIT_USAGE
    try:
        r = build(args.catalog, args.canonical)
    except Stop as e:
        print(f"hundred_goal: {e}", file=sys.stderr)
        return EXIT_STOP
    if args.list:
        sys.stdout.write("".join(i + "\n" for i in r["groups"][args.list]["ids"]))
    elif args.json:
        text = json.dumps(r, indent=2, ensure_ascii=False) + "\n"
        if args.json == "-":
            sys.stdout.write(text)
        else:
            Path(args.json).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(table(r))
    return EXIT_LAYERS if r["layer_problems"] else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
