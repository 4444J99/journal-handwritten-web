#!/usr/bin/env python3
"""Canonical Variorum Tokenizer + unified AST builder (JHW #198, step 2).

Implements Expansion A of the 2026-11-28 variorum architecture review
(issue #198): a canonical tokenizer runs FIRST over each line, and spaCy /
MorphSeg / UD features / syllables align onto the canonical ``W[nn]`` nodes
by character offset -- never by token-array parity, because spaCy splits
``for—this`` into three tokens while the coordinate grammar treats it as
``W01`` + ``.p1``.

The canonical core is stdlib-only and always runs. Enrichment (spaCy UD
features, MorphSeg morphemes, pronouncing/pyphen syllables) runs only when
that stack is installed; a word node with an empty ``morphemes`` list means
"not enriched", never "has no morphemes". See
``docs/integration/variorum-ast-store.md`` for the store decision and
``docs/integration/variorum-coordinates.md`` for the frozen grammar.

    python3 tools/variorum_ast.py --piece p001 [--repo .] [--out ast.json]
    python3 tools/variorum_ast.py --piece p001 --no-enrich
    python3 tools/variorum_ast.py --text "When is it for? Who is it" --text "for—this unmasked iron"
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

# Canonical tokenizer (Expansion A). A word starts at a letter, digit,
# curly/straight apostrophe or hyphen and continues over those and over
# combining marks, so hyphenated compounds without spaces stay one token and
# a mark stays on its letter. Every other non-space character is punctuation:
# it rides on the preceding word as .p[n] (or, before a line's first word, in
# leading_punct). Punctuation written directly after a word also takes any
# apostrophes, hyphens and marks that follow it ("x#-y" is x.p1 "#", x.p2 "-",
# then y). Nothing in a line is dropped: the segments from line_segments()
# join back to the exact line (JHW #395).
#
# Letters and digits are Unicode categories L* / N*, combining marks M*,
# whitespace is str.isspace(). site/reader-coords.js uses the same classes.
JOINERS = "'\u2019-"

TERMINAL_PUNCT = (".", "?", "!")

WORD_START = ("alnum", "joiner")
WORD_CONTINUE = ("alnum", "joiner", "mark")


def char_class(ch):
    """"space", "alnum", "joiner", "mark" or "punct" for one code point."""
    if ch.isspace():
        return "space"
    if ch in JOINERS:
        return "joiner"
    cat = unicodedata.category(ch)
    if cat[0] in "LN":
        return "alnum"
    if cat[0] == "M":
        return "mark"
    return "punct"


def line_segments(text):
    """Lossless segmentation of one line, in order.

    Returns [{"kind": "word" | "punct" | "space", "text", "start"}] where
    start is a code-point offset; "".join(s["text"]) == text always. A
    "punct" segment is one run of punctuation; build_line_ast attaches its
    characters as .p[n] and lets a run that holds . ? or ! end a sentence.
    """
    n = len(text)
    classes = [char_class(ch) for ch in text]
    segments = []

    def run(i, kinds):
        j = i
        while j < n and classes[j] in kinds:
            j += 1
        return j

    i = 0
    while i < n:
        c = classes[i]
        if c == "space":
            j, kind = run(i, ("space",)), "space"
        elif c in WORD_START:
            j, kind = run(i, WORD_CONTINUE), "word"
            segments.append({"kind": kind, "text": text[i:j], "start": i})
            i = j
            if i < n and classes[i] == "punct":
                j, kind = run(i, ("punct", "mark", "joiner")), "punct"
            else:
                continue
        else:
            j, kind = run(i, ("punct", "mark")), "punct"
        segments.append({"kind": kind, "text": text[i:j], "start": i})
        i = j
    return segments


def word_chars(word):
    """The .C units of a word: each code point that is not a combining mark
    starts a character, and following combining marks stay with it, so
    ``e`` + U+0301 is one character. The units join back to the word."""
    out = []
    for ch in word:
        if out and unicodedata.category(ch)[0] == "M":
            out[-1] += ch
        else:
            out.append(ch)
    return out


def enrichment_available():
    """Which enrichment libraries import. The canonical core needs none."""
    out = {}
    for name in ("spacy", "morphseg", "pronouncing", "pyphen"):
        try:
            __import__(name)
            out[name] = True
        except Exception:
            out[name] = False
    return out


class Enricher:
    """spaCy + MorphSeg + pronouncing + pyphen, loaded lazily, or absent.

    With no stack installed every method degrades to the stdlib fallback the
    record specifies: lemma is the lowercased word, upos is "X", feats are
    empty, morphemes are [], syllables are one whole-word unit with stress
    "?". Nothing in the canonical core depends on this class.
    """

    def __init__(self, enabled=True):
        self.enabled = enabled
        self.nlp = None
        self.pyphen_dic = None
        self._tried = False

    def _load(self):
        if self._tried or not self.enabled:
            return
        self._tried = True
        try:
            import spacy
            try:
                from morphseg import load_spacy_integration
                self.nlp = load_spacy_integration("en")
            except Exception:
                # morphseg missing or its model missing: plain spaCy still
                # gives lemma/pos/feats; morphemes stay empty.
                try:
                    self.nlp = spacy.load("en_core_web_sm")
                except Exception:
                    self.nlp = None
        except Exception:
            self.nlp = None
        try:
            import pyphen
            self.pyphen_dic = pyphen.Pyphen(lang="en_US")
        except Exception:
            self.pyphen_dic = None

    def doc(self, text):
        self._load()
        if self.nlp is None:
            return None
        try:
            return self.nlp(text)
        except Exception:
            return None

    def syllables(self, word):
        """Record's get_syllables: CMU stresses + pyphen split; "?" when unknown."""
        self._load()
        if self.pyphen_dic is None:
            # Checked first: without a dictionary the answer never depends on
            # CMU, so a disabled or bare build does not retry a failing
            # import for every word.
            return [{"id": "s1", "text": word, "stress": "?"}]
        clean = re.sub(r"[^A-Za-z]", "", word).lower()
        try:
            import pronouncing
            phones = pronouncing.phones_for_word(clean) if clean else []
        except Exception:
            phones = []
        parts = self.split(word)
        stresses = pronouncing.stresses(phones[0]) if phones else ""
        if stresses and len(stresses) == 1:
            parts = [word]
        # Stress is attached only when CMU's syllable count matches the split;
        # otherwise the split is kept and stress is "?", never padded with
        # empty syllables (a syllable must cover characters of the word: the
        # grammar addresses .s<n>.C<nn> inside it, JHW #200 R4).
        aligned = bool(stresses) and len(stresses) == len(parts)
        return [
            {
                "id": f"s{i + 1}",
                "text": part,
                "stress": ("/" if stresses[i] in ("1", "2") else "u") if aligned else "?",
            }
            for i, part in enumerate(parts)
        ]

    def split(self, word):
        """pyphen's break positions applied to the word itself, so the parts
        always concatenate back to the word exactly (an internal hyphen stays
        in the part before it; no part is empty)."""
        cuts = sorted({p for p in self.pyphen_dic.positions(word) if 0 < p < len(word)})
        bounds = [0, *cuts, len(word)]
        return [word[a:b] for a, b in zip(bounds, bounds[1:]) if b > a]


def _morphemes_for(word_text, overlapping_tokens):
    """MorphSeg segments for the spaCy tokens overlapping a canonical word.

    Returns [] when the stack is absent. char_span is recorded only when the
    segments concatenate exactly to the surface word: MorphSeg is canonical
    (e.g. "manliness" -> ["man", "ly", "ness"]), so cumulative offsets would
    be wrong for the general case and are omitted rather than invented.
    """
    morphemes = []
    for tok in overlapping_tokens:
        try:
            segs = getattr(tok._, "morphemes", None) or [tok.text]
        except Exception:
            segs = [tok.text]
        morphemes.extend(segs)
    if not morphemes:
        return []
    joined = "".join(morphemes)
    nodes = [{"id": f"m{i + 1}", "text": m} for i, m in enumerate(morphemes)]
    if joined == word_text:
        pos = 0
        for node in nodes:
            node["char_span"] = [pos, pos + len(node["text"])]
            pos += len(node["text"])
    return nodes


def build_line_ast(line_text, stanza_id, line_id, sentence_tracker, enricher=None):
    """Build word nodes for one line. sentence_tracker is {"current": int}
    and is advanced, poem-globally, after terminal punctuation (at most once
    between two words; it records that in its "ended" key).

    Each word node: id, sentence_id, coord, text, punct[], ud{}, morphemes[],
    syllables[], chars[]. Punctuation attached to a word is never counted in
    chars (grapheme letters only); it is always a .p[n] slot.
    """
    enricher = enricher or Enricher(enabled=False)
    doc = enricher.doc(line_text)
    tokens = list(doc) if doc is not None else []
    words_out = []
    leading = []
    for seg in line_segments(line_text):
        if seg["kind"] == "space":
            continue
        if seg["kind"] == "punct":
            if not words_out:
                leading.append(seg["text"])
                continue
            # Punctuation after a word (attached, as in "for?", or standalone,
            # as in "Gone ?" or "The walls \u2014") belongs to that word.
            word = words_out[-1]
            for g in seg["text"]:
                word["punct"].append({"id": f"p{len(word['punct']) + 1}", "g": g})
            # A run such as "..." or "?!" ends the sentence once, not once per
            # mark, and further runs before the next word ("a. . b") do not
            # burn a sentence id: S stays contiguous (JHW #395).
            if any(g in TERMINAL_PUNCT for g in seg["text"]) and not sentence_tracker.get("ended"):
                sentence_tracker["current"] += 1
                sentence_tracker["ended"] = True
            continue
        word_str = seg["text"]
        start_char = seg["start"]
        end_char = start_char + len(word_str)
        sentence_tracker["ended"] = False
        w_idx = len(words_out) + 1
        # Align spaCy tokens overlapping this canonical word span, by char
        # offset -- never by token-array parity (Expansion A).
        overlapping = [t for t in tokens if t.idx >= start_char and t.idx < end_char]
        head = overlapping[0] if overlapping else None
        s_id = f"S{sentence_tracker['current']:02d}"
        if head is not None:
            try:
                feats = head.morph.to_dict()
            except Exception:
                feats = {}
            ud = {"lemma": head.lemma_, "upos": head.pos_, "feats": feats}
        else:
            ud = {"lemma": word_str.lower(), "upos": "X", "feats": {}}
        words_out.append({
            "id": f"W{w_idx:02d}",
            "sentence_id": s_id,
            "coord": f"{stanza_id}.{s_id}.{line_id}.W{w_idx:02d}",
            "text": word_str,
            "punct": [],
            "ud": ud,
            "morphemes": _morphemes_for(word_str, overlapping),
            "syllables": enricher.syllables(word_str),
            "chars": [{"id": f"C{i + 1:02d}", "g": c} for i, c in enumerate(word_chars(word_str))],
        })
    return words_out, {"leading_punct": leading}


def build_piece_ast(piece_id, lines, slot=None, genesis="C", stratum="r0",
                    parent_stratum_id=None, enricher=None, source=None,
                    genesis_no=None):
    """Build a whole-piece AST.

    lines: [(stanza_id, line_id, text)] in reading order; stanza ids are
    "P01"... and line ids are poem-total "L01".... Returns the AST dict.
    """
    enricher = enricher or Enricher(enabled=False)
    slot = slot or piece_id.lstrip("p")
    # The number after the genesis letter is the piece's sequence within its
    # genesis class, which source/canonical.json does not carry. It defaults
    # to the slot number as a two-digit value -- correct for the first pieces
    # (p001 is C01) -- and callers pass genesis_no explicitly otherwise
    # (the record's 042-C28 shows the two numbers diverge in general).
    try:
        genesis_no = genesis_no or f"{int(slot):02d}"
    except ValueError:
        # Non-numeric piece id (e.g. literal --text lines): no real label.
        genesis_no = genesis_no or "00"
    label_piece = f"{slot}-{genesis}{genesis_no}"
    tracker = {"current": 1}
    ast_lines = []
    for stanza_id, line_id, text in lines:
        words, meta = build_line_ast(text, stanza_id, line_id, tracker, enricher)
        ast_lines.append({
            "id": line_id,
            "stanza_id": stanza_id,
            "text": text,
            "leading_punct": meta["leading_punct"],
            "words": words,
        })
    ast = {
        "piece_id": piece_id,
        "slot": slot,
        "genesis_class": genesis,
        "stratum": stratum,
        "parent_stratum_id": parent_stratum_id,
        "canonical_label": f"JHW.{label_piece}.{stratum}",
        "pub_status": "draft",
        "lines": ast_lines,
        "apparatus_notes": [],
        "enrichment": enrichment_available() if enricher.enabled else
                      {"spacy": False, "morphseg": False, "pronouncing": False, "pyphen": False},
        "source": source or {},
    }
    return ast


def load_canonical_piece(root, piece_id, version_id=None, canonical=None):
    """Read (stanza_id, line_id, text) lines for a piece from
    source/canonical.json. Blocks are read as stanzas in document order (see
    variorum-ast-store.md); lines are poem-total L01... in reading order.
    A caller reading many versions may pass the parsed file as canonical.
    """
    root = Path(root)
    if canonical is None:
        canonical = json.loads((root / "source" / "canonical.json").read_text())
    pieces = {p["id"]: p for p in canonical["pieces"]}
    piece = pieces.get(piece_id)
    if piece is None:
        raise ValueError(f"no piece {piece_id!r} in source/canonical.json")
    versions = {v["id"]: v for v in canonical["versions"]}
    vid = version_id or piece["versionIds"][0]
    version = versions.get(vid)
    if version is None:
        raise ValueError(f"no version {vid!r} for piece {piece_id!r}")
    lines_by_id = {ln["id"]: ln for ln in canonical["lines"]}
    blocks = {b["id"]: b for b in canonical["blocks"]}
    out = []
    line_no = 0
    for member in version["members"]:
        for block_id in member["blockIds"]:
            block = blocks[block_id]
            stanza_no = len({s for s, _, _ in out}) + 1
            stanza_id = f"P{stanza_no:02d}"
            for line_ref in block["lineIds"]:
                line_no += 1
                ln = lines_by_id[line_ref]
                out.append((stanza_id, f"L{line_no:02d}", ln.get("originalText") or ""))
    return out, {"version_id": vid, "source": "source/canonical.json"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=".", help="repository root (default .)")
    ap.add_argument("--piece", help="piece id in source/canonical.json, e.g. p001")
    ap.add_argument("--version", help="version id within the piece (default first)")
    ap.add_argument("--text", action="append", help="a literal line (repeatable); builds a one-piece AST from --text lines")
    ap.add_argument("--slot", help="slot number, e.g. 001 (default: piece number)")
    ap.add_argument("--genesis", default="C", choices=("C", "S"), help="genesis class (default C)")
    ap.add_argument("--genesis-no", help="sequence within the genesis class, e.g. 01 (default: slot number as two digits)")
    ap.add_argument("--stratum", default="r0", help="stratum id (default r0)")
    ap.add_argument("--parent", help="parent stratum id (required unless r0)")
    ap.add_argument("--no-enrich", action="store_true", help="skip the spaCy/MorphSeg/pronouncing/pyphen stack")
    ap.add_argument("--out", help="write the AST JSON here (default: stdout)")
    a = ap.parse_args(argv)

    enricher = Enricher(enabled=not a.no_enrich)
    if a.text:
        if a.piece is None:
            a.piece = "example"
        lines = [(f"P01", f"L{i + 1:02d}", t) for i, t in enumerate(a.text)]
        source = {"source": "literal --text lines"}
    elif a.piece:
        lines, source = load_canonical_piece(a.repo, a.piece, a.version)
    else:
        ap.error("give --piece or --text")
    ast = build_piece_ast(a.piece, lines, slot=a.slot, genesis=a.genesis,
                          stratum=a.stratum, parent_stratum_id=a.parent,
                          enricher=enricher, source=source,
                          genesis_no=a.genesis_no)
    text = json.dumps(ast, indent=2, ensure_ascii=False) + "\n"
    if a.out:
        Path(a.out).write_text(text)
        print(f"wrote {a.out} ({len(ast['lines'])} lines, "
              f"{sum(len(l['words']) for l in ast['lines'])} words)")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
