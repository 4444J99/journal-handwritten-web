#!/usr/bin/env python3
"""Audio measurements from a translation, so a translated poem sounds as its own script (JHW #201).

The author expects the music a poem generates to "sound completely different" once he translates
it into another script (#201, docs/decisions.md 2026-11-28). The audio tool
(`tools/poem_audio.py`) renders every option from a page's measurements file. This tool writes the
same kind of file for one translation contributor file (`source/translations/`, docs/translations.md):
the counts that drive the line, stanza, character and totals layers and the syllable pulse are
measured on the translation's own text, script by script; the hand geometry and ink stay the
source page's, aligned to the translated lines through their `source` coordinates, and are
mirrored for a right-to-left translation.

    python3 tools/translation_audio.py measure source/translations/<versionId>/<id>.json \\
        --out OUTSIDE_REPO/translation-audio/<id>.json
    python3 tools/poem_audio.py options OUTSIDE_REPO/translation-audio/<id>.json --out OUTSIDE_REPO/...

It writes numbers only: no word of the source or of the translation leaves the process. It never
writes, suggests or changes a translation. Deterministic: the same inputs give the same file.

Exit codes: 0 written, 64 usage error or refused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import poem_audio as pa  # noqa: E402
import translations as tr  # noqa: E402

TOOL_VERSION = "translation-audio/1"
ZWJ = "‍"

# Writing-system class by the first word of a character's Unicode name.
CLASSES = {
    "alphabet": ("LATIN", "GREEK", "CYRILLIC", "ARMENIAN", "GEORGIAN", "COPTIC", "RUNIC", "OGHAM"),
    "abjad": ("ARABIC", "HEBREW", "SYRIAC", "THAANA", "SAMARITAN", "MANDAIC", "NKO"),
    "abugida": ("DEVANAGARI", "BENGALI", "GURMUKHI", "GUJARATI", "ORIYA", "TAMIL", "TELUGU", "KANNADA",
                "MALAYALAM", "SINHALA", "THAI", "LAO", "TIBETAN", "MYANMAR", "KHMER", "BALINESE", "JAVANESE"),
    "syllabary": ("HIRAGANA", "KATAKANA", "HANGUL", "ETHIOPIC", "CHEROKEE", "YI", "BOPOMOFO"),
    "logograph": ("CJK",),
}
BY_NAME = {name: cls for cls, names in CLASSES.items() for name in names}
# Alphabets: a syllable is a run of vowel letters inside a word (letters compared after removing
# diacritics, case-folded).
VOWELS = set("aeiouyæøœ" "αεηιουω" "аеёиоуыэюяіїєў" "աեէըիոօ" "აეიოუ")
# Kana that join the mora before them; the sokuon and the long-vowel mark are morae of their own.
SMALL_KANA = set("ぁぃぅぇぉゃゅょゎゕゖァィゥェォャュョヮヵヶㇰㇱㇲㇳㇴㇵㇶㇷㇸㇹㇺㇻㇼㇽㇾㇿ")
# Abjads: long-vowel letters (matres lectionis) that carry a syllable when no vowel mark is written.
LONG_VOWELS = set("اويىآ" "וי" "ܐܘܝ")

DEFINITIONS = {
    "clusters": "the translated line, in Unicode NFC (so decomposed and precomposed text measure alike), cut "
                "into grapheme clusters: a base character with its combining marks "
                "(Unicode categories Mn, Mc, Me), variation selectors, characters joined by U+200D, and an Indic "
                "consonant after a virama (canonical combining class 9) joined to the cluster before it",
    "characters": "clusters whose base is a letter",
    "words": "whitespace-separated tokens holding a letter; each Han character in a token counts as one word "
             "and the token's other letters, if any, as one more",
    "syllables": "counted by writing system: alphabets (Latin, Greek, Cyrillic, Armenian, Georgian) one per run "
                 "of vowel letters in a word, at least one per word; abugidas one per letter cluster not ending "
                 "in a virama; kana one per mora (small kana join the mora before them); Hangul, other "
                 "syllabaries and Han one per character; abjads one per letter carrying a vowel mark (a nonspacing "
                 "mark other than gemination, sukun, hamza, consonant dots and cantillation, pause, annotation or "
                 "honorific marks) or a "
                 "long-vowel letter, else half the word's letters rounded up, at least one per word",
    "stanza": "the stanza (block) of the translated line's first source line; a line with no source line "
              "keeps the stanza of the line before it (of the first anchored line if it comes first); then numbered 0..n-1 by "
              "contiguous run in the translation's order, so a return to an earlier source stanza is a new stanza",
    "box": "the union of the source lines' boxes on the source page; a line with no source line takes the box "
           "of the nearest anchored line before it, else after it; mirrored (x -> 1 - x) for direction rtl",
    "ink": "mean ink share of the source lines (poem_audio's measure); 0 for a line with no source line",
    "ink_profile": "mean of the source lines' 64-column profiles, reversed for direction rtl; all 0 for a line "
                   "with no source line",
}


class Refused(Exception):
    pass


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ text measures (pure)

def clusters(text: str) -> list:
    """Grapheme clusters, by the rules in DEFINITIONS['clusters']."""
    text = unicodedata.normalize("NFC", text)
    out = []
    for ch in text:
        if out:
            prev = out[-1][-1]
            join = (unicodedata.category(ch) in ("Mn", "Mc", "Me")
                    or 0xFE00 <= ord(ch) <= 0xFE0F
                    or ch == ZWJ or prev == ZWJ
                    or (unicodedata.combining(prev) == 9 and unicodedata.category(ch) == "Lo"
                        and script_of(ch) == script_of(out[-1][0])))
            if join:
                out[-1] += ch
                continue
        out.append(ch)
    return out


# Nonspacing marks in the abjad scripts that write no vowel: gemination, vowellessness, hamza,
# consonant diacritics (shin/sin dots, dagesh, rafe, qushshaya, rukkakha), plural and feminine dots,
# cantillation accents and Quranic pause, annotation and honorific marks. Every other nonspacing mark on an
# abjad letter (Arabic harakat, Hebrew niqqud including the hataf points, Syriac, Thaana, Samaritan
# and Mandaic vowel signs, NKo tone marks) counts as a written vowel.
NON_VOWEL_MARKS = (
    "SHADDA", "SUKUN", "HAMZA", "GHUNNA", "STOP", "ROUNDED ZERO", "RECTANGULAR ZERO", "DOTLESS HEAD",
    "SMALL HIGH LIGATURE", "SMALL HIGH MEEM", "SMALL HIGH LAM ALEF", "SMALL HIGH JEEM",
    "SMALL HIGH THREE DOTS", "SMALL HIGH SEEN", "SMALL LOW SEEN", "SMALL LOW MEEM",
    # Quranic pause, annotation and honorific signs (U+0610-0615, 0617, 06E4, 0898-089B,
    # 08CC-08CD, 08D4-08D7, 08DA-08E1)
    "ARABIC SIGN ", "SMALL HIGH TAH", "SMALL HIGH ZAIN", "SMALL HIGH ZAH", "SMALL HIGH SAD",
    "SMALL HIGH AIN", "SMALL HIGH QAF", "SMALL HIGH MADDA", "SMALL HIGH WORD", "SMALL LOW WORD",
    "FOOTNOTE MARKER", "SIGN SAFHA",
    "HEBREW ACCENT", "HEBREW MARK", "DAGESH", "METEG", "RAFE", "SHIN DOT", "SIN DOT",
    "SYRIAC FEMININE DOT", "QUSHSHAYA", "RUKKAKHA", "SYRIAC TWO VERTICAL DOTS", "SYRIAC THREE DOTS",
    "SYRIAC OBLIQUE LINE", "SYRIAC MUSIC", "SYRIAC BARREKH",
    "SAMARITAN MARK", "MANDAIC AFFRICATION", "MANDAIC GEMINATION", "NKO COMBINING NASALIZATION",
    "NKO COMBINING DOUBLE DOT",
)


def is_abjad_vowel_mark(mark: str) -> bool:
    """A nonspacing mark that writes a vowel (DEFINITIONS['syllables'])."""
    if unicodedata.category(mark) != "Mn":
        return False
    name = unicodedata.name(mark, "")
    return not any(word in name for word in NON_VOWEL_MARKS)


def script_of(ch: str) -> str | None:
    """First word of the character's Unicode name (LATIN, ARABIC, CJK, ...), None for unnamed."""
    name = unicodedata.name(ch, "")
    return name.split(" ")[0] if name else None


def system_of(cluster: str) -> str | None:
    """Writing-system class of a letter cluster (CLASSES), None when it is not a letter or unknown."""
    base = cluster[0]
    if not unicodedata.category(base).startswith("L"):
        return None
    return BY_NAME.get(script_of(base))


def is_letter(cluster: str) -> bool:
    return unicodedata.category(cluster[0]).startswith("L")


def plain(ch: str) -> str:
    return unicodedata.normalize("NFD", ch)[0].casefold()


def word_syllables(token: list) -> int:
    """Syllables of one whitespace token given as clusters (DEFINITIONS['syllables'])."""
    letters = [c for c in token if is_letter(c)]
    if not letters:
        return 0
    n, run, abjad_letters, abjad_marked = 0, False, 0, 0
    for c in letters:
        system = system_of(c)
        if system == "alphabet":
            v = plain(c[0]) in VOWELS
            if v and not run:
                n += 1
            run = v
            continue
        run = False
        if system == "abugida":
            n += 0 if unicodedata.combining(c[-1]) == 9 else 1
        elif system == "syllabary":
            n += 0 if c[0] in SMALL_KANA else 1
        elif system == "logograph":
            n += 1
        elif system == "abjad":
            abjad_letters += 1
            if c[0] in LONG_VOWELS or any(is_abjad_vowel_mark(m) for m in c[1:]):
                abjad_marked += 1
        else:
            n += 1          # a letter of a script not classed here: one per letter cluster
    if abjad_letters:
        n += abjad_marked if abjad_marked else (abjad_letters + 1) // 2
    alphabet_letters = sum(1 for c in letters if system_of(c) == "alphabet")
    if alphabet_letters and n == 0:
        n = 1
    return n


def measure_text(text: str) -> dict:
    """{'syllables', 'words', 'characters'} of one translated line."""
    syl = words = chars = 0
    for tok in text.split():
        cs = clusters(tok)
        letters = [c for c in cs if is_letter(c)]
        if not letters:
            continue
        chars += len(letters)
        syl += word_syllables(cs)
        han = sum(1 for c in letters if system_of(c) == "logograph")
        words += han + (1 if han < len(letters) else 0)
    return {"syllables": syl, "words": words, "characters": chars}


def systems(lines: list) -> dict:
    """How many letter clusters of each writing system the translation holds (unclassed under 'other')."""
    out = {}
    for ln in lines:
        for c in clusters(ln["text"]):
            if is_letter(c):
                k = system_of(c) or "other"
                out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


# ------------------------------------------------------------------ alignment to the source page

def mirror(box: list) -> list:
    x1, y1, x2, y2 = box
    return [round(1 - x2, 4), y1, round(1 - x1, 4), y2]


def union(boxes: list) -> list:
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def align(record: dict, coords: list, source: dict) -> list:
    """The translation's lines as poem_audio measurement lines. `coords` is the version's
    [{'L', 'P', 'lineId'}] (translations.version_lines); `source` maps a line id to its measured
    line (stanza, box, ink, ink_profile)."""
    by_l = {c["L"]: c for c in coords}
    rtl = record.get("direction") == "rtl"
    rows = []
    for ln in record["lines"]:
        anchored = [source[by_l[x]["lineId"]] for x in ln["source"] if x in by_l and by_l[x]["lineId"] in source]
        stanza = int(by_l[ln["source"][0]]["P"][1:]) if ln["source"] and ln["source"][0] in by_l else None
        rows.append((ln, anchored, stanza))
    out, last_stanza = [], None
    for i, (ln, anchored, stanza) in enumerate(rows):
        if anchored:
            box = union([a["box"] for a in anchored])
            ink = round(sum(a["ink"] for a in anchored) / len(anchored), 4)
            prof = [round(sum(a["ink_profile"][c] for a in anchored) / len(anchored), 4)
                    for c in range(pa.PROFILE_COLUMNS)]
        else:
            near = next((r[1] for r in reversed(rows[:i]) if r[1]), None) or next((r[1] for r in rows[i + 1:] if r[1]), None)
            if not near:
                raise Refused("no translated line is anchored to a measured source line")
            box, ink, prof = union([a["box"] for a in near]), 0.0, [0.0] * pa.PROFILE_COLUMNS
        if rtl:
            box, prof = mirror(box), prof[::-1]
        if stanza is None:
            stanza = last_stanza if last_stanza is not None else next(r[2] for r in rows if r[2] is not None)
        last_stanza = stanza
        out.append({"stanza": stanza, **measure_text(ln["text"]), "ink": ink,
                    "box": [round(v, 4) for v in box], "ink_profile": prof})
    # Audio's stanza layer groups equal IDs, so every contiguous run needs a
    # distinct ID even when a creative translation returns to a source stanza.
    run, previous = -1, object()
    for r in out:
        if r["stanza"] != previous:
            run += 1
            previous = r["stanza"]
        r["stanza"] = run
    return out


# ------------------------------------------------------------------ the measurements file

def translation_variorum(page_m: dict, version: dict, n_lines: int) -> dict:
    """The variorum block for a translation (tools/poem_audio.py, #204): a translation carries no
    struck, inserted, illegible or uncertain passage, so every line row is zero; the pieces are the
    translated piece, with the versions and pages its source page's measurements count."""
    zero = dict.fromkeys(pa.VARIORUM_LINE_FIELDS, 0)
    return {
        "definitions": {**pa.VARIORUM_DEFINITIONS,
                        "translation": "a translation has no revision marks: every line row is zero; pieces = "
                                       "the piece of the translated version, as counted on its first page"},
        "lines": [dict(zero) for _ in range(n_lines)],
        "totals": dict(zero),
        "pieces": [p for p in page_m["variorum"]["pieces"] if p["id"] == version.get("pieceId")],
    }


def measure(path: Path, root: Path = ROOT, allow_fixture: bool = False) -> dict:
    path = Path(path)
    raw = path.read_bytes()
    try:
        record = json.loads(raw)
    except ValueError as e:
        raise Refused(f"translation unreadable: {e}")
    canonical, reader = tr.load_repo(root)
    problems = tr.validate_record(record, canonical, reader, path.name, allow_fixture=allow_fixture)
    if problems:
        raise Refused("translation does not validate: " + "; ".join(problems))
    coords = tr.version_lines(canonical, record["versionId"])
    version = next(v for v in canonical["versions"] if v["id"] == record["versionId"])
    pages = [mm["pageId"] for mm in version["members"]]
    source, page_m, inputs = {}, None, {}
    for pid in pages:
        m, ids = pa.measure_with_ids(pid, root)
        page_m = page_m or m
        inputs.update(m["inputs"])
        source.update(zip(ids, m["lines"]))
    lines = align(record, coords, source)
    if not lines or not any(ln["syllables"] for ln in lines):
        raise Refused("the translation has no measurable letters")
    nst = 1 + max(ln["stanza"] for ln in lines)
    rel = str(path.resolve().relative_to(root.resolve())) if root.resolve() in path.resolve().parents else path.name
    inputs[rel] = sha256_bytes(raw)
    out = {
        "schema": pa.MEASUREMENTS_SCHEMA,
        "tool": TOOL_VERSION,
        "page": page_m["page"],
        "vf": page_m["vf"],
        "translation": {
            "id": record["id"], "versionId": record["versionId"], "language": record["language"],
            "direction": record["direction"], "type": record["type"], "status": record["status"],
            "translator_role": record["translator"]["role"], "lines": len(record["lines"]),
            "anchored_lines": sum(1 for ln in record["lines"] if ln["source"]),
            "systems": systems(record["lines"]),
            "sha256": sha256_bytes(raw),
        },
        "inputs": dict(sorted(inputs.items())),
        "definitions": {**DEFINITIONS, "scan": "scan_sha256 is the source page's scan (the first member page)"},
        "line_status": {"translation": len(lines)},
        "totals": {
            "stanzas": nst,
            "lines": len(lines),
            "words": sum(ln["words"] for ln in lines),
            "characters": sum(ln["characters"] for ln in lines),
            "syllables": sum(ln["syllables"] for ln in lines),
            "ink_cover": page_m["totals"]["ink_cover"],
        },
        "syllables_by_stanza": [[ln["syllables"] for ln in lines if ln["stanza"] == s] for s in range(nst)],
        "scan_sha256": page_m["scan_sha256"],
        "lines": lines,
        "variorum": translation_variorum(page_m, version, len(lines)),
    }
    pa.check_measurements(out)
    no_text(out, [ln["text"] for ln in record["lines"]])
    return out


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)


def no_text(out: dict, texts: list) -> None:
    """Refuse when any string in the measurements carries a translated line (eight characters or more)."""
    values = [" ".join(v.casefold().split()) for v in strings(out)]
    for t in texts:
        t = " ".join(t.casefold().split())
        if len(t) >= 8 and any(t in v for v in values):
            raise Refused("the measurements would carry a line of the translation; nothing written")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("measure", help="write a translation's measurements (numbers only)")
    a.add_argument("translation", type=Path)
    a.add_argument("--out", required=True, type=Path)
    a.add_argument("--allow-fixture", action="store_true", help="accept a test fixture (tests/fixtures/translations)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        m = measure(args.translation, ROOT, args.allow_fixture)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(pa.dump(m))
        print(f"wrote {args.out}: {m['totals']}")
    except (Refused, pa.Refused) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    return 0


if __name__ == "__main__":
    sys.exit(main())
