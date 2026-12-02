#!/usr/bin/env python3
"""Pronunciation pipeline for the voice audio: corpus lexicon, Sound review queue, diphone needs (#35 Phase 3, #24).

Every word of every transcribed page is looked up in the CMU pronouncing dictionary. A word with one
pronunciation is resolved by the dictionary; a word with several, a word the dictionary lacks, an
illegible reading (`[?]`) and a token that is not a word (digits, `/`, `&`) are not guessed: they go
to the Sound review queue, where only the author's own pronunciation (audio_build/pronunciation/
author.json) resolves them (decisions D03, D07, D13 in docs/audio/author-decisions.md).

    python3 tools/pronunciation.py write                 # rewrite audio_build/pronunciation/summary.json
    python3 tools/pronunciation.py check                 # summary present, well-formed, current
    python3 tools/pronunciation.py queue --out NEW.json  # the review queue, words and line ids (local file)
    python3 tools/pronunciation.py lexicon --out NEW.json [--policy reviewed|dictionary-first] [--stressed]
    python3 tools/pronunciation.py author TOKEN (--phones "M IH1 N ..." | --silent | --respelling TEXT) --source TEXT

Committed output is text-free, like source/prosody/: summary.json holds counts per state and the
diphone inventories the corpus needs (phone symbols only, forward and reversed), so a recording plan
can be checked against it. Words appear only in the on-demand `queue` and `lexicon` files, which are
written to a new path the operator names (an existing path is refused) and are not committed, and in
author.json, which holds only what the author supplied.

Text: the author's correction where a review holds one, else the machine reading (tools/prosody.py).

States of a word (key: the casefolded token, curly apostrophes made straight):
  dictionary   one pronunciation in the dictionary (stress-only differences count as one)
  compound     a hyphenated word the dictionary lacks whose every part is `dictionary`
  variants     several pronunciations in the dictionary; queued, the dictionary cannot choose an idiolect
  unknown      not in the dictionary; queued, no fallback is used
  author       the author's phones from author.json
  silent       the author chose silence for this word in author.json
  respelled    the author gave a respelling in author.json but no phones yet; queued
  illegible    the reading contains `[?]`; queued, kept apart from unknown (D13)
  unsupported  not a word (digits, `/`, `&`, other marks); queued, needs the author's spoken form

The `author` command takes any token as the queue lists it: a word, an illegible reading or a token
that is not a word (`12`, `&`). The author's decision resolves all three kinds alike.

Lexicon policies (the `lexicon` command): `reviewed` (default) exports dictionary, compound and
author entries only; `dictionary-first` also exports the first dictionary pronunciation of a
`variants` word and labels the file a technical calibration aid, not the author's pronunciation.
Both write the map `{token: [phones]}` that audio_build/render.py takes as a manifest's `lexicon`,
and the list `silent` of tokens the author chose silence for, which render.py takes as a manifest's
`silent` and leaves unspoken. Tokens that are not words are keyed as render.py reads them.

Exit codes: 0 ok, 1 check failed, 64 usage or refused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prosody  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "pronunciation/1"
AUTHOR_SCHEMA = "pronunciation-author/1"
TOOL = "tools/pronunciation.py pronunciation/1"
DIR_NAME = Path("audio_build") / "pronunciation"
SUMMARY = DIR_NAME / "summary.json"
AUTHOR = DIR_NAME / "author.json"

# The renderer's phone set (audio_build/render.py PHONE_SET) without its pause symbols.
PHONES = frozenset("AA AE AH AO AW AY B CH D DH EH ER EY F G HH IH IY JH K L M N NG OW OY P R S SH T TH "
                   "UH UW V W Y Z ZH".split())
PAUSE = "pau"
EDGE = "\"'()[]{}.,!?;:…—–-_*‘’“”"
WORD_RE = re.compile(r"[a-z]+(?:['-][a-z]+)*")
STATES = ("dictionary", "compound", "author", "silent", "variants", "unknown", "respelled", "illegible",
          "unsupported")
RESOLVED = ("dictionary", "compound", "author")
QUEUED = ("variants", "unknown", "respelled", "illegible", "unsupported")
TOP_KEYS = ("schema", "tool", "text_sha256", "author_sha256", "dictionary", "definitions", "counts",
            "phones", "diphones")

DEFINITIONS = {
    "text": "the author's correction where a review holds one, else the machine reading (tools/prosody.py)",
    "token": "a whitespace-separated piece of a line with quotation marks, brackets and edge punctuation removed; a token containing [?] is illegible",
    "word": "a token of letters with inner apostrophes or hyphens, casefolded",
    "counts": "distinct entries and occurrences per state, over every transcribed page",
    "phones": "occurrences of each phone in resolved words, weighted by how often the word occurs",
    "diphones.forward": "phone pairs a forward rendering needs: each resolved word bounded by pau, as audio_build/render.py joins words; weighted by occurrences",
    "diphones.reversed": "the same pairs in reverse order, as the mirror and software Red Room modes look them up",
    "diphones.dictionary_first": "the inventories again when each variants word takes its first dictionary pronunciation: a technical planning estimate, not the author's pronunciation",
}


class Refused(Exception):
    pass


# ------------------------------------------------------------------ tokens

def tokens(text: str) -> list[tuple[str, str]]:
    """[(kind, key)] for one line: kind is word, illegible or unsupported."""
    out = []
    for raw in text.split():
        if "[?]" in raw:
            out.append(("illegible", raw.replace("’", "'").replace("‘", "'")))
            continue
        tok = raw.replace("’", "'").replace("‘", "'").strip(EDGE)
        if not tok:
            continue
        key = tok.casefold()
        out.append(("word", key) if WORD_RE.fullmatch(key) else ("unsupported", key))
    return out


def token_key(text: str) -> str | None:
    """The queue key of `text` when it is exactly one token (any kind), else None."""
    found = tokens(text)
    return found[0][1] if len(found) == 1 else None


# render.py strips these from a token's edges and casefolds it before the lexicon lookup.
RENDER_EDGE = ".,!?;:\"()"


def render_key(kind: str, key: str) -> str:
    """The lexicon key render.py looks up for a token of this kind (words are already in that form)."""
    return key if kind == "word" else key.strip(RENDER_EDGE).casefold()


# ------------------------------------------------------------------ dictionary

def stressless(phones: str) -> tuple[str, ...]:
    return tuple(re.sub(r"\d", "", p) for p in phones.split())


def lookup(word: str, pron) -> list[str]:
    return pron.phones_for_word(word) or (pron.phones_for_word(word.replace("'", "")) if "'" in word else [])


def classify(word: str, pron) -> dict:
    """{state, phones, stress, variants} of one word from the dictionary alone."""
    found = lookup(word, pron)
    if found:
        distinct = list(dict.fromkeys(stressless(p) for p in found))
        first = found[0].split()
        stress = [int(p[-1]) for p in first if p[-1].isdigit()]
        if len(distinct) == 1:
            return {"state": "dictionary", "phones": list(distinct[0]), "stress": stress, "variants": []}
        return {"state": "variants", "phones": list(distinct[0]), "stress": stress,
                "variants": list(found)}
    if "-" in word:
        parts = [classify(p, pron) for p in word.split("-")]
        if all(p["state"] == "dictionary" for p in parts):
            return {"state": "compound", "phones": [x for p in parts for x in p["phones"]],
                    "stress": [x for p in parts for x in p["stress"]], "variants": []}
    return {"state": "unknown", "phones": None, "stress": None, "variants": []}


def dictionary():
    pron = prosody.dictionary()
    if pron is None:
        raise Refused("the CMU pronouncing dictionary is needed: pip install pronouncing (requirements.txt)")
    return pron


def dictionary_label() -> str:
    try:
        from importlib.metadata import version
        return f"pronouncing {version('pronouncing')}, cmudict {version('cmudict')}"
    except Exception:  # the label is informational; a missing distribution name is not an error
        return "pronouncing (version unknown)"


# ------------------------------------------------------------------ author entries

def parse_phones(spec: str) -> tuple[list[str], list[int]]:
    """'M IH1 N AH0' -> (['M','IH','N','AH'], [1, 0]); every symbol must be a renderer phone."""
    phones, stress = [], []
    for sym in spec.split():
        m = re.fullmatch(r"([A-Z]+)([012]?)", sym.upper())
        if not m or m.group(1) not in PHONES:
            raise Refused(f"not an ARPAbet phone the renderer has: {sym}")
        phones.append(m.group(1))
        if m.group(1)[0] in "AEIOU":
            if not m.group(2):
                raise Refused(f"a vowel needs a stress digit 0, 1 or 2: {sym}")
            stress.append(int(m.group(2)))
        elif m.group(2):
            raise Refused(f"only vowels carry stress: {sym}")
    if not phones:
        raise Refused("no phones given")
    return phones, stress


def load_author(root: Path) -> dict:
    p = Path(root) / AUTHOR
    if not p.exists():
        return {"schema": AUTHOR_SCHEMA, "entries": []}
    doc = json.loads(p.read_text(encoding="utf-8"))
    bad = author_problems(doc)
    if bad:
        raise Refused(f"{AUTHOR}: " + "; ".join(bad))
    return doc


def author_problems(doc) -> list[str]:
    if not isinstance(doc, dict) or doc.get("schema") != AUTHOR_SCHEMA or not isinstance(doc.get("entries"), list):
        return [f"not a {AUTHOR_SCHEMA} file with an entries list"]
    out, seen, rendered = [], set(), {}
    for i, e in enumerate(doc["entries"]):
        where = f"entry {i}"
        if not isinstance(e, dict) or not isinstance(e.get("word"), str) or not e["word"]:
            out.append(f"{where}: needs a word")
            continue
        w = e["word"]
        if token_key(w) != w or w in seen:
            out.append(f"{where}: word must be one token as the queue lists it (casefolded) and appear once")
        else:
            # two queue keys the renderer reads alike (an illegible reading in two cases) would export one
            # lexicon key with two decisions
            rk = render_key(tokens(w)[0][0], w)
            if rk in rendered:
                out.append(f"{where}: the renderer reads it like entry {rendered[rk]}; keep one decision")
            rendered.setdefault(rk, i)
        seen.add(w)
        if not isinstance(e.get("source"), str) or not e["source"].strip():
            out.append(f"{where}: needs the source of the author's statement")
        kinds = [k for k in ("phones", "silent", "respelling") if e.get(k) not in (None, False)]
        if len(kinds) != 1:
            out.append(f"{where}: give exactly one of phones, silent, respelling")
        elif kinds == ["phones"]:
            try:
                parse_phones(e["phones"] if isinstance(e["phones"], str) else "")
            except Refused as err:
                out.append(f"{where}: {err}")
        elif kinds == ["silent"] and e["silent"] is not True:
            out.append(f"{where}: silent must be true")
        elif kinds == ["respelling"] and not isinstance(e["respelling"], str):
            out.append(f"{where}: respelling must be text")
    return out


def dump_author(doc: dict) -> bytes:
    rows = ",\n".join("  " + json.dumps(e, ensure_ascii=False, sort_keys=True)
                      for e in sorted(doc["entries"], key=lambda e: e["word"]))
    body = f'{{\n "schema": {json.dumps(AUTHOR_SCHEMA)},\n "entries": [' + (f"\n{rows}\n ]" if rows else "]") + "\n}\n"
    return body.encode("utf-8")


def author_sha256(root: Path) -> str:
    return hashlib.sha256(dump_author(load_author(root))).hexdigest()


# ------------------------------------------------------------------ corpus

def corpus(root: Path) -> tuple[list[dict], str]:
    """([{page, id, text}] for every transcribed page in notebook order, text hash). Text stays in memory."""
    canon, reviews = prosody.load_canon(root)
    lines, h = [], hashlib.sha256()
    for pid in prosody.transcribed_pages(canon):
        page = prosody.page_lines(canon, reviews, pid)
        h.update(f"{pid}\t{prosody.text_sha256(page)}\n".encode("utf-8"))
        lines += [{"page": pid, "id": ln["id"], "text": ln["text"]} for ln in page]
    return lines, h.hexdigest()


def build(lines: list[dict], author: dict, pron) -> dict:
    """{entries: {(kind, key): entry}} with occurrences and the resolved state of every token."""
    by_word = {e["word"]: e for e in author["entries"]}
    # One decision per rendered form (author_problems refuses two): it also covers the other spellings
    # the renderer reads alike, such as an illegible reading in another case.
    by_render = {render_key(tokens(w)[0][0], w): e for w, e in by_word.items() if tokens(w)}
    entries: dict[tuple[str, str], dict] = {}
    for ln in lines:
        for kind, key in tokens(ln["text"]):
            e = entries.get((kind, key))
            if e is None:
                if kind != "word":
                    e = {"state": kind, "phones": None, "stress": None, "variants": []}
                else:
                    e = classify(key, pron)
                    e["dictionary_state"] = e["state"]
                a = by_word.get(key) or by_render.get(render_key(kind, key))  # any kind of token
                if a is not None:
                    if a.get("silent") is True:
                        e.update(state="silent", phones=None, stress=None)
                    elif a.get("respelling"):
                        e.update(state="respelled", respelling=a["respelling"])
                    else:
                        ph, st = parse_phones(a["phones"])
                        e.update(state="author", phones=ph, stress=st)
                    e["author_source"] = a["source"]
                e.update(kind=kind, key=key, occurrences=[])
                entries[(kind, key)] = e
            e["occurrences"].append({"page": ln["page"], "line": ln["id"]})
    return entries


def inventory(entries: dict, *, first_variant: bool) -> dict:
    phones, fwd, rev = Counter(), Counter(), Counter()
    for e in entries.values():
        ok = e["state"] in RESOLVED or (first_variant and e["state"] == "variants")
        if not ok:
            continue
        n = len(e["occurrences"])
        seq = [PAUSE] + e["phones"] + [PAUSE]
        for p in e["phones"]:
            phones[p] += n
        for a, b in zip(seq, seq[1:]):
            fwd[f"{a}-{b}"] += n
            rev[f"{b}-{a}"] += n
    return {"phones": dict(sorted(phones.items())), "forward": dict(sorted(fwd.items())),
            "reversed": dict(sorted(rev.items()))}


def summary(root: Path, pron) -> dict:
    lines, text_hash = corpus(root)
    entries = build(lines, load_author(root), pron)
    counts = {s: {"entries": 0, "occurrences": 0} for s in STATES}
    for e in entries.values():
        counts[e["state"]]["entries"] += 1
        counts[e["state"]]["occurrences"] += len(e["occurrences"])
    total = sum(c["occurrences"] for c in counts.values())
    resolved = sum(counts[s]["occurrences"] for s in RESOLVED) + counts["silent"]["occurrences"]
    blocked = sum(1 for ln in lines if any(entries[t]["state"] in QUEUED for t in tokens(ln["text"])))
    counts["total"] = {"entries": len(entries), "occurrences": total}
    counts["queued"] = {"entries": sum(counts[s]["entries"] for s in QUEUED),
                        "occurrences": sum(counts[s]["occurrences"] for s in QUEUED)}
    counts["resolved_share"] = round(resolved / total, 4) if total else 0.0
    counts["lines"] = len(lines)
    counts["lines_with_a_queued_token"] = blocked
    reviewed = inventory(entries, first_variant=False)
    estimate = inventory(entries, first_variant=True)
    return {"schema": SCHEMA, "tool": TOOL, "text_sha256": text_hash, "author_sha256": author_sha256(root),
            "dictionary": dictionary_label(), "definitions": DEFINITIONS, "counts": counts,
            "phones": reviewed["phones"],
            "diphones": {"forward": reviewed["forward"], "reversed": reviewed["reversed"],
                         "distinct_forward": len(reviewed["forward"]), "distinct_reversed": len(reviewed["reversed"]),
                         "dictionary_first": {"forward": estimate["forward"], "reversed": estimate["reversed"],
                                              "distinct_forward": len(estimate["forward"]),
                                              "distinct_reversed": len(estimate["reversed"])}}}


def dump(doc: dict) -> bytes:
    parts = [f" {json.dumps(k)}: " + json.dumps(doc[k], ensure_ascii=False, sort_keys=True) for k in TOP_KEYS]
    return ("{\n" + ",\n".join(parts) + "\n}\n").encode("utf-8")


def queue(root: Path, pron) -> dict:
    """The Sound review queue: every token the pipeline will not pronounce without the author."""
    lines, text_hash = corpus(root)
    entries = build(lines, load_author(root), pron)
    items = []
    for e in sorted(entries.values(), key=lambda e: (QUEUED.index(e["state"]) if e["state"] in QUEUED else 9,
                                                      -len(e["occurrences"]), e["key"])):
        if e["state"] not in QUEUED:
            continue
        item = {"token": e["key"], "state": e["state"], "review": "open",
                "proposed": e["variants"], "authority": "cmudict" if e["variants"] else None,
                "occurrences": e["occurrences"]}
        if e.get("respelling"):
            item.update(respelling=e["respelling"], authority="author", source=e["author_source"])
        items.append(item)
    return {"schema": "pronunciation-queue/1", "tool": TOOL, "text_sha256": text_hash,
            "author_sha256": author_sha256(root), "dictionary": dictionary_label(),
            "note": "Local review file with words from the transcription; do not commit. Resolve an item with "
                    "`tools/pronunciation.py author` using the author's own statement.",
            "items": items}


def with_stress(phones: list[str], stress: list[int]) -> list[str]:
    """(['M','IH','N','AH'], [1, 0]) -> ['M','IH1','N','AH0']: the stress digits back on the vowels, in order."""
    digits = iter(stress or [])
    out = []
    for p in phones:
        if p[0] in "AEIOU":
            d = next(digits, None)
            if d is None:
                raise Refused("fewer stress digits than vowels")
            out.append(f"{p}{d}")
        else:
            out.append(p)
    if next(digits, None) is not None:
        raise Refused("more stress digits than vowels")
    return out


def lexicon(root: Path, pron, policy: str, stressed: bool = False) -> dict:
    """The lexicon file. `stressed` writes vowels with their stress digits (the voice engine,
    voice_build/engine.py, plans prosody from them); without it, the bare phones audio_build/render.py takes."""
    if policy not in ("reviewed", "dictionary-first"):
        raise Refused(f"unknown policy {policy}")
    lines, text_hash = corpus(root)
    entries = build(lines, load_author(root), pron)
    take = RESOLVED + (("variants",) if policy == "dictionary-first" else ())
    ordered = sorted(entries.values(), key=lambda e: e["key"])
    # Only words reach the dictionary states; any kind of token reaches `author` and `silent`.
    lex = {render_key(e["kind"], e["key"]): (with_stress(e["phones"], e["stress"]) if stressed else e["phones"])
           for e in ordered if e["state"] in take}
    silent = sorted({render_key(e["kind"], e["key"]) for e in ordered if e["state"] == "silent"})
    label = ("reviewed: dictionary words with one pronunciation, hyphenated compounds of those, and the author's entries"
             if policy == "reviewed" else
             "dictionary-first: a technical calibration aid; words with several dictionary pronunciations take the "
             "first one, which is not the author's choice")
    return {"schema": "pronunciation-lexicon/1", "tool": TOOL, "policy": policy, "label": label, "stressed": stressed,
            "text_sha256": text_hash, "author_sha256": author_sha256(root), "dictionary": dictionary_label(),
            "lexicon": lex, "silent": silent}


# ------------------------------------------------------------------ checking

def problems(doc) -> list[str]:
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return [f"not a {SCHEMA} file"]
    out = []
    if list(doc) != list(TOP_KEYS):
        out.append("keys differ from " + ", ".join(TOP_KEYS))
        return out
    c = doc["counts"]
    if not isinstance(c, dict):
        return out + ["counts malformed"]
    for s in STATES + ("total", "queued"):
        if not isinstance(c.get(s), dict) or set(c[s]) != {"entries", "occurrences"}:
            out.append(f"counts.{s} malformed")
        elif not all(_count(v) for v in c[s].values()):
            out.append(f"counts.{s} holds a value that is not a nonnegative whole number")
    for s in ("lines", "lines_with_a_queued_token"):
        if not _count(c.get(s)):
            out.append(f"counts.{s} is not a nonnegative whole number")
    share = c.get("resolved_share")
    if isinstance(share, bool) or not isinstance(share, (int, float)) or not 0 <= share <= 1:
        out.append("counts.resolved_share is not a number from 0 to 1")
    if not isinstance(doc["phones"], dict):
        out.append("phones malformed")
    else:
        if any(p not in PHONES for p in doc["phones"]):
            out.append("phones names a phone the renderer lacks")
        if not all(_count(v) for v in doc["phones"].values()):
            out.append("phones holds a frequency that is not a nonnegative whole number")
    d = doc["diphones"]
    if not isinstance(d, dict):
        return out + ["diphones malformed"]
    out += _inventory_problems(d, "diphones")
    if not isinstance(d.get("dictionary_first"), dict):
        out.append("diphones.dictionary_first malformed")
    else:
        out += _inventory_problems(d["dictionary_first"], "diphones.dictionary_first")
    return out


def _count(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _inventory_problems(d: dict, where: str) -> list[str]:
    """forward and reversed diphone inventories and their distinct counts, under `where`."""
    out = []
    for name in ("forward", "reversed"):
        inv = d.get(name)
        if not isinstance(inv, dict) or any(not re.fullmatch(r"[A-Za-z]+-[A-Za-z]+", k) for k in inv):
            out.append(f"{where}.{name} malformed")
            continue
        if any(p not in PHONES and p != PAUSE for k in inv for p in k.split("-")):
            out.append(f"{where}.{name} names a phone the renderer lacks")
        if not all(_count(v) for v in inv.values()):
            out.append(f"{where}.{name} holds a count that is not a nonnegative whole number")
        if d.get(f"distinct_{name}") != len(inv):
            out.append(f"{where}.distinct_{name} does not match the {name} inventory")
    return out


def run_check(root: Path) -> list[str]:
    root = Path(root)
    p = root / SUMMARY
    if not p.exists():
        return [f"missing {SUMMARY}"]
    raw = p.read_bytes()
    try:
        doc = json.loads(raw)
    except json.JSONDecodeError as e:
        return [f"{SUMMARY}: not JSON ({e})"]
    out = [f"{SUMMARY}: {x}" for x in problems(doc)]
    if (root / AUTHOR).exists():
        try:
            out += [f"{AUTHOR}: {x}" for x in author_problems(json.loads((root / AUTHOR).read_text(encoding="utf-8")))]
        except json.JSONDecodeError as e:
            out.append(f"{AUTHOR}: not JSON ({e})")
    if out:
        return out
    _, text_hash = corpus(root)
    if doc["text_sha256"] != text_hash:
        out.append(f"{SUMMARY}: stale, the transcription changed")
    if doc["author_sha256"] != author_sha256(root):
        out.append(f"{SUMMARY}: stale, author.json changed")
    pron = prosody.dictionary()
    if not out and pron is not None and dump(summary(root, pron)) != raw:
        out.append(f"{SUMMARY}: differs from a fresh build")
    return out


# ------------------------------------------------------------------ command line

def write_new(path: Path, doc: dict) -> None:
    path = Path(path)
    if path.exists():
        raise Refused(f"{path} exists; name a new file")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def set_author(root: Path, word: str, *, phones=None, silent=False, respelling=None, source: str) -> dict:
    key = token_key(word)
    if key is None:
        raise Refused(f"not one token: {word!r}")
    if not source or not source.strip():
        raise Refused("--source is required: where the author said it")
    entry = {"word": key, "source": source.strip()}
    if phones is not None:
        parse_phones(phones)
        entry["phones"] = " ".join(phones.upper().split())
    elif silent:
        entry["silent"] = True
    elif respelling:
        entry["respelling"] = respelling
    else:
        raise Refused("give --phones, --silent or --respelling")
    doc = load_author(root)
    doc["entries"] = [e for e in doc["entries"] if e["word"] != key] + [entry]
    bad = author_problems(doc)
    if bad:
        raise Refused("; ".join(bad))
    p = Path(root) / AUTHOR
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(dump_author(doc))
    return entry


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=Path, default=ROOT)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("write", help=f"rewrite {SUMMARY}")
    sub.add_parser("check", help=f"{SUMMARY} present, well-formed and current")
    q = sub.add_parser("queue", help="write the Sound review queue to a new local file")
    q.add_argument("--out", type=Path, required=True)
    lx = sub.add_parser("lexicon", help="write the renderer's lexicon map to a new local file")
    lx.add_argument("--out", type=Path, required=True)
    lx.add_argument("--policy", default="reviewed", choices=("reviewed", "dictionary-first"))
    lx.add_argument("--stressed", action="store_true", help="vowels with stress digits, for voice_build/engine.py")
    a = sub.add_parser("author", help="record the author's own pronunciation of one word")
    a.add_argument("word")
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument("--phones")
    g.add_argument("--silent", action="store_true")
    g.add_argument("--respelling")
    a.add_argument("--source", required=True)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    root = args.root
    try:
        if args.cmd == "write":
            body = dump(summary(root, dictionary()))
            p = Path(root) / SUMMARY
            p.parent.mkdir(parents=True, exist_ok=True)
            changed = not p.exists() or p.read_bytes() != body
            if changed:
                p.write_bytes(body)
            c = json.loads(body)["counts"]
            print(f"pronunciation: {c['total']['entries']} entries, {c['queued']['entries']} queued, "
                  f"resolved share {c['resolved_share']}; {'written' if changed else 'unchanged'}")
        elif args.cmd == "check":
            bad = run_check(root)
            for x in bad:
                print(x)
            if bad:
                return 1
            note = "" if prosody.dictionary() else " (structure and currency only: pronouncing is not installed)"
            print(f"pronunciation: ok{note}")
        elif args.cmd == "queue":
            doc = queue(root, dictionary())
            write_new(args.out, doc)
            print(f"pronunciation queue: {len(doc['items'])} item(s) -> {args.out}")
        elif args.cmd == "lexicon":
            doc = lexicon(root, dictionary(), args.policy, stressed=args.stressed)
            write_new(args.out, doc)
            print(f"pronunciation lexicon ({args.policy}): {len(doc['lexicon'])} word(s) -> {args.out}")
        else:
            entry = set_author(root, args.word, phones=args.phones, silent=args.silent,
                               respelling=args.respelling, source=args.source)
            print(f"pronunciation: author entry recorded for one word ({'phones' if 'phones' in entry else 'silent' if 'silent' in entry else 'respelling'}); "
                  f"run `python3 tools/pronunciation.py write`")
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    return 0


if __name__ == "__main__":
    sys.exit(main())
