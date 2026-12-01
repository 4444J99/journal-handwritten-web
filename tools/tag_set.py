#!/usr/bin/env python3
"""The tag set for a piece, from its metadata only (journal-handwritten-web #287, following #207).

Tags are never written by hand per post and never invented: each comes from one metadata value
looked up in the vocabulary, release/facsimile/tags.json. The facets are read in a fixed order,

    form        the page's stanza shape (source/prosody/<page>.json lines_per_stanza.kind)
    meter       the page's metre guess and length (source/prosody/<page>.json metre)
    discipline  the piece's kind (studio/data/review.json)
    genre       the piece's kind, a second map (studio/data/review.json)
    medium      the set's medium (release/facsimile/set-C.json object.medium)
    notebook    the set's source (release/facsimile/set-C.json object.source)

and each value with an entry in that facet's map gives its tag. The result is de-duplicated, in
facet order, never holds a forbidden tag (#versforms), and is cut at `max` (five, Instagram's limit
and the lighter gate's). A facsimile package carries the tags of the pieces on its page
(page_tags(), used by tools/facsimile_post.py and tools/deposit.py); `report` lists every piece with
fewer than `min` tags and the facets that gave none.

    python3 tools/tag_set.py piece p001         # one piece's tags
    python3 tools/tag_set.py page diary1        # a page's tags (what its package carries)
    python3 tools/tag_set.py report [--json FILE]
    python3 tools/tag_set.py check              # the vocabulary file is valid (exit 2 when not)

Deterministic: the same inputs give the same tags in the same order. No poem text is read.
Exit codes: 0 done, 2 the vocabulary is invalid, 64 usage error or unknown piece or page.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_gate as gate  # noqa: E402
import prosody  # noqa: E402

VOCAB_FILE = ROOT / "release" / "facsimile" / "tags.json"
SCHEMA = "versforms.tag-vocabulary.v1"
FACETS = ("form", "meter", "discipline", "genre", "medium", "notebook")
TAG_RE = re.compile(r"^#[a-z0-9]+$")


class Invalid(ValueError):
    pass


# ------------------------------------------------------------------ the vocabulary

def problems(doc) -> list[str]:
    """Every way the vocabulary document breaks the rules (empty when it is valid)."""
    if not isinstance(doc, dict):
        return ["the vocabulary is not a JSON object"]
    out = []
    if doc.get("schema") != SCHEMA:
        out.append(f"schema is not {SCHEMA}")
    mx, mn = doc.get("max"), doc.get("min")
    if not isinstance(mx, int) or isinstance(mx, bool) or not 1 <= mx <= gate.TAGS_MAX:
        out.append(f"max is not a whole number from 1 to {gate.TAGS_MAX}")
    if not isinstance(mn, int) or isinstance(mn, bool) or mn < 0 or (isinstance(mx, int) and mn > mx):
        out.append("min is not a whole number from 0 to max")
    forbidden = doc.get("forbidden")
    if not isinstance(forbidden, list) or not all(isinstance(t, str) for t in forbidden):
        out.append("forbidden is not a list of tags")
        forbidden = []
    missing = sorted(t for t in gate.FORBIDDEN_TAGS if t not in {f.lower() for f in forbidden})
    if missing:
        out.append("forbidden must name " + ", ".join(missing))
    facets = doc.get("facets")
    if not isinstance(facets, list):
        return out + ["facets is not a list"]
    names = [f.get("facet") if isinstance(f, dict) else None for f in facets]
    if tuple(names) != FACETS:
        out.append("facets are not " + ", ".join(FACETS) + ", in that order")
    for i, f in enumerate(facets):
        if not isinstance(f, dict):
            continue
        where = f"facets[{i}] ({f.get('facet')})"
        if not isinstance(f.get("source"), str) or not f["source"].strip():
            out.append(f"{where}: source is missing")
        m = f.get("map")
        if not isinstance(m, dict):
            out.append(f"{where}: map is not an object")
            continue
        for value, tag in m.items():
            if not isinstance(tag, str) or not TAG_RE.match(tag):
                out.append(f"{where}: {value!r} maps to {tag!r}, not a tag of # and lower-case letters or digits")
            elif tag in {t.lower() for t in forbidden}:
                out.append(f"{where}: {value!r} maps to the forbidden tag {tag}")
    return out


def load_vocab(path: Path | None = None) -> dict:
    """The vocabulary (default release/facsimile/tags.json), refused (Invalid) when unreadable or when
    it breaks a rule."""
    path = VOCAB_FILE if path is None else path
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Invalid(f"cannot read {Path(path).name}: {e}")
    found = problems(doc)
    if found:
        raise Invalid(f"{Path(path).name}: " + "; ".join(found))
    return doc


# ------------------------------------------------------------------ deriving

def derive(values: dict, vocab: dict) -> list[str]:
    """Tags for metadata `values` ({facet: [value, ...]}): facet order, then value order, each value
    looked up in its facet's map; de-duplicated; forbidden tags never; at most vocab["max"]."""
    forbidden = {t.lower() for t in vocab["forbidden"]}
    maps = {f["facet"]: f["map"] for f in vocab["facets"]}
    out = []
    for facet in FACETS:
        for v in values.get(facet) or []:
            tag = maps[facet].get(v) if isinstance(v, str) else None
            if tag is None or tag.lower() in forbidden or tag in out:
                continue
            if len(out) >= vocab["max"]:
                return out
            out.append(tag)
    return out


def empty_facets(values: dict, vocab: dict) -> list[str]:
    """The facets that gave no tag for these values (for the report)."""
    maps = {f["facet"]: f["map"] for f in vocab["facets"]}
    return [f for f in FACETS if not any(isinstance(v, str) and v in maps[f] for v in values.get(f) or [])]


def _uniq(xs) -> list:
    out = []
    for x in xs:
        if x is not None and x not in out:
            out.append(x)
    return out


def page_measures(inp, page_id: str) -> dict:
    """form and meter values of one page, from its prosody file; none when the file is missing or stale."""
    try:
        doc = prosody.for_page(inp.root, inp.canon, inp.reviews, page_id)
    except prosody.Refused:
        return {"form": [], "meter": []}
    m = doc.get("metre") or {}
    meter = " ".join(x for x in (m.get("guess"), m.get("length")) if x) or None
    return {"form": _uniq([(doc.get("lines_per_stanza") or {}).get("kind")]), "meter": _uniq([meter])}


def set_values(inp) -> dict:
    o = inp.set.get("object") or {}
    return {"medium": _uniq([o.get("medium")]), "notebook": _uniq([o.get("source")])}


def _values(inp, items: list[dict], pages: list[str]) -> dict:
    measures = [page_measures(inp, p) for p in pages]
    kinds = _uniq(it.get("kind") for it in items)
    vals = {"form": _uniq(v for m in measures for v in m["form"]),
            "meter": _uniq(v for m in measures for v in m["meter"]),
            "discipline": kinds, "genre": kinds}
    vals.update(set_values(inp))
    return vals


def piece_values(inp, piece_id: str) -> dict:
    """The metadata a piece's tags come from: its kind, the stanza shape and metre of every page it
    is written on (in notebook order), and the set's medium and source."""
    items = [it for it in inp.items if it["id"] == piece_id]
    if not items:
        raise KeyError(f"unknown piece {piece_id}")
    on = {v["page"] for v in items[0]["versions"]}
    return _values(inp, items, [p for p in inp.order if p in on])


def page_values(inp, page_id: str) -> dict:
    """The metadata a page's package tags come from: every piece written on it (in id order), that
    page's stanza shape and metre, and the set's medium and source."""
    if page_id not in inp.pages:
        raise KeyError(f"unknown page {page_id}")
    items = sorted(inp.items_on(page_id), key=lambda it: it["id"])
    return _values(inp, items, [page_id])


def piece_tags(inp, piece_id: str, vocab: dict | None = None) -> list[str]:
    return derive(piece_values(inp, piece_id), vocab or load_vocab(inp.root / "release" / "facsimile" / VOCAB_FILE.name))


def page_tags(inp, page_id: str, vocab: dict | None = None) -> list[str]:
    """The tags a page's facsimile package carries: the one function the package commands use."""
    return derive(page_values(inp, page_id), vocab or load_vocab(inp.root / "release" / "facsimile" / VOCAB_FILE.name))


def report(inp, vocab: dict) -> dict:
    """Every piece with fewer than vocab["min"] tags, in review.json order, with the facets that gave none."""
    short = []
    for it in inp.items:
        vals = piece_values(inp, it["id"])
        tags = derive(vals, vocab)
        if len(tags) < vocab["min"]:
            short.append({"piece": it["id"], "kind": it.get("kind"), "tags": tags, "count": len(tags),
                          "empty": empty_facets(vals, vocab)})
    return {"min": vocab["min"], "max": vocab["max"], "pieces": len(inp.items), "short": short}


def report_text(r: dict) -> str:
    lines = [f"{s['piece']:<12} {s['count']} tag(s)  {' '.join(s['tags']) or '-'}  none from: {', '.join(s['empty'])}"
             for s in r["short"]]
    lines.append(f"{len(r['short'])} of {r['pieces']} pieces have fewer than {r['min']} tags")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ command line

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("piece", help="one piece's tags").add_argument("piece")
    sub.add_parser("page", help="a page's tags (what its package carries)").add_argument("page")
    r = sub.add_parser("report", help="pieces with fewer than the minimum number of tags")
    r.add_argument("--json", type=Path, help="also write the report here")
    sub.add_parser("check", help="validate the vocabulary file")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        vocab = load_vocab()
    except Invalid as e:
        print(f"invalid: {e}", file=sys.stderr)
        return 2
    if args.cmd == "check":
        print("OK")
        return 0
    import facsimile_post as fp
    inp = fp.Inputs(ROOT, None)
    try:
        if args.cmd == "piece":
            print(" ".join(piece_tags(inp, args.piece, vocab)))
            return 0
        if args.cmd == "page":
            print(" ".join(page_tags(inp, args.page, vocab)))
            return 0
    except KeyError as e:
        print(f"refused: {e.args[0]}", file=sys.stderr)
        return 64
    res = report(inp, vocab)
    print(report_text(res), end="")
    if args.json:
        args.json.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
