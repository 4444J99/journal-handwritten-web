#!/usr/bin/env python3
"""Book cipher, Key Sheet and answer locks for the puzzle layer (journal-handwritten-web #52, #53).

The author wants a game layer whose clues, hidden sentences and hints are all his own (#52).
This tool does the mechanical part only. It never invents a message, a key, a clue or a hint:
every sentence it enciphers is read from a file the author supplies, and that file is never
written into this repository.

    python3 tools/book_cipher.py index   [--json]
    python3 tools/book_cipher.py encode  --plaintext-file F [--seed S] [--veto V] [--out O]
    python3 tools/book_cipher.py decode  --cipher-file F [--veto V]
    python3 tools/book_cipher.py keysheet-check  --key K [--veto V]
    python3 tools/book_cipher.py keysheet-encode --key K --plaintext-file F [--veto V] [--out O]
    python3 tools/book_cipher.py lock    --answer-file A --in EXTRA --out LOCK.json [--iterations N]
    python3 tools/book_cipher.py unlock  --answer-file A --lock LOCK.json [--out EXTRA]

Book index (``page:line:word``)
    Built from the lines the reader shows as settled readings: the same lines
    tools/search_index.py indexes — blocks of a shown piece (Series or unsorted in
    site/data/pools.json; Reserve, Archive or an unknown pool never), whose line carries the
    author's own review (confirmed, or corrected with his text) in source/canonical.json and
    no unresolved mark. A machine reading the author has not reviewed is never a source.

    ``page``  the page's place in notebook order, 1-based (diary1 is 1; the same number as its
              permanent identifier vf-0001).
    ``line``  the line's place on that page, 1-based, counting every line of every text
              block in page order (so it can be counted on the scan).
    ``word``  the word's place in the author's reading of that line, 1-based. Struck-through
              passages are left out: they are not dug up without the author's veto list
              (#53), and a struck word is never a cipher source. Inserted words count.

    Words are compared case-folded, with punctuation other than an inner apostrophe removed
    ("youve", "you've" and "You've," are all "youve").

encode
    One coordinate per word of the author's sentence. A word with no settled source stops the
    run and lists every gap; nothing is guessed or substituted. With several sources for a
    word, ``--seed`` picks among them reproducibly and avoids reusing a coordinate while an
    unused one remains. Output: one ``page:line:word`` per word, space separated.

decode
    Reads coordinates back to words, to check a cipher before it is used.

Key Sheet (docs/contracts/key-sheet-cipher.md)
    A key sheet maps each symbol of the author's alphabet to one word position. The sheet is
    the author's (alphabet, order and choice of words); ``keysheet-check`` enforces the
    contract's invariants and ``keysheet-encode`` turns a sentence into the sequence of key
    entries (with the line's box on the scan, for cropping the glyphs) and stops on any symbol
    the sheet lacks.

lock / unlock
    The puzzle's answer is the key, so nothing readable sits in a page's source. The extra is
    sealed with AES-256-GCM under a key derived from the normalised answer with
    PBKDF2-HMAC-SHA256. site/puzzle-lock.mjs opens the same envelope in the browser with
    WebCrypto. The answer is read from a file so it never lands in shell history. Locks do not
    open by themselves: whether and when a lock opens without its answer is the author's
    decision (#53), so no timer exists here.

Veto list (``--veto``): a private JSON list of line ids (or ``{"lines": [...]}``) the author
rules out. A vetoed line is never a source, in any command. Keep it outside the repository.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import random
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_edition as be  # noqa: E402
import search_index as si  # noqa: E402

LOCK_VERSION = 1
DEFAULT_ITERATIONS = 310_000
# Fields that would put a solution or a clue into a committed key or manifest (contract invariant 7).
FORBIDDEN_KEY_FIELDS = {"plaintext", "solution", "answer", "clue", "clues", "hint", "hints", "message"}


class Stop(Exception):
    pass


# ------------------------------------------------------------------ words

_APOS = "'’‘ʼ"


def norm_word(token: str) -> str:
    """Case-folded word with every character that is not a letter or a digit removed."""
    t = unicodedata.normalize("NFKC", token).casefold()
    return "".join(ch for ch in t if ch.isalnum())


def words_of(text: str) -> list[str]:
    """The words of a plain text, in order (empty tokens dropped)."""
    out = []
    for tok in text.split():
        w = norm_word(tok)
        if w:
            out.append(w)
    return out


def unstruck(nodes: list[dict]) -> str:
    """A parsed reading's text with struck passages left out and inserted words kept."""
    out = ""
    for n in nodes:
        if n["t"] == "st":
            out += " "
        elif n["t"] == "x":
            out += n["s"]
        elif "c" in n:
            out += " " + unstruck(n["c"]) + " "
    return out


def reading_words(reading: str) -> list[str]:
    return words_of(unstruck(be.parse(reading)))


# ------------------------------------------------------------------ the book

def load_veto(path) -> set[str]:
    if not path:
        return set()
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Stop(f"cannot read veto list: {e}")
    if isinstance(data, dict):
        data = data.get("lines")
    if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
        raise Stop("veto list must be a JSON list of line ids, or {\"lines\": [...]}")
    return set(data)


def load_inputs(root: Path):
    root = Path(root)
    try:
        data = json.loads((root / "site" / "data" / "j.json").read_text(encoding="utf-8"))
        canon = json.loads((root / "source" / "canonical.json").read_text(encoding="utf-8"))
        pools_doc = json.loads((root / "site" / "data" / "pools.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Stop(f"cannot read the reader data, canonical source or pools under {root}: {e}")
    return data, canon["reviews"]["current"], pools_doc.get("pools") or {}


class Book:
    """The settled lines a cipher may draw on, addressed page:line:word."""

    def __init__(self, data: dict, reviews: dict, pools: dict, veto: set[str] | None = None):
        veto = veto or set()
        self.page_no = {p["id"]: n for n, p in enumerate(data.get("pages", []), 1)}
        self.page_id = {n: pid for pid, n in self.page_no.items()}
        # Line numbers on a page: every line of every text block, in page order.
        self.line_no: dict[tuple[str, int, int], int] = {}
        self.line_box: dict[tuple[str, int, int], list] = {}
        for page in data.get("pages", []):
            n = 0
            rows = {(r[0], r[1]): r[2:6] for r in page.get("a") or [] if isinstance(r, list) and len(r) >= 6}
            for bi, block in enumerate(page.get("B", [])):
                if block.get("t") == 4:
                    continue
                for li, _ in enumerate(block.get("L") or []):
                    n += 1
                    self.line_no[(page["id"], bi, li)] = n
                    if (bi, li) in rows:
                        self.line_box[(page["id"], bi, li)] = rows[(bi, li)]
        self.lines: dict[tuple[int, int], dict] = {}
        for e in si.line_entries(data, reviews, pools=pools):
            page = next(p for p in data["pages"] if p["id"] == e["page"])
            lid = si.line_id(page, e["b"], e["l"])
            if lid in veto:
                continue
            src = page["B"][e["b"]]["L"][e["l"]]
            reading = si.verified_reading(reviews.get(lid), src)
            words = reading_words(reading)
            if not words:
                continue
            key = (self.page_no[e["page"]], self.line_no[(e["page"], e["b"], e["l"])])
            self.lines[key] = {"line_id": lid, "page_id": e["page"], "piece": e["piece"], "words": words,
                               "box": self.line_box.get((e["page"], e["b"], e["l"]))}
        self.sources: dict[str, list[tuple[int, int, int]]] = {}
        for (pg, ln), rec in sorted(self.lines.items()):
            for wi, w in enumerate(rec["words"], 1):
                self.sources.setdefault(w, []).append((pg, ln, wi))

    @classmethod
    def load(cls, root: Path = ROOT, veto: set[str] | None = None) -> "Book":
        data, reviews, pools = load_inputs(root)
        return cls(data, reviews, pools, veto)

    def word_at(self, page: int, line: int, word: int) -> str | None:
        rec = self.lines.get((page, line))
        if rec is None or not 1 <= word <= len(rec["words"]):
            return None
        return rec["words"][word - 1]

    def summary(self) -> dict:
        return {"lines": len(self.lines), "words": sum(len(r["words"]) for r in self.lines.values()),
                "distinct_words": len(self.sources),
                "pages": sorted({r["page_id"] for r in self.lines.values()}, key=lambda p: self.page_no[p])}


# ------------------------------------------------------------------ book cipher

def fmt(coord) -> str:
    return ":".join(str(x) for x in coord)


def parse_coords(text: str) -> list[tuple[int, int, int]]:
    out = []
    for tok in text.split():
        m = re.fullmatch(r"(\d+):(\d+):(\d+)", tok)
        if not m:
            raise Stop(f"not a page:line:word coordinate: {tok!r}")
        out.append(tuple(int(g) for g in m.groups()))
    return out


def encode(book: Book, plaintext: str, seed=None) -> list[tuple[int, int, int]]:
    words = words_of(plaintext)
    if not words:
        raise Stop("the sentence has no words")
    gaps = sorted({w for w in words if w not in book.sources})
    if gaps:
        raise Stop(f"{len(gaps)} word(s) have no settled source in the book; nothing was guessed. "
                   f"Missing: {', '.join(gaps)}")
    rng = random.Random(seed)
    used: set[tuple[int, int, int]] = set()
    out = []
    for w in words:
        choices = book.sources[w]
        fresh = [c for c in choices if c not in used]
        c = rng.choice(fresh or choices)
        used.add(c)
        out.append(c)
    return out


def decode(book: Book, coords) -> list[str]:
    out, bad = [], []
    for c in coords:
        w = book.word_at(*c)
        if w is None:
            bad.append(fmt(c))
        out.append(w)
    if bad:
        raise Stop(f"no settled word at: {', '.join(bad)}")
    return out


# ------------------------------------------------------------------ key sheet

def find_forbidden(obj, path="") -> list[str]:
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and k.casefold() in FORBIDDEN_KEY_FIELDS:
                found.append(f"{path}.{k}" if path else k)
            found += find_forbidden(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found += find_forbidden(v, f"{path}[{i}]")
    return found


def check_key(book: Book, key) -> list[str]:
    """Every way the key sheet breaks the contract (docs/contracts/key-sheet-cipher.md); [] when sound."""
    if not isinstance(key, dict):
        return ["key sheet must be a JSON object"]
    errs = [f"key sheet carries a solution or clue field: {p}" for p in find_forbidden(key)]
    if not isinstance(key.get("key_id"), str) or not key["key_id"]:
        errs.append("key_id missing")
    alphabet = key.get("alphabet")
    entries = key.get("entries")
    if not isinstance(alphabet, list) or not alphabet or not all(isinstance(s, str) and s for s in alphabet):
        errs.append("alphabet must be a non-empty list of symbols")
        alphabet = []
    elif len(set(alphabet)) != len(alphabet):
        errs.append("alphabet lists a symbol twice")
    if not isinstance(entries, list) or not entries:
        return errs + ["entries must be a non-empty list"]
    by_line = {rec["line_id"]: (k, rec) for k, rec in book.lines.items()}
    counts: dict[str, int] = {}
    for i, e in enumerate(entries):
        where = f"entries[{i}]"
        if not isinstance(e, dict):
            errs.append(f"{where}: not an object")
            continue
        sym = e.get("symbol")
        if not isinstance(sym, str) or sym not in alphabet:
            errs.append(f"{where}: symbol {sym!r} is not in the alphabet")
        else:
            counts[sym] = counts.get(sym, 0) + 1
        lid, pid, wo = e.get("line_id"), e.get("page_id"), e.get("word_ordinal")
        if lid not in by_line:
            errs.append(f"{where}: line {lid!r} is not a settled, shown, unvetoed line")
            continue
        (pg, ln), rec = by_line[lid]
        if pid != rec["page_id"]:
            errs.append(f"{where}: line {lid} is on page {rec['page_id']}, not {pid!r}")
        if not isinstance(wo, int) or isinstance(wo, bool) or not 0 <= wo < len(rec["words"]):
            errs.append(f"{where}: word_ordinal {wo!r} is outside line {lid} ({len(rec['words'])} words)")
    missing = [s for s in alphabet if s not in counts]
    if missing:
        errs.append(f"no entry for symbol(s): {', '.join(missing)}")
    dup = sorted(s for s, n in counts.items() if n > 1)
    if dup and not (isinstance(key.get("disambiguation"), str) and key["disambiguation"].strip()):
        errs.append(f"symbol(s) with several entries need the author's recorded disambiguation rule: {', '.join(dup)}")
    return errs


def key_symbols(key: dict, plaintext: str) -> list[str]:
    """The sentence as a sequence of the sheet's symbols (case-folded letters; spaces dropped)."""
    alphabet = key["alphabet"]
    folded = {s.casefold(): s for s in alphabet}
    out, gaps = [], []
    for ch in unicodedata.normalize("NFKC", plaintext):
        if ch.isspace():
            continue
        s = ch if ch in alphabet else folded.get(ch.casefold())
        if s is None:
            if ch.isalnum():
                gaps.append(ch)
            continue
        out.append(s)
    if gaps:
        raise Stop(f"the key sheet has no symbol for: {' '.join(sorted(set(gaps)))}; nothing was guessed")
    if not out:
        raise Stop("the sentence has no symbols in the key sheet's alphabet")
    return out


def keysheet_encode(book: Book, key: dict, plaintext: str) -> list[dict]:
    errs = check_key(book, key)
    if errs:
        raise Stop("key sheet is not sound:\n  " + "\n  ".join(errs))
    by_line = {rec["line_id"]: (k, rec) for k, rec in book.lines.items()}
    first = {}
    for e in key["entries"]:
        first.setdefault(e["symbol"], e)
    out = []
    for s in key_symbols(key, plaintext):
        e = first[s]
        (pg, ln), rec = by_line[e["line_id"]]
        out.append({"page_id": e["page_id"], "line_id": e["line_id"], "word_ordinal": e["word_ordinal"],
                    "coordinate": fmt((pg, ln, e["word_ordinal"] + 1)), "line_box": rec["box"]})
    return out


# ------------------------------------------------------------------ locks

def norm_answer(answer: str) -> str:
    """NFKC, lower-cased, apostrophes dropped, every run of other non-letters/digits one space, trimmed.
    site/puzzle-lock.mjs normalizeAnswer() is the same rule; tests/test_puzzle_lock.mjs holds them together."""
    t = unicodedata.normalize("NFKC", answer).lower()
    t = "".join(ch for ch in t if ch not in _APOS)
    return " ".join("".join(ch if ch.isalnum() else " " for ch in t).split())


def _aes():
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    except ImportError as e:  # pragma: no cover - environment without the package
        raise Stop(f"lock/unlock need the 'cryptography' package: {e}")
    return hashes, AESGCM, PBKDF2HMAC


def _derive(answer: str, salt: bytes, iterations: int) -> bytes:
    hashes, _, PBKDF2HMAC = _aes()
    word = norm_answer(answer)
    if not word:
        raise Stop("the answer is empty after normalising")
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iterations).derive(word.encode("utf-8"))


def lock(content: bytes, answer: str, *, iterations: int = DEFAULT_ITERATIONS, salt: bytes | None = None,
         iv: bytes | None = None) -> dict:
    _, AESGCM, _ = _aes()
    if iterations < 100_000:
        raise Stop("iterations below 100000 make the answer too cheap to guess")
    salt = salt if salt is not None else os.urandom(16)
    iv = iv if iv is not None else os.urandom(12)
    ct = AESGCM(_derive(answer, salt, iterations)).encrypt(iv, content, b"vf-lock-1")
    b64 = lambda b: base64.b64encode(b).decode("ascii")
    return {"v": LOCK_VERSION, "kdf": "PBKDF2-SHA256", "iter": iterations, "aead": "AES-256-GCM",
            "aad": "vf-lock-1", "salt": b64(salt), "iv": b64(iv), "ct": b64(ct)}


def unlock(envelope: dict, answer: str) -> bytes | None:
    """The sealed bytes, or None when the answer is wrong."""
    _, AESGCM, _ = _aes()
    if not isinstance(envelope, dict) or envelope.get("v") != LOCK_VERSION:
        raise Stop("not a version-1 lock")
    try:
        salt, iv, ct = (base64.b64decode(envelope[k]) for k in ("salt", "iv", "ct"))
        key = _derive(answer, salt, int(envelope["iter"]))
    except (KeyError, ValueError, TypeError) as e:
        raise Stop(f"lock envelope is malformed: {e}")
    try:
        return AESGCM(key).decrypt(iv, ct, envelope.get("aad", "vf-lock-1").encode("ascii"))
    except Exception:
        return None


# ------------------------------------------------------------------ CLI

def _read_text(path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as e:
        raise Stop(f"cannot read {path}: {e}")


def _inside_repo(path) -> bool:
    try:
        Path(path).resolve().relative_to(ROOT)
        return True
    except ValueError:
        return False


def _write(path, data: bytes):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(data)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("index", help="what the book holds")
    p.add_argument("--json", action="store_true")
    p.add_argument("--veto")
    p = sub.add_parser("encode")
    p.add_argument("--plaintext-file", required=True)
    p.add_argument("--seed")
    p.add_argument("--veto")
    p.add_argument("--out")
    p = sub.add_parser("decode")
    p.add_argument("--cipher-file", required=True)
    p.add_argument("--veto")
    p = sub.add_parser("keysheet-check")
    p.add_argument("--key", required=True)
    p.add_argument("--veto")
    p = sub.add_parser("keysheet-encode")
    p.add_argument("--key", required=True)
    p.add_argument("--plaintext-file", required=True)
    p.add_argument("--veto")
    p.add_argument("--out")
    p = sub.add_parser("lock")
    p.add_argument("--answer-file", required=True)
    p.add_argument("--in", dest="inp", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS)
    p = sub.add_parser("unlock")
    p.add_argument("--answer-file", required=True)
    p.add_argument("--lock", required=True)
    p.add_argument("--out")
    a = ap.parse_args(argv)
    root = Path(a.root)
    try:
        for name in ("plaintext_file", "answer_file"):
            if getattr(a, name, None) and _inside_repo(getattr(a, name)) and root == ROOT:
                raise Stop(f"--{name.replace('_', '-')} is inside the repository; keep sentences and answers outside it")
        if a.cmd == "lock":
            data = Path(a.inp).read_bytes()
            env = lock(data, _read_text(a.answer_file), iterations=a.iterations)
            _write(a.out, (json.dumps(env, indent=1) + "\n").encode("utf-8"))
            print(f"locked {len(data)} bytes -> {a.out}")
            return 0
        if a.cmd == "unlock":
            try:
                env = json.loads(_read_text(a.lock))
            except ValueError as e:
                raise Stop(f"lock is not JSON: {e}")
            out = unlock(env, _read_text(a.answer_file))
            if out is None:
                print("the answer does not open this lock", file=sys.stderr)
                return 1
            if a.out:
                _write(a.out, out)
            else:
                sys.stdout.buffer.write(out)
            return 0
        book = Book.load(root, load_veto(a.veto))
        if a.cmd == "index":
            s = book.summary()
            if a.json:
                print(json.dumps(s, indent=1))
            else:
                print(f"{s['lines']} settled lines, {s['words']} words ({s['distinct_words']} distinct) "
                      f"on {len(s['pages'])} page(s): {', '.join(s['pages']) or '-'}")
            return 0
        if a.cmd == "encode":
            coords = encode(book, _read_text(a.plaintext_file), a.seed)
            text = " ".join(fmt(c) for c in coords) + "\n"
            if a.out:
                _write(a.out, text.encode("utf-8"))
                print(f"{len(coords)} coordinates -> {a.out}")
            else:
                sys.stdout.write(text)
            return 0
        if a.cmd == "decode":
            print(" ".join(decode(book, parse_coords(_read_text(a.cipher_file)))))
            return 0
        key = json.loads(_read_text(a.key))
        if a.cmd == "keysheet-check":
            errs = check_key(book, key)
            for e in errs:
                print(e, file=sys.stderr)
            print("key sheet is sound" if not errs else f"{len(errs)} problem(s)")
            return 1 if errs else 0
        if a.cmd == "keysheet-encode":
            seq = keysheet_encode(book, key, _read_text(a.plaintext_file))
            text = json.dumps({"key_id": key["key_id"], "sequence": seq}, indent=1) + "\n"
            if a.out:
                _write(a.out, text.encode("utf-8"))
                print(f"{len(seq)} key entries -> {a.out}")
            else:
                sys.stdout.write(text)
            return 0
    except Stop as e:
        print(f"stop: {e}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"stop: {e}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
