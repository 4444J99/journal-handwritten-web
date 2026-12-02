#!/usr/bin/env python3
"""Deterministic token-level diff between two variorum strata (JHW #198, step 4).

Compares a parent stratum's AST with a child stratum's AST (both built by
``tools/variorum_ast.py``) and classifies every change at the word level
(``W[nn]``), with a morpheme-level (``.m[nn]``) breakdown when a one-for-one
word substitution has morphemes on both sides. This is the
``diff_from_parent_json`` field of ``docs/integration/variorum-ast-store.md``:
a cached, reproducible record of what changed between strata, on which human
apparatus notes are layered. It carries no commentary of its own.

Operations, in reading order of the parent (``at`` is the index of the
parent word where the operation starts, counting words across the whole
piece from 0; an insertion's ``at`` is the parent word it precedes):

    substitute    parent words replaced by child words
    insert        child words with no parent counterpart
    delete        parent words with no child counterpart
    repunctuate   the same word on both sides with different attached punctuation

Words are matched on their text (``difflib.SequenceMatcher`` with autojunk
off, so the result depends only on the two word sequences). Lines and
stanzas are not compared directly: a word that moves to another line keeps
its match and both coordinates are recorded, so relineation is visible as
differing ``parent`` / ``child`` coordinates on ``equal`` words
(``relined`` counts them).

    python3 tools/variorum_diff.py --piece p001 --parent-version p001-diary1-0 --version p001-diary62a-0
    python3 tools/variorum_diff.py --parent-ast r0.json --child-ast r1.json [--embed child-with-diff.json]
"""
import argparse
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import variorum_ast  # noqa: E402

SCHEMA = "versforms.variorum-diff.v1"
OPS = ("substitute", "insert", "delete", "repunctuate")


class DiffError(ValueError):
    """The two ASTs cannot be compared as parent and child."""


def flatten(ast):
    """Word units in reading order: dicts with coord, text, punct, morphemes."""
    out = []
    for line in ast.get("lines", []):
        leading = line.get("leading_punct", "")
        if isinstance(leading, list):
            leading = "".join(p.get("g", "") if isinstance(p, dict) else str(p) for p in leading)
        words = line.get("words", [])
        for wi, word in enumerate(words):
            out.append({
                "coord": word["coord"],
                "line_id": line["id"],
                "text": word["text"],
                "punct": (leading if wi == 0 else "")
                         + "".join(p["g"] for p in word.get("punct", [])),
                "morphemes": list(word.get("morphemes") or []),
            })
    return out


def _morpheme_text(m):
    return m.get("text", m.get("g", "")) if isinstance(m, dict) else str(m)


def morpheme_ops(parent_word, child_word):
    """Morpheme-level ops for one substituted word, or None when either side
    is unenriched (an empty morpheme list means "not enriched")."""
    a = [_morpheme_text(m) for m in parent_word["morphemes"]]
    b = [_morpheme_text(m) for m in child_word["morphemes"]]
    if not a or not b:
        return None
    ops = []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        ops.append({
            "op": {"replace": "substitute", "insert": "insert", "delete": "delete"}[tag],
            "parent": [f"{parent_word['coord']}.m{i + 1}" for i in range(i1, i2)],
            "child": [f"{child_word['coord']}.m{j + 1}" for j in range(j1, j2)],
            "parent_text": a[i1:i2],
            "child_text": b[j1:j2],
        })
    return ops


def diff_asts(parent, child):
    """Return the diff record for child against parent.

    Raises DiffError when the two ASTs are not the same piece, or when the
    child names a parent stratum other than this one.
    """
    if parent.get("piece_id") != child.get("piece_id"):
        raise DiffError(f"different pieces: {parent.get('piece_id')!r} and {child.get('piece_id')!r}")
    declared = child.get("parent_stratum_id")
    if declared is not None and declared != parent.get("stratum"):
        raise DiffError(f"child declares parent stratum {declared!r}, not {parent.get('stratum')!r}")
    a, b = flatten(parent), flatten(child)
    sm = difflib.SequenceMatcher(None, [w["text"] for w in a], [w["text"] for w in b], autojunk=False)
    ops = []
    equal = relined = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k, (pa, ch) in enumerate(zip(a[i1:i2], b[j1:j2])):
                equal += 1
                if pa["line_id"] != ch["line_id"]:
                    relined += 1
                if pa["punct"] != ch["punct"]:
                    ops.append({"op": "repunctuate", "at": i1 + k, "parent": [pa["coord"]], "child": [ch["coord"]],
                                "parent_text": [pa["text"] + pa["punct"]], "child_text": [ch["text"] + ch["punct"]]})
            continue
        op = {"replace": "substitute", "insert": "insert", "delete": "delete"}[tag]
        entry = {
            "op": op,
            "at": i1,
            "parent": [w["coord"] for w in a[i1:i2]],
            "child": [w["coord"] for w in b[j1:j2]],
            "parent_text": [w["text"] + w["punct"] for w in a[i1:i2]],
            "child_text": [w["text"] + w["punct"] for w in b[j1:j2]],
        }
        if op == "substitute" and i2 - i1 == 1 and j2 - j1 == 1:
            sub = morpheme_ops(a[i1], b[j1])
            if sub is not None:
                entry["morphemes"] = sub
        ops.append(entry)
    summary = {name: sum(1 for o in ops if o["op"] == name) for name in OPS}
    summary.update({"equal": equal, "relined": relined,
                    "parent_words": len(a), "child_words": len(b)})
    return {
        "schema": SCHEMA,
        "piece_id": parent.get("piece_id"),
        "parent": {"label": parent.get("canonical_label"), "stratum": parent.get("stratum"),
                   "version_id": (parent.get("source") or {}).get("version_id")},
        "child": {"label": child.get("canonical_label"), "stratum": child.get("stratum"),
                  "version_id": (child.get("source") or {}).get("version_id")},
        "ops": ops,
        "summary": summary,
    }


def attach(child, parent):
    """Return a copy of child carrying diff_from_parent_json against parent."""
    out = dict(child)
    out["diff_from_parent_json"] = diff_asts(parent, child)
    return out


def build_pair(repo, piece_id, parent_version, child_version, parent_stratum="r0",
               child_stratum="r1", enricher=None):
    """Build parent and child ASTs for two versions of one canonical piece."""
    enricher = enricher or variorum_ast.Enricher(enabled=False)
    doc = json.loads((Path(repo) / "source" / "canonical.json").read_text(encoding="utf-8"))
    piece = next((p for p in doc.get("pieces", []) if p.get("id") == piece_id), None)
    allowed = set(piece.get("versionIds", [])) if piece else set()
    for label, version in (("parent", parent_version), ("child", child_version)):
        if version not in allowed:
            raise DiffError(f"{label} version {version!r} does not belong to piece {piece_id!r}")
    p_lines, p_src = variorum_ast.load_canonical_piece(repo, piece_id, parent_version)
    c_lines, c_src = variorum_ast.load_canonical_piece(repo, piece_id, child_version)
    parent = variorum_ast.build_piece_ast(piece_id, p_lines, stratum=parent_stratum,
                                          enricher=enricher, source=p_src)
    child = variorum_ast.build_piece_ast(piece_id, c_lines, stratum=child_stratum,
                                         parent_stratum_id=parent_stratum,
                                         enricher=enricher, source=c_src)
    return parent, child


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=".", help="repository root (default .)")
    ap.add_argument("--piece", help="piece id in source/canonical.json")
    ap.add_argument("--parent-version", help="parent version id (with --piece)")
    ap.add_argument("--version", help="child version id (with --piece)")
    ap.add_argument("--parent-ast", type=Path, help="parent AST JSON (instead of --piece)")
    ap.add_argument("--child-ast", type=Path, help="child AST JSON (instead of --piece)")
    ap.add_argument("--enrich", action="store_true", help="enrich with the spaCy/MorphSeg stack when installed")
    ap.add_argument("--embed", type=Path, help="also write the child AST with diff_from_parent_json here")
    ap.add_argument("--out", type=Path, help="write the diff JSON here (default: stdout)")
    a = ap.parse_args(argv)
    try:
        if a.parent_ast or a.child_ast:
            if not (a.parent_ast and a.child_ast):
                ap.error("give both --parent-ast and --child-ast")
            parent = json.loads(a.parent_ast.read_text())
            child = json.loads(a.child_ast.read_text())
        elif a.piece and a.parent_version and a.version:
            parent, child = build_pair(a.repo, a.piece, a.parent_version, a.version,
                                       enricher=variorum_ast.Enricher(enabled=a.enrich))
        else:
            ap.error("give --piece with --parent-version and --version, or --parent-ast and --child-ast")
        diff = diff_asts(parent, child)
    except (DiffError, ValueError, OSError) as err:
        print(f"variorum_diff: {err}", file=sys.stderr)
        return 2
    text = json.dumps(diff, indent=2, ensure_ascii=False) + "\n"
    if a.embed:
        a.embed.write_text(json.dumps(attach(child, parent), indent=2, ensure_ascii=False) + "\n")
    if a.out:
        a.out.write_text(text)
        s = diff["summary"]
        print(f"wrote {a.out}: " + ", ".join(f"{k} {s[k]}" for k in (*OPS, "equal", "relined")))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
