#!/usr/bin/env python3
"""Prosody measurements for every transcribed page: the single source (journal-handwritten-web #256).

One JSON file per page, `source/prosody/<page>.json`, beside `source/canonical.json`. The catalogue
card (tools/facsimile_post.py, tools/card_fields.py), the audio measurements (tools/poem_audio.py)
and the media options (tools/media_options.py) read these files; none of them counts syllables
itself. Every value is a measurement or a count with its definition in the file; nothing is an
interpretation, and no text of a line is written (only numbers, line ids, punctuation marks and
rhyme letters).

    python3 tools/prosody.py write [PAGE ...]   # (re)write the files; needs `pronouncing` (requirements.txt)
    python3 tools/prosody.py check              # every transcribed page has a current, well-formed file
    python3 tools/prosody.py show PAGE          # print one page's file

Text: the author's correction where a review holds one, else the machine reading (the same rule as
the card), reduced to the author's own text before anything is counted (#253): the reader's marks
are stripped ([[struck: ..]] and [[ins: ..]] keep their words, [[? guess]] keeps the guess, [[?]]
and an illegible struck or inserted passage count as nothing) and a copied passage
([[quoted passage: ..]]) is left out. A line with no own words left (a copied passage, a line of
marks only) stays in the file with `own` false and zero counts, and is left out of every page-level
value: counts, lines per stanza, syllables by stanza, stress shares, rhyme and metre. A stanza is a
block that holds at least one own line. A file is current when its `text_sha256` and its line ids and statuses match what
source/canonical.json gives now (with the reader's own reviews, e.g. a Studio export); `check` fails
on a stale or missing file, and the readers refuse one. Line status (confirmed, corrected) is not
stored: a status change that keeps the text does not change a measurement.

Per line:
  words, characters   whitespace tokens; characters excluding whitespace
  syllables           CMU pronouncing dictionary, first pronunciation; vowel groups (a e i o u y) for a
                      word it lacks
  stress              one value per syllable from that pronunciation: 1 primary, 2 secondary, 0 none,
                      null where the word is not in the dictionary
  dictionary_share    share of the line's syllables whose stress came from the dictionary
  confidence          share of the line's syllables that sit in a word of two or more syllables whose
                      every dictionary pronunciation gives the same stress pattern (a dictionary cannot
                      say whether a one-syllable word is stressed in a line, so those count as unsure)
  caesura             candidates: a punctuation mark ending a word that is not the line's last word;
                      after_word and after_syllable count from the line start
  rhyme               a letter shared by lines whose last words differ but have the same rhyming part
                      (last stressed vowel onward, CMU); null when the line has no such partner or its
                      last word is not in the dictionary
  repeat              a letter shared by lines that end on the same word; null otherwise

Exit codes: 0 ok, 1 check failed, 64 usage or refused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "prosody/2"
TOOL = "tools/prosody.py prosody/2"
DIR_NAME = Path("source") / "prosody"
CANON = Path("source") / "canonical.json"
CAESURA_MARKS = ",;:.!?…—–-"
LINE_KEYS = ("id", "stanza", "own", "words", "characters", "syllables", "stress", "dictionary_share",
             "confidence", "caesura", "rhyme", "repeat")
TOP_KEYS = ("schema", "tool", "page", "text_sha256", "definitions", "counts", "lines_per_stanza",
            "syllables_by_stanza", "stress", "rhyme", "metre", "lines")

DEFINITIONS = {
    "text": "the author's correction where a review holds one, else the machine reading",
    "own_text": "the text with the reader's marks stripped ([[struck: ..]] and [[ins: ..]] keep their words, [[? guess]] keeps the guess, [[?]] and illegible passages are dropped) and copied passages ([[quoted passage: ..]]) left out",
    "own": "true when the line's own text holds at least one word; a line that is false has zero counts and is left out of every page-level value",
    "stanza": "a block of the page in source/canonical.json that holds at least one own line, in page order, counted from 0; null for a line that is not own",
    "words": "whitespace-separated tokens of the line's own text",
    "characters": "characters of the line's own text excluding whitespace",
    "syllables": "CMU pronouncing dictionary, first pronunciation; vowel groups (a e i o u y) for a word it lacks",
    "stress": "per syllable from that pronunciation: 1 primary, 2 secondary, 0 none; null where the word is not in the dictionary",
    "dictionary_share": "share of the line's syllables whose stress came from the dictionary",
    "confidence": "share of the line's syllables in a word of two or more syllables whose every dictionary pronunciation gives the same stress pattern; one-syllable words count as unsure",
    "caesura": "candidates: a punctuation mark ending a word that is not the line's last word; after_word and after_syllable count from the line start",
    "rhyme": "letter shared by lines whose last words differ and have the same CMU rhyming part; null without a partner or when the last word is not in the dictionary",
    "repeat": "letter shared by lines that end on the same word; null otherwise",
    "metre": "from syllables per line only: mode, share of lines within one syllable of it, mean, spread; guess regular (share >= 0.75, 4+ lines), irregular (share < 0.5, 4+ lines) or undetermined; confidence share, 1 - share, or 0; length names the binary-foot line length of the mode (regular only)",
}

LINE_NAMES = {1: "monometer", 2: "dimeter", 3: "trimeter", 4: "tetrameter", 5: "pentameter", 6: "hexameter",
              7: "heptameter", 8: "octameter"}
STANZA_NAMES = {1: "monostich", 2: "couplet", 3: "tercet", 4: "quatrain", 5: "quintain", 6: "sestet",
                7: "septet", 8: "octave"}


class Refused(Exception):
    pass


# ------------------------------------------------------------------ text

def line_text(reviews: dict, line: dict) -> tuple[str, str]:
    """(text, status): the author's correction when there is one, else the machine reading."""
    rv = reviews.get(line["id"])
    original = line.get("originalText") or ""
    if isinstance(rv, dict) and rv.get("original") == original:
        if rv.get("status") == "corrected" and isinstance(rv.get("text"), str):
            return rv["text"], "corrected"
        if rv.get("status") == "confirmed":
            return original, "confirmed"
    return original, "unverified"


def parse_marks(s: str) -> list[dict]:
    """The reader's markup, as tools/build_edition.parse reads it (kept here so this module needs no
    Pillow): text {"t": "x", "s"}, struck {"t": "st", "c"}, inserted {"t": "in", "c"}, illegible
    {"t": "ill"}, guess {"t": "gs", "c"}, copied passage {"t": "q"}. An unclosed [[ stays text."""
    out, i, buf = [], 0, ""
    while i < len(s):
        if s.startswith("[[", i):
            j, d = i + 2, 1
            while j < len(s) and d > 0:
                if s.startswith("[[", j):
                    d += 1
                    j += 2
                elif s.startswith("]]", j):
                    d -= 1
                    if d == 0:
                        break
                    j += 2
                else:
                    j += 1
            if d != 0:
                buf += s[i:]
                break
            if buf:
                out.append({"t": "x", "s": buf})
                buf = ""
            inner = s[i + 2:j]
            m = re.match(r"^(struck|ins):\s?([\s\S]*)$", inner)
            if m:
                kind = "st" if m.group(1) == "struck" else "in"
                out.append({"t": kind, "c": [{"t": "ill"}] if m.group(2) == "?" else parse_marks(m.group(2))})
            elif inner.strip() == "?":
                out.append({"t": "ill"})
            elif (m := re.match(r"^\?\s+([\s\S]*)$", inner)):
                out.append({"t": "gs", "c": parse_marks(m.group(1))})
            elif re.match(r"^quoted passage:", inner):
                out.append({"t": "q"})
            else:
                out.append({"t": "x", "s": inner})
            i = j + 2
        else:
            buf += s[i]
            i += 1
    if buf:
        out.append({"t": "x", "s": buf})
    return out


def _plain(nodes: list[dict]) -> str:
    out = ""
    for n in nodes:
        if n["t"] == "x":
            out += n["s"]
        elif "c" in n:
            out += " " + _plain(n["c"]) + " "
    return out


def own_text(text: str) -> str:
    """The author's own text of a line: marks stripped, copied passages and illegible marks left out,
    whitespace collapsed (the same words as the reader's search text, tools/search_index.search_text)."""
    return " ".join(_plain(parse_marks(text)).split())


def quoted_sources(text: str) -> list[str]:
    """The sources a line's copied passages name: the citation of each [[quoted passage: SOURCE;
    begins '..']] up to its first semicolon (never the copied words)."""
    out = []
    for m in re.finditer(r"\[\[quoted passage:\s*([^\]]*?)\s*\]\]", text):
        src = m.group(1).split(";")[0].strip()
        if src:
            out.append(src)
    return out


def page_quoted_sources(canon: dict, reviews: dict, page_id: str) -> list[str]:
    """The sources of every copied passage on a page, in page order, each once (never the copied
    words). Empty when the page holds no copied passage."""
    out = []
    for ls in page_blocks(canon, page_id):
        for ln in ls:
            for src in quoted_sources(line_text(reviews, ln)[0]):
                if src not in out:
                    out.append(src)
    return out


def page_blocks(canon: dict, page_id: str) -> list[list[dict]]:
    """The page's blocks that hold lines, each a list of line records, in page order."""
    pages = {p["id"]: p for p in canon["pages"]}
    blocks = {b["id"]: b for b in canon["blocks"]}
    lines = {l["id"]: l for l in canon["lines"]}
    out = []
    for bid in pages[page_id]["blockIds"]:
        ls = [lines[i] for i in blocks[bid].get("lineIds", []) if i in lines]
        if ls:
            out.append(ls)
    return out


def page_lines(canon: dict, reviews: dict, page_id: str) -> list[dict]:
    """[{id, stanza, own, status, text}] in page order; text is the line's own text (own_text), and
    stanza counts only the blocks that hold an own line (None for a line that is not own). The text
    stays in memory; it is never written."""
    out, n = [], 0
    for ls in page_blocks(canon, page_id):
        rows = []
        for l in ls:
            t, st = line_text(reviews, l)
            own = own_text(t)
            rows.append({"id": l["id"], "stanza": None, "own": bool(re.search(r"\w", own)), "status": st, "text": own})
        if any(r["own"] for r in rows):
            for r in rows:
                if r["own"]:
                    r["stanza"] = n
            n += 1
        out += rows
    return out


def text_sha256(lines: list[dict]) -> str:
    body = "\n".join(f"{ln['stanza']}\t{ln['text']}" if ln["own"] else "-\t" for ln in lines)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def transcribed_pages(canon: dict) -> list[str]:
    """Every page in notebook order that has at least one line with text."""
    out = []
    for pid in canon["order"]["pages"]:
        if any((l.get("originalText") or "").strip() for ls in page_blocks(canon, pid) for l in ls):
            out.append(pid)
    return out


# ------------------------------------------------------------------ dictionary

def dictionary():
    """The CMU pronouncing dictionary (`pronouncing`), or None when it is not installed."""
    try:
        import pronouncing
    except ImportError:
        return None
    return pronouncing


def _clean(token: str) -> str:
    return re.sub(r"[^a-z']", "", token.lower())


def vowel_groups(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    return max(1, len(re.findall(r"[aeiouy]+", w))) if w else 0


def phones(token: str, pron) -> list[str]:
    w = _clean(token)
    if not w.strip("'"):
        return []
    return pron.phones_for_word(w) or pron.phones_for_word(w.replace("'", ""))


def word(token: str, pron) -> dict:
    """{syllables, stress, sure}: one token measured against the dictionary."""
    ph = phones(token, pron)
    if ph:
        pattern = [int(c) for c in pron.stresses(ph[0])]
        same = len({pron.stresses(p) for p in ph}) == 1
        return {"syllables": len(pattern), "stress": pattern, "sure": [same and len(pattern) > 1] * len(pattern)}
    n = vowel_groups(_clean(token).replace("'", ""))
    return {"syllables": n, "stress": [None] * n, "sure": [False] * n}


def end_word(text: str) -> str | None:
    for tok in reversed(text.split()):
        w = _clean(tok).strip("'")
        if re.search(r"[a-z]", w):
            return w
    return None


# ------------------------------------------------------------------ measurement

def metre_guess(per_line: list[int]) -> dict:
    """A guess at the metre from syllable counts alone (see DEFINITIONS["metre"])."""
    counts = [c for c in per_line if c > 0]
    n = len(counts)
    if n == 0:
        return {"guess": "undetermined", "confidence": 0.0, "mode": None, "share": None, "length": None,
                "lines": 0, "mean": None, "spread": None}
    freq = {}
    for c in counts:
        freq[c] = freq.get(c, 0) + 1
    mode = min(freq, key=lambda c: (-freq[c], c))
    share = round(sum(1 for c in counts if abs(c - mode) <= 1) / n, 3)
    mean = sum(counts) / n
    spread = round(math.sqrt(sum((c - mean) ** 2 for c in counts) / n), 3)
    if n >= 4 and share >= 0.75:
        guess, conf = "regular", share
    elif n >= 4 and share < 0.5:
        guess, conf = "irregular", round(1 - share, 3)
    else:
        guess, conf = "undetermined", 0.0
    length = LINE_NAMES.get(int(mode / 2 + 0.5)) if guess == "regular" else None
    return {"guess": guess, "confidence": conf, "mode": mode, "share": share, "length": length,
            "lines": n, "mean": round(mean, 3), "spread": spread}


def stanza_kind(shape: list[int]) -> str | None:
    if not shape:
        return None
    if len(set(shape)) == 1:
        return "uniform " + STANZA_NAMES.get(shape[0], f"{shape[0]}-line")
    return "mixed"


def _share(flags: list[bool]) -> float:
    return round(sum(flags) / len(flags), 3) if flags else 0.0


def _letters(groups: dict) -> dict:
    """{line index: letter} for every group of two or more lines, lettered in order of first line."""
    out, k = {}, 0
    for idxs in sorted((v for v in groups.values() if len(v) > 1), key=min):
        letter = ""
        n = k
        while True:
            letter = chr(ord("a") + n % 26) + letter
            n = n // 26 - 1
            if n < 0:
                break
        for i in idxs:
            out[i] = letter
        k += 1
    return out


def measure_lines(lines: list[dict], pron) -> dict:
    """The measurements of a page from its lines ([{id, stanza, status, text}]). Needs the dictionary."""
    if pron is None:
        raise Refused("the CMU pronouncing dictionary is needed: pip install pronouncing (requirements.txt)")
    out, rhyme_groups, repeat_groups, unknown_end, known_total = [], {}, {}, 0, 0
    for i, ln in enumerate(lines):
        if not ln.get("own", True):
            out.append({"id": ln["id"], "stanza": None, "own": False, "words": 0, "characters": 0, "syllables": 0,
                        "stress": [], "dictionary_share": 0.0, "confidence": 0.0, "caesura": [], "rhyme": None,
                        "repeat": None})
            continue
        tokens = ln["text"].split()
        stress, sure, known, caesura = [], [], [], []
        letter_tokens = [j for j, t in enumerate(tokens) if re.search(r"[A-Za-z]", t)]
        last = letter_tokens[-1] if letter_tokens else -1
        n_words = 0
        for j, tok in enumerate(tokens):
            w = word(tok, pron)
            stress += w["stress"]
            sure += w["sure"]
            known += [s is not None for s in w["stress"]]
            if re.search(r"[A-Za-z]", tok):
                n_words += 1
            mark = tok[-1] if tok and tok[-1] in CAESURA_MARKS else None
            if mark and j < last and n_words:
                caesura.append({"after_word": n_words, "after_syllable": len(stress), "mark": mark})
        known_total += sum(known)
        ew = end_word(ln["text"])
        if ew:
            repeat_groups.setdefault(ew, []).append(i)
            ph = phones(ew, pron)
            if ph:
                rhyme_groups.setdefault(pron.rhyming_part(ph[0]), []).append((i, ew))
            else:
                unknown_end += 1
        out.append({"id": ln["id"], "stanza": ln["stanza"], "own": True, "words": len(tokens),
                     "characters": len(re.sub(r"\s", "", ln["text"])), "syllables": len(stress),
                     "stress": stress, "dictionary_share": _share(known), "confidence": _share(sure),
                     "caesura": caesura, "rhyme": None, "repeat": None})
    # a rhyme needs two different end words with the same rhyming part
    rhymes = {k: [i for i, _ in v] for k, v in rhyme_groups.items() if len({w for _, w in v}) > 1}
    for i, letter in _letters(rhymes).items():
        out[i]["rhyme"] = letter
    for i, letter in _letters(repeat_groups).items():
        out[i]["repeat"] = letter
    mine = [ln for ln in out if ln["own"]]
    n_st = (max(ln["stanza"] for ln in mine) + 1) if mine else 0
    by_stanza = [[ln["syllables"] for ln in mine if ln["stanza"] == s] for s in range(n_st)]
    shape = [len(s) for s in by_stanza]
    syl = sum(ln["syllables"] for ln in out)
    return {
        "counts": {"stanzas": n_st, "lines": len(mine), "words": sum(ln["words"] for ln in mine),
                   "characters": sum(ln["characters"] for ln in mine), "syllables": syl},
        "lines_per_stanza": {"value": shape, "kind": stanza_kind(shape)},
        "syllables_by_stanza": by_stanza,
        "stress": {"dictionary_share": round(known_total / syl, 3) if syl else 0.0,
                   "confidence": round(sum(ln["confidence"] * ln["syllables"] for ln in mine) / syl, 3) if syl else 0.0},
        "rhyme": {"rhymed_lines": sum(1 for ln in out if ln["rhyme"]),
                  "repeated_end_lines": sum(1 for ln in out if ln["repeat"]),
                  "end_words_not_in_dictionary": unknown_end},
        "metre": metre_guess([c for s in by_stanza for c in s]),
        "lines": out,
    }


def measure_page(canon: dict, reviews: dict, page_id: str, pron) -> dict:
    lines = page_lines(canon, reviews, page_id)
    if not lines:
        raise Refused(f"{page_id} has no lines")
    body = measure_lines(lines, pron)
    doc = {"schema": SCHEMA, "tool": TOOL, "page": page_id, "text_sha256": text_sha256(lines),
           "definitions": DEFINITIONS}
    doc.update(body)
    return doc


def dump(doc: dict) -> bytes:
    """Stable JSON: one line per page-level key and one line per line record."""
    parts = []
    for k in TOP_KEYS:
        if k == "lines":
            rows = ",\n".join("  " + json.dumps(ln, ensure_ascii=False, separators=(",", ":")) for ln in doc[k])
            parts.append(f' "lines": [\n{rows}\n ]')
        else:
            parts.append(f" {json.dumps(k)}: " + json.dumps(doc[k], ensure_ascii=False, sort_keys=True))
    return ("{\n" + ",\n".join(parts) + "\n}\n").encode("utf-8")


# ------------------------------------------------------------------ reading (what the other tools call)

def path_for(root: Path, page_id: str) -> Path:
    return Path(root) / DIR_NAME / f"{page_id}.json"


def problems(doc: dict, lines: list[dict] | None = None) -> list[str]:
    """Structure problems of a file; with `lines` (the page now), staleness problems too."""
    out = []
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return [f"not a {SCHEMA} file"]
    if list(doc) != list(TOP_KEYS):
        out.append("keys differ from " + ", ".join(TOP_KEYS))
        return out
    for i, ln in enumerate(doc["lines"]):
        if list(ln) != list(LINE_KEYS):
            out.append(f"line {i}: keys differ")
            continue
        if not isinstance(ln["own"], bool):
            out.append(f"line {i}: own must be true or false")
            continue
        if not all(isinstance(ln[k], int) and ln[k] >= 0 for k in ("words", "characters", "syllables")):
            out.append(f"line {i}: counts must be non-negative integers")
        if ln["own"] and not (isinstance(ln["stanza"], int) and ln["stanza"] >= 0):
            out.append(f"line {i}: an own line needs a stanza number")
        if not ln["own"] and (ln["stanza"] is not None or ln["words"] or ln["syllables"] or ln["characters"]):
            out.append(f"line {i}: a line that is not own has no stanza and zero counts")
        if len(ln["stress"]) != ln["syllables"] or any(s not in (0, 1, 2, None) for s in ln["stress"]):
            out.append(f"line {i}: stress must give 0, 1, 2 or null for each syllable")
        for c in ln["caesura"]:
            if set(c) != {"after_word", "after_syllable", "mark"} or c["mark"] not in CAESURA_MARKS:
                out.append(f"line {i}: malformed caesura")
        for k in ("rhyme", "repeat"):
            if ln[k] is not None and not re.fullmatch(r"[a-z]+", ln[k]):
                out.append(f"line {i}: {k} must be a letter or null")
    if out:
        return out
    mine = [ln for ln in doc["lines"] if ln["own"]]
    by = [[ln["syllables"] for ln in mine if ln["stanza"] == s] for s in range(doc["counts"]["stanzas"])]
    if by != doc["syllables_by_stanza"]:
        out.append("syllables_by_stanza does not match the lines")
    if sum(map(sum, by)) != doc["counts"]["syllables"] or len(mine) != doc["counts"]["lines"]:
        out.append("counts do not match the lines")
    if lines is not None:
        if [(l["id"], l["stanza"], l["own"]) for l in lines] != [(l["id"], l["stanza"], l["own"]) for l in doc["lines"]]:
            out.append("stale: line ids or stanzas differ from the page")
        elif text_sha256(lines) != doc["text_sha256"]:
            out.append("stale: the text differs from the page")
    return out


def for_page(root: Path, canon: dict, reviews: dict, page_id: str) -> dict:
    """The page's prosody file, refused when missing, malformed or stale for this text."""
    p = path_for(root, page_id)
    if not p.exists():
        raise Refused(f"no prosody file for {page_id}: run python3 tools/prosody.py write {page_id}")
    doc = json.loads(p.read_text(encoding="utf-8"))
    bad = problems(doc, page_lines(canon, reviews, page_id))
    if bad:
        raise Refused(f"{p.relative_to(root)}: {bad[0]}; run python3 tools/prosody.py write {page_id}")
    return doc


def by_line(doc: dict) -> dict:
    return {ln["id"]: ln for ln in doc["lines"]}


# ------------------------------------------------------------------ command line

def load_canon(root: Path) -> tuple[dict, dict]:
    canon = json.loads((Path(root) / CANON).read_text(encoding="utf-8"))
    return canon, dict(canon.get("reviews", {}).get("current", {}))


def run_check(root: Path) -> list[str]:
    canon, reviews = load_canon(root)
    want = transcribed_pages(canon)
    have = sorted(p.stem for p in (Path(root) / DIR_NAME).glob("*.json"))
    out = [f"missing {DIR_NAME}/{p}.json" for p in want if p not in have]
    out += [f"orphan {DIR_NAME}/{p}.json (no transcribed page)" for p in have if p not in want]
    pron = dictionary()
    for pid in want:
        p = path_for(root, pid)
        if not p.exists():
            continue
        raw = p.read_bytes()
        doc = json.loads(raw)
        lines = page_lines(canon, reviews, pid)
        out += [f"{DIR_NAME}/{pid}.json: {x}" for x in problems(doc, lines)]
        if pron is not None and not any(x.startswith(f"{DIR_NAME}/{pid}.json") for x in out):
            if dump(measure_page(canon, reviews, pid, pron)) != raw:
                out.append(f"{DIR_NAME}/{pid}.json: differs from a fresh measurement")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=Path, default=ROOT)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write", help="write source/prosody/<page>.json (every transcribed page by default)")
    w.add_argument("pages", nargs="*")
    sub.add_parser("check", help="every transcribed page has a current, well-formed file")
    s = sub.add_parser("show", help="print one page's file")
    s.add_argument("page")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    root = args.root
    try:
        if args.cmd == "write":
            canon, reviews = load_canon(root)
            pron = dictionary()
            pages = args.pages or transcribed_pages(canon)
            known = {p["id"] for p in canon["pages"]}
            for pid in pages:
                if pid not in known:
                    raise Refused(f"unknown page {pid}")
            (Path(root) / DIR_NAME).mkdir(parents=True, exist_ok=True)
            changed = 0
            for pid in pages:
                body = dump(measure_page(canon, reviews, pid, pron))
                p = path_for(root, pid)
                if not p.exists() or p.read_bytes() != body:
                    p.write_bytes(body)
                    changed += 1
            print(f"prosody: {len(pages)} page(s), {changed} file(s) written")
        elif args.cmd == "check":
            bad = run_check(root)
            for x in bad:
                print(x)
            if bad:
                return 1
            note = "" if dictionary() else " (structure and currency only: pronouncing is not installed)"
            print(f"prosody: ok{note}")
        else:
            sys.stdout.write(path_for(root, args.page).read_text(encoding="utf-8"))
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    return 0


if __name__ == "__main__":
    sys.exit(main())
