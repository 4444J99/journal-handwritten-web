#!/usr/bin/env python3
"""Strict validator for the frozen variorum coordinate grammar (JHW #198, step 1).

Implements ``docs/integration/variorum-coordinates.md`` exactly: a
micro-address is ``P<nn>.S<nn>.L<nn>.W<nn>`` plus an optional sub-word
selector (``.m<n>`` / ``.s<n>`` / ``.C<nn>`` / ``.p<n>``, with an optional
``.C<nn>`` after ``.m`` / ``.s``); an address may carry a piece prefix
``JHW.<slot>-<genesis><nn>.r<n>:``.

Checks, for a whole AST (as built by ``tools/variorum_ast.py``): every word
coordinate parses and matches the word's position; ``S`` is poem-global
(starts at 01, never decreases, never restarts); ``L`` is poem-total
(+1 per line from 01); ``P`` runs P01... in order; every ``.m`` / ``.s`` /
``.C`` / ``.p`` index is in range for its node; non-``r0`` strata declare an
existing parent; every apparatus-note anchor resolves to a real node.

    python3 tools/validate_coord.py ast.json
    python3 tools/validate_coord.py --piece p001 [--repo .] [--no-enrich]
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import variorum_ast  # noqa: E402

# A chained sub-word address: .m2.C03 / .s1.C02 -- the first selector may be
# m or s and an optional .C follows it; a bare .C or .p stands alone.
CHAIN_RE = re.compile(
    r"^P(?P<P>\d{2})\.S(?P<S>\d{2})\.L(?P<L>\d{2})\.W(?P<W>\d{2})"
    r"(?:\.(?P<sub>m|s)(?P<sub_n>\d+)(?:\.C(?P<C>\d{2}))?"
    r"|\.C(?P<C2>\d{2})"
    r"|\.p(?P<p>\d+))?$"
)
PIECE_RE = re.compile(r"^JHW\.(?P<slot>\d{3})-(?P<genesis>[CS])(?P<gno>\d+)\.r(?P<r>\d+):")
# Build-time transclusion wraps the already-frozen poem-total line coordinate
# in a permanent version id. It does not introduce another line grammar.
TRANSCLUSION_RE = re.compile(r"^(?P<version>vf-[a-z]\d{3,}\.[1-9]\d*)/(?P<line>L\d{2})$")


def parse_transclusion(text):
    """Return (permanent version id, Lnn), or raise a coordinate-naming error."""
    match = TRANSCLUSION_RE.fullmatch(text or "")
    if not match:
        raise ValueError(f"not a version line coordinate: {text!r}")
    return match.group("version"), match.group("line")


def parse_coord(text):
    """Parse an address into its parts, or raise ValueError.

    Returns {"piece": {...} | None, "P": int, "S": int, "L": int, "W": int,
    "sub": ("m"|"s"|None), "sub_n": int|None, "C": int|None, "p": int|None}.
    """
    piece = None
    rest = text
    m = PIECE_RE.match(text)
    if m:
        piece = {"slot": m.group("slot"), "genesis": m.group("genesis"),
                 "genesis_no": m.group("gno"), "stratum": "r" + m.group("r")}
        rest = text[m.end():]
    m = CHAIN_RE.match(rest)
    if not m:
        raise ValueError(f"not a micro-address: {text!r}")
    sub = m.group("sub")
    c = m.group("C") or m.group("C2")
    sub_n = int(m.group("sub_n")) if m.group("sub_n") else None
    c_n = int(c) if c else None
    p_n = int(m.group("p")) if m.group("p") else None
    # Indices are 1-based: .m0 / .s0 / .C00 / .p0 are not addresses.
    if (sub_n is not None and sub_n < 1) or (c_n is not None and c_n < 1) or (p_n is not None and p_n < 1):
        raise ValueError(f"not a micro-address (indices are 1-based): {text!r}")
    return {
        "piece": piece,
        "P": int(m.group("P")), "S": int(m.group("S")),
        "L": int(m.group("L")), "W": int(m.group("W")),
        "sub": sub, "sub_n": sub_n,
        "C": c_n,
        "p": p_n,
    }


def _find_word(ast, coord):
    """The word node a parsed coordinate addresses, or None."""
    for line in ast["lines"]:
        if line["id"] != f"L{coord['L']:02d}":
            continue
        if line["stanza_id"] != f"P{coord['P']:02d}":
            continue
        for word in line["words"]:
            if word["id"] == f"W{coord['W']:02d}" and word["sentence_id"] == f"S{coord['S']:02d}":
                return word
    return None


def resolve(ast, text):
    """Resolve an address to (word, selector) or raise ValueError."""
    coord = parse_coord(text)
    word = _find_word(ast, coord)
    if word is None:
        raise ValueError(f"no such word: {text!r}")
    if coord["sub"] == "m":
        if coord["sub_n"] < 1 or coord["sub_n"] > len(word["morphemes"]):
            raise ValueError(f"morpheme {coord['sub_n']} out of range in {text!r}")
        node = word["morphemes"][coord["sub_n"] - 1]
    elif coord["sub"] == "s":
        if coord["sub_n"] < 1 or coord["sub_n"] > len(word["syllables"]):
            raise ValueError(f"syllable {coord['sub_n']} out of range in {text!r}")
        node = word["syllables"][coord["sub_n"] - 1]
    else:
        node = word
    if coord["C"] is not None:
        # A .C after .m / .s counts inside that morpheme / syllable; a bare
        # .C counts the characters of the whole word (frozen grammar).
        chars = (word["chars"] if node is word else
                 [{"id": f"C{i + 1:02d}", "g": g}
                  for i, g in enumerate(variorum_ast.word_chars(node.get("text") or ""))])
        if coord["C"] < 1 or coord["C"] > len(chars):
            raise ValueError(f"character C{coord['C']:02d} out of range in {text!r}")
        node = chars[coord["C"] - 1]
    if coord["p"] is not None:
        if coord["p"] < 1 or coord["p"] > len(word["punct"]):
            raise ValueError(f"punct {coord['p']} out of range in {text!r}")
        node = word["punct"][coord["p"] - 1]
    return word, node


def subword_span_errors(word):
    """Sub-word span bounds (rule R4 of the #200 draft).

    Syllables, when present, partition the word: each is non-empty, ids run
    s1.., and their texts concatenate to the word exactly, so ``.s<n>.C<nn>``
    always lands on a character of the word. A morpheme carrying a
    ``char_span`` must lie inside the word, match the surface slice and
    continue where the previous one ended. Morphemes without ``char_span``
    are canonical segments (MorphSeg) and are not position-checked.
    """
    errors = []
    text = word["text"]
    syllables = word.get("syllables") or []
    for j, s in enumerate(syllables, start=1):
        if s.get("id") != f"s{j}":
            errors.append(f"word {word.get('coord')}: syllable id {s.get('id')!r} != s{j}")
        if not s.get("text"):
            errors.append(f"word {word.get('coord')}.s{j}: empty syllable")
    if syllables and "".join(s.get("text") or "" for s in syllables) != text:
        errors.append(f"word {word.get('coord')}: syllables do not concatenate to the word")
    pos = 0
    for j, m in enumerate(word.get("morphemes") or [], start=1):
        if m.get("id") != f"m{j}":
            errors.append(f"word {word.get('coord')}: morpheme id {m.get('id')!r} != m{j}")
        span = m.get("char_span")
        if span is None:
            continue
        a, b = span
        if not (0 <= a < b <= len(text)):
            errors.append(f"word {word.get('coord')}.m{j}: char_span {span} out of bounds")
        elif text[a:b] != m.get("text"):
            errors.append(f"word {word.get('coord')}.m{j}: char_span {span} does not match its text")
        if a != pos:
            errors.append(f"word {word.get('coord')}.m{j}: char_span {span} is not contiguous")
        pos = b
    return errors


def validate_ast(ast):
    """Return a list of error strings; empty means the AST is valid."""
    errors = []
    if ast.get("genesis_class") not in ("C", "S"):
        errors.append(f"genesis_class must be C or S, got {ast.get('genesis_class')!r}")
    if ast.get("pub_status") not in ("draft", "preview", "public"):
        errors.append(f"pub_status must be draft/preview/public, got {ast.get('pub_status')!r}")
    stratum = ast.get("stratum", "r0")
    if stratum != "r0" and not ast.get("parent_stratum_id"):
        errors.append(f"non-r0 stratum {stratum!r} must declare parent_stratum_id")
    if stratum == "r0" and ast.get("parent_stratum_id"):
        errors.append("r0 must not declare a parent_stratum_id")

    expect_L = 1
    expect_P = 1
    last_S = 0
    seen_S = set()
    for line in ast["lines"]:
        if line["id"] != f"L{expect_L:02d}":
            errors.append(f"line {line['id']!r} breaks poem-total L: expected L{expect_L:02d}")
        stanza_no = int(line["stanza_id"][1:])
        if stanza_no != expect_P and stanza_no != expect_P + 1:
            errors.append(f"stanza {line['stanza_id']!r} out of order (expected P{expect_P:02d})")
        expect_P = max(expect_P, stanza_no)
        expect_L += 1
        for i, word in enumerate(line["words"], start=1):
            expect = (f"{line['stanza_id']}.{word['sentence_id']}."
                      f"{line['id']}.W{i:02d}")
            if word["coord"] != expect:
                errors.append(f"word {word['text']!r} coord {word['coord']!r} != position {expect!r}")
            try:
                parse_coord(word["coord"])
            except ValueError as e:
                errors.append(str(e))
            s_no = int(word["sentence_id"][1:])
            if s_no < last_S:
                errors.append(f"sentence restarts: S{s_no:02d} after S{last_S:02d} "
                              f"(sentence ids are poem-global, never restarted per stanza)")
            if s_no == last_S and s_no in seen_S and word is not line["words"][0]:
                pass  # same sentence continuing within the line: fine
            last_S = max(last_S, s_no)
            seen_S.add(s_no)
            if "".join(c["g"] for c in word["chars"]) != word["text"]:
                errors.append(f"word {word['text']!r}: chars do not join back to the word")
            if [c.get("g") for c in word["chars"]] != variorum_ast.word_chars(word["text"]):
                errors.append(f"word {word['text']!r}: chars are not its canonical character units")
            for j, c in enumerate(word["chars"], start=1):
                if c["id"] != f"C{j:02d}":
                    errors.append(f"word {word['text']!r}: char id {c['id']!r} != C{j:02d}")
            errors += subword_span_errors(word)
            for j, p in enumerate(word["punct"], start=1):
                if p["id"] != f"p{j}":
                    errors.append(f"word {word['text']!r}: punct id {p['id']!r} != p{j}")
    if last_S == 0 and any(line["words"] for line in ast["lines"]):
        errors.append("no sentence ids found (S never assigned)")
    # S values must be contiguous from 01: a gap means a sentence was skipped.
    if seen_S and seen_S != set(range(1, max(seen_S) + 1)):
        errors.append(f"sentence ids not contiguous from S01: {sorted(seen_S)}")

    for note in ast.get("apparatus_notes", []):
        for key in ("anchor_start", "anchor_end", "target_coord"):
            addr = note.get(key)
            if not addr:
                continue
            try:
                resolve(ast, addr)
            except ValueError as e:
                errors.append(f"apparatus note {note.get('id', '?')!r}: {key} {addr!r} dangles: {e}")
    return errors


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("ast", nargs="?", help="AST JSON file to validate")
    ap.add_argument("--piece", help="build the AST for a piece, then validate it")
    ap.add_argument("--repo", default=".", help="repository root for --piece")
    ap.add_argument("--no-enrich", action="store_true", help="skip the enrichment stack when building")
    a = ap.parse_args(argv)
    if a.piece:
        lines, source = variorum_ast.load_canonical_piece(a.repo, a.piece)
        ast = variorum_ast.build_piece_ast(
            a.piece, lines, enricher=variorum_ast.Enricher(enabled=not a.no_enrich),
            source=source)
    elif a.ast:
        ast = json.loads(Path(a.ast).read_text())
    else:
        ap.error("give an AST file or --piece")
    errors = validate_ast(ast)
    if errors:
        print(f"INVALID: {len(errors)} error(s) in {ast.get('piece_id')}")
        for e in errors:
            print("  - " + e)
        return 1
    n_words = sum(len(line["words"]) for line in ast["lines"])
    print(f"VALID: {ast.get('piece_id')} {ast.get('canonical_label')} "
          f"({len(ast['lines'])} lines, {n_words} words)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
