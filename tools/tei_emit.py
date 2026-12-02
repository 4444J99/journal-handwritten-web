#!/usr/bin/env python3
"""Deterministic TEI P5 emitter, export only (JHW #198, step 5).

Writes one TEI P5 document for a piece from its variorum AST
(``tools/variorum_ast.py``). With a second version it adds a parallel-
segmentation apparatus (``<app>`` / ``<lem wit="#r0">`` / ``<rdg wit="#r1">``)
from the deterministic diff in ``tools/variorum_diff.py``. With a capture
record it adds ``<facsimile>`` (``surface`` / ``graphic`` / ``zone``) and
links each line to its zone by ``@facs``.

TEI is an export target only; the working store stays the AST in ``vf_docs``
(``docs/integration/variorum-ast-store.md``). The emitter writes no prose of
its own: every string in the output is the piece's line text, an identifier,
a coordinate or a value from the capture record.

    python3 tools/tei_emit.py --piece p001 [--version V] [--compare-version V2] [--capture cap.json] --out p001.tei.xml

Capture record (JSON; only derived metadata, never photo bytes):

    {"graphic": "scans/p001.jpg", "width": 1200, "height": 1600,
     "lines": {"L01": [ulx, uly, lrx, lry], ...}}
"""
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import variorum_ast  # noqa: E402
import variorum_diff  # noqa: E402

TEI_NS = "http://www.tei-c.org/ns/1.0"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
GENESIS_NAMES = {"C": "Codex", "S": "Supplementum"}
ET.register_namespace("", TEI_NS)


class CaptureError(ValueError):
    """The capture record is malformed or names lines the AST lacks."""


def _el(parent, tag, attrs=None, text=None):
    node = ET.SubElement(parent, f"{{{TEI_NS}}}{tag}", attrs or {})
    if text is not None:
        node.text = text
    return node


def _base_label(ast):
    """JHW.001-C01 from JHW.001-C01.r0."""
    label = ast["canonical_label"]
    suffix = "." + ast["stratum"]
    return label[: -len(suffix)] if label.endswith(suffix) else label


def check_capture(capture, ast):
    if not isinstance(capture, dict):
        raise CaptureError("capture record must be a JSON object")
    for key in ("width", "height"):
        if not isinstance(capture.get(key), int) or capture[key] <= 0:
            raise CaptureError(f"capture {key} must be a positive integer")
    if not isinstance(capture.get("graphic"), str) or not capture["graphic"]:
        raise CaptureError("capture graphic must be a non-empty path or URL")
    line_ids = {ln["id"] for ln in ast["lines"]}
    for lid, box in (capture.get("lines") or {}).items():
        if lid not in line_ids:
            raise CaptureError(f"capture names line {lid!r}, which the piece does not have")
        if (not isinstance(box, list) or len(box) != 4 or not all(isinstance(v, int) for v in box)
                or not (0 <= box[0] < box[2] <= capture["width"] and 0 <= box[1] < box[3] <= capture["height"])):
            raise CaptureError(f"capture box for {lid} must be [ulx, uly, lrx, lry] inside the surface")


def _word(parent, word, with_id=True):
    """<w> with the word text (morpheme segs when they rebuild it) and <pc> slots."""
    attrs = {XML_ID: word["coord"]} if with_id else {}
    w = _el(parent, "w", attrs)
    morphemes = [m.get("text", "") for m in word.get("morphemes") or []]
    if len(morphemes) > 1 and "".join(morphemes) == word["text"]:
        for i, m in enumerate(morphemes):
            _el(w, "seg", {"type": "morpheme", "n": str(i + 1)}, m)
    else:
        w.text = word["text"]
    for p in word.get("punct", []):
        _el(w, "pc", {XML_ID: f"{word['coord']}.{p['id']}"} if with_id else {}, p["g"])
    return w


def _space(node):
    node.tail = " "


def _add_text(el, text):
    """Append text at the current end of el's mixed content."""
    if not text:
        return
    kids = list(el)
    if kids:
        kids[-1].tail = (kids[-1].tail or "") + text
    else:
        el.text = (el.text or "") + text


def _marks(seq):
    if isinstance(seq, list):
        return "".join(p.get("g", "") if isinstance(p, dict) else str(p) for p in seq)
    return str(seq or "")


def _leads(ast):
    """Coord of each line's first word -> that line's leading punctuation."""
    return {ln["words"][0]["coord"]: _marks(ln.get("leading_punct", ""))
            for ln in ast["lines"] if ln["words"]}


def _gaps(ast):
    """gaps[i] lists the punctuation-only lines between word i-1 and word i."""
    gaps = [[]]
    for ln in ast["lines"]:
        if ln["words"]:
            gaps.extend([] for _ in ln["words"])
        else:
            gaps[-1].append(ln)
    return gaps


def _plan_mark_lines(parent, child):
    """Pair the punctuation-only lines of the two witnesses.

    Gaps between matched words pair one to one; the gaps at and inside a
    changed run of words pool together. Within a pairing the lines pair in
    order. Returns (reading, extra, extra_first): reading maps a parent
    punctuation-only line id to the child's marks there ("" when the child
    has no such line); extra maps a parent line id to the child's marks for
    child-only lines that follow it; extra_first holds child-only lines
    before the parent's first line.
    """
    a, b = variorum_diff.flatten(parent), variorum_diff.flatten(child)
    pg, cg = _gaps(parent), _gaps(child)
    opcodes = variorum_diff.word_opcodes(a, b) or [("equal", 0, 0, 0, 0)]
    pools = []
    for n, (tag, i1, i2, j1, j2) in enumerate(opcodes):
        if tag != "equal":
            pools.append((list(range(i1, i2 + 1)), list(range(j1, j2 + 1))))
            continue
        lo = 1 if n > 0 else 0
        hi = i2 - i1 - 1 if n < len(opcodes) - 1 else i2 - i1
        pools.extend(([i1 + k], [j1 + k]) for k in range(lo, hi + 1))
    word_line = [ln["id"] for ln in parent["lines"] for _ in ln["words"]]
    reading, extra, extra_first = {}, {}, []
    for p_idx, c_idx in pools:
        p_lines = [ln for i in p_idx for ln in pg[i]]
        c_marks = [_marks(ln.get("leading_punct", "")) for j in c_idx for ln in cg[j]]
        for k, ln in enumerate(p_lines):
            reading[ln["id"]] = c_marks[k] if k < len(c_marks) else ""
        rest = c_marks[len(p_lines):]
        if not rest:
            continue
        if p_lines:
            anchor = p_lines[-1]["id"]
        else:
            last_word = p_idx[-1] - 1
            anchor = word_line[last_word] if last_word >= 0 else None
        if anchor is None:
            extra_first.extend(rest)
        else:
            extra.setdefault(anchor, []).extend(rest)
    return reading, extra, extra_first


def _plan_apparatus(parent, child, diff):
    """Map each parent word index to the apparatus entries that start there.

    Returns (start, consumed, trailing): start[i] lists (lem_idx, rdg_words)
    for <app>s opening at parent word i; consumed is the set of parent
    indices rendered inside some <lem>; trailing holds rdg word lists for
    insertions after the last parent word.

    A repunctuate whose word keeps its own leading and attached punctuation
    (the change is in a punctuation-only line next to it) opens no <app>
    here: _plan_mark_lines records it on that line. The repunctuate of a
    piece with no words (empty parent and child) is handled there too.
    """
    child_words = {w["coord"]: w for ln in child["lines"] for w in ln["words"]}
    parent_words = {w["coord"]: w for ln in parent["lines"] for w in ln["words"]}
    p_lead, c_lead = _leads(parent), _leads(child)
    parent_flat = [w for ln in parent["lines"] for w in ln["words"]]
    line_of = [ln["id"] for ln in parent["lines"] for _ in ln["words"]]
    start, consumed, trailing = {}, set(), []
    for op in diff["ops"]:
        if op["op"] == "repunctuate":
            if not op["parent"]:
                continue
            pw, cw = parent_words[op["parent"][0]], child_words[op["child"][0]]
            if (p_lead.get(pw["coord"], ""), _marks(pw.get("punct", []))) == \
                    (c_lead.get(cw["coord"], ""), _marks(cw.get("punct", []))):
                continue
        at = op["at"]
        rdg = [child_words[c] for c in op["child"]]
        n = len(op["parent"]) if op["op"] != "insert" else 0
        if n == 0:
            if at >= len(parent_flat):
                trailing.append(rdg)
            else:
                start.setdefault(at, []).append(([], rdg))
            continue
        # A change spanning lines is split per parent line so the lines stay
        # intact; the child words go with the first piece.
        idx = list(range(at, at + n))
        chunks = []
        for i in idx:
            if chunks and line_of[i] == line_of[chunks[-1][-1]]:
                chunks[-1].append(i)
            else:
                chunks.append([i])
        for k, chunk in enumerate(chunks):
            start.setdefault(chunk[0], []).append((chunk, rdg if k == 0 else []))
            consumed.update(chunk)
    return start, consumed, trailing


def _reading(parent_node, words, leads, with_id):
    """Words in one witness, each first word of a line led by that line's
    leading punctuation, so the reading carries the witness's own marks."""
    for i, w in enumerate(words):
        _add_text(parent_node, (" " if i else "") + leads.get(w["coord"], ""))
        _word(parent_node, w, with_id=with_id)


def _app(parent_node, lem_words, rdg_words, wit_lem, wit_rdg, p_lead, c_lead):
    app = _el(parent_node, "app")
    _reading(_el(app, "lem", {"wit": wit_lem}), lem_words, p_lead, True)
    _reading(_el(app, "rdg", {"wit": wit_rdg}), rdg_words, c_lead, False)
    return app


def _mark_app(parent_node, lem_text, rdg_text, wit_lem, wit_rdg):
    app = _el(parent_node, "app")
    _el(app, "lem", {"wit": wit_lem}, lem_text or None)
    _el(app, "rdg", {"wit": wit_rdg}, rdg_text or None)
    return app


def emit(ast, child=None, capture=None):
    """Return the TEI document as an ElementTree Element."""
    base = _base_label(ast)
    if capture is not None:
        check_capture(capture, ast)
    diff = variorum_diff.diff_asts(ast, child) if child is not None else None

    tei = ET.Element(f"{{{TEI_NS}}}TEI")
    header = _el(tei, "teiHeader")
    file_desc = _el(header, "fileDesc")
    _el(_el(file_desc, "titleStmt"), "title", text=base)
    _el(_el(file_desc, "publicationStmt"), "p", text="Unpublished export.")
    source_desc = _el(file_desc, "sourceDesc")
    ms = _el(_el(source_desc, "msDesc"), "msIdentifier")
    src = ast.get("source") or {}
    _el(ms, "idno", {"type": "piece"}, ast["piece_id"])
    if src.get("version_id"):
        _el(ms, "idno", {"type": "version"}, src["version_id"])
    if child is not None:
        wits = _el(source_desc, "listWit")
        for tree in (ast, child):
            _el(wits, "witness", {XML_ID: tree["stratum"]},
                (tree.get("source") or {}).get("version_id") or tree["canonical_label"])

    zones = {}
    if capture is not None:
        fac = _el(tei, "facsimile")
        surf = _el(fac, "surface", {XML_ID: f"{base}.{ast['stratum']}.surf", "ulx": "0", "uly": "0",
                                     "lrx": str(capture["width"]), "lry": str(capture["height"])})
        _el(surf, "graphic", {"url": capture["graphic"]})
        stanza_of = {ln["id"]: ln["stanza_id"] for ln in ast["lines"]}
        for ln in ast["lines"]:
            box = (capture.get("lines") or {}).get(ln["id"])
            if box is None:
                continue
            zid = f"{base}.{ast['stratum']}.{stanza_of[ln['id']]}.{ln['id']}"
            _el(surf, "zone", {XML_ID: zid, "ulx": str(box[0]), "uly": str(box[1]),
                               "lrx": str(box[2]), "lry": str(box[3])})
            zones[ln["id"]] = zid

    body = _el(_el(tei, "text"), "body")
    div = _el(body, "div", {"type": "poem", "n": ast["slot"],
                            "subtype": GENESIS_NAMES.get(ast["genesis_class"], ast["genesis_class"])})
    if diff is not None:
        start, consumed, trailing = _plan_apparatus(ast, child, diff)
        reading, extra, extra_first = _plan_mark_lines(ast, child)
        wit_lem, wit_rdg = f"#{ast['stratum']}", f"#{child['stratum']}"
        p_lead, c_lead = _leads(ast), _leads(child)
    else:
        start, consumed, trailing = {}, set(), []
        reading, extra, extra_first = {}, {}, []
        wit_lem = wit_rdg = None
        p_lead, c_lead = {}, {}
    parent_flat = [w for ln in ast["lines"] for w in ln["words"]]
    stanzas = {}
    flat_i = 0
    last_line = None

    def child_only_lines(stanza, marks):
        # Punctuation-only lines the child has and the parent lacks: an empty lem.
        for m in marks:
            _mark_app(_el(stanza, "l"), "", m, wit_lem, wit_rdg)

    for n, ln in enumerate(ast["lines"]):
        if ln["stanza_id"] not in stanzas:
            stanzas[ln["stanza_id"]] = _el(div, "lg", {"n": str(int(ln["stanza_id"][1:])), XML_ID: ln["stanza_id"]})
        stanza = stanzas[ln["stanza_id"]]
        if n == 0:
            child_only_lines(stanza, extra_first)
        attrs = {"n": str(int(ln["id"][1:]))}
        if ln["id"] in zones:
            attrs["facs"] = "#" + zones[ln["id"]]
        line = _el(stanza, "l", attrs)
        last_line = line
        lead = _marks(ln.get("leading_punct", ""))
        if not ln["words"]:
            if ln["id"] in reading and reading[ln["id"]] != lead:
                _mark_app(line, lead, reading[ln["id"]], wit_lem, wit_rdg)
            else:
                line.text = lead or None
        first = True
        for word in ln["words"]:
            for lem_idx, rdg in start.get(flat_i, []):
                lem_words = [parent_flat[j] for j in lem_idx]
                _add_text(line, "" if first else " ")
                _app(line, lem_words, rdg, wit_lem, wit_rdg, p_lead, c_lead)
                first = False
            if flat_i not in consumed:
                # The line's leading punctuation sits just before its first
                # word, or inside the <lem> when that word is in an <app>.
                _add_text(line, ("" if first else " ") + (lead if word is ln["words"][0] else ""))
                _word(line, word)
                first = False
            flat_i += 1
        child_only_lines(stanza, extra.get(ln["id"], []))
    if trailing and last_line is not None:
        for rdg in trailing:
            _add_text(last_line, " " if len(last_line) or last_line.text else "")
            _app(last_line, [], rdg, wit_lem, wit_rdg, p_lead, c_lead)
    return tei


def to_string(tei):
    # ElementTree indentation writes whitespace into mixed-content elements.
    # Keep the TEI compact so <w><seg>…</seg><pc>…</pc></w> reconstructs the
    # exact surface string.
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(tei, encoding="unicode") + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=".", help="repository root (default .)")
    ap.add_argument("--piece", required=True, help="piece id in source/canonical.json")
    ap.add_argument("--version", help="base version id (stratum r0; default the piece's first)")
    ap.add_argument("--compare-version", help="second version id (stratum r1) for the apparatus")
    ap.add_argument("--capture", type=Path, help="capture record JSON for <facsimile>")
    ap.add_argument("--enrich", action="store_true", help="enrich with the spaCy/MorphSeg stack when installed")
    ap.add_argument("--out", type=Path, help="write the TEI here (default: stdout)")
    a = ap.parse_args(argv)
    enricher = variorum_ast.Enricher(enabled=a.enrich)
    try:
        lines, src = variorum_ast.load_canonical_piece(a.repo, a.piece, a.version)
        base = variorum_ast.build_piece_ast(a.piece, lines, enricher=enricher, source=src)
        child = None
        if a.compare_version:
            c_lines, c_src = variorum_ast.load_canonical_piece(a.repo, a.piece, a.compare_version)
            child = variorum_ast.build_piece_ast(a.piece, c_lines, stratum="r1", parent_stratum_id="r0",
                                                 enricher=enricher, source=c_src)
        capture = json.loads(a.capture.read_text()) if a.capture else None
        text = to_string(emit(base, child, capture))
    except (ValueError, OSError) as err:
        print(f"tei_emit: {err}", file=sys.stderr)
        return 2
    if a.out:
        a.out.write_text(text)
        print(f"wrote {a.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
