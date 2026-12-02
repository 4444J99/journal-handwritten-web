#!/usr/bin/env python3
"""Private input/output contract for the later roots-and-glyphs phase (JHW #12).

The author asked that the language later be broken down to roots and glyphs
with his linguistics repositories (LingFrame, `4444J99/linguistic-atomization-
framework`). docs/integration/t10-handoff.md proposed a narrow local adapter:
this repository hands an immutable, exact-source packet to a pinned processor
and accepts back only spans that can be proved against that packet. This tool
is the journal side of that contract; it never runs, installs or downloads a
processor, and it never writes analysis into the reader or any public output.

    python3 tools/linguistic_packet.py export p001 p001-diary1-0 \
        --language en --script Latn \
        --processor-commit <40-hex LingFrame commit> --config lingframe.json \
        --out ~/private/p001.packet.json [--db studio-export.json]

    python3 tools/linguistic_packet.py verify ~/private/p001.packet.json \
        ~/private/p001.diagnostics.json [--db studio-export.json]

The language and script are the author's choice and are required arguments;
nothing here infers or defaults them. Packets contain poem text, so they may
only be written to a new private path outside site/, studio/, release/.
See docs/linguistic-packet.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

INPUT_CONTRACT = "versforms.linguistic-diagnostic.input.v1"
OUTPUT_CONTRACT = "versforms.linguistic-diagnostic.output.v1"
SOURCE_REPOSITORY = "4444J99/journal-handwritten-web"
PROCESSOR_REPOSITORY = "4444J99/linguistic-atomization-framework"
UNITS = ("grapheme", "letter", "syllable", "morpheme", "root", "word", "phrase", "line")
SPAN_KEYS = {"sourceLineId", "start", "end", "text", "unit"}
OPTIONAL_SPAN_KEYS = {"atomId", "parentAtomId", "label"}
FORBIDDEN_OUTPUT_PARTS = {"site", "studio", "release", "releases", "dist", "public"}
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
HASH = re.compile(r"sha256:[0-9a-f]{64}\Z")
LANGUAGE = re.compile(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*\Z")
SCRIPT = re.compile(r"[A-Z][a-z]{3}\Z")
MAX_BYTES = 8_000_000
MAX_SPANS = 200_000
MAX_LABEL = 200


class Invalid(ValueError):
    """The packet or the returned diagnostics cannot be proved against the source."""


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def sha(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def packet_digest(packet: dict) -> str:
    return sha(canonical(packet))


# --- grapheme boundaries -------------------------------------------------
# A conservative subset of UAX #29 extended grapheme cluster rules, without the
# third-party `regex` module: a span may not begin or end inside a cluster
# formed by CR LF (GB3), Hangul jamo/syllable sequences (GB6-8), extenders,
# ZWJ and spacing marks (GB9, GB9a), ZWJ emoji sequences (GB11) or regional
# indicator pairs (GB12-13). Prepend characters (GB9b) are not modelled; they
# do not occur in Latin-script text.

def _hangul(cp: int) -> str:
    if 0x1100 <= cp <= 0x115F or 0xA960 <= cp <= 0xA97C:
        return "L"
    if 0x1160 <= cp <= 0x11A7 or 0xD7B0 <= cp <= 0xD7C6:
        return "V"
    if 0x11A8 <= cp <= 0x11FF or 0xD7CB <= cp <= 0xD7FB:
        return "T"
    if 0xAC00 <= cp <= 0xD7A3:
        return "LV" if (cp - 0xAC00) % 28 == 0 else "LVT"
    return ""


def _extends(ch: str) -> bool:
    cp = ord(ch)
    return (unicodedata.category(ch) in {"Mn", "Me", "Mc"} or cp == 0x200D or cp == 0x200C
            or 0xFE00 <= cp <= 0xFE0F or 0xE0100 <= cp <= 0xE01EF
            or 0x1F3FB <= cp <= 0x1F3FF or 0xE0020 <= cp <= 0xE007F)


def _regional(ch: str) -> bool:
    return 0x1F1E6 <= ord(ch) <= 0x1F1FF


def _script_word(ch: str) -> str:
    return unicodedata.name(ch, "").split(" ", 1)[0]


# Indic_Conjunct_Break=Linker (Unicode 15.1, UAX #29 GB9c): only these six
# viramas join conjuncts. Tamil, Gurmukhi, Kannada and other viramas do not.
_LINKERS = frozenset({0x094D, 0x09CD, 0x0ACD, 0x0B4D, 0x0C4D, 0x0D4D})


def _linker(ch: str) -> bool:
    return ord(ch) in _LINKERS


def _conjunct_extend(ch: str) -> bool:
    """Indic_Conjunct_Break=Extend: the Extend set minus ZWNJ, which ends a
    conjunct (क्\u200cष is two clusters)."""
    return ord(ch) != 0x200C and _extends(ch)


def _consonant(ch: str) -> bool:
    """An Indic consonant letter (KA, SSA, NNNA ...), not an independent vowel."""
    name = unicodedata.name(ch, "")
    if unicodedata.category(ch) != "Lo" or " LETTER " not in name:
        return False
    rest = name.split(" LETTER ", 1)[1]
    return " " not in rest and len(rest) >= 2 and rest.endswith("A") and rest[0] not in "AEIOU"


def _conjunct(text: str, i: int) -> bool:
    """GB9c: Consonant [Extend Linker]* Linker [Extend Linker]* x Consonant.
    Indic viramas join a following consonant into one cluster, but only
    between two consonants of the same script; a word-final virama before a
    space or punctuation still ends its cluster. The Unicode database in the
    stdlib has no Indic_Conjunct_Break property, so script and role come from
    character names."""
    after = text[i]
    if not _consonant(after):
        return False
    script = _script_word(after)
    j, linked = i - 1, False
    while j >= 0 and (_conjunct_extend(text[j]) or _linker(text[j])):
        if _linker(text[j]):
            if _script_word(text[j]) != script:
                return False
            linked = True
        j -= 1
    return linked and j >= 0 and _consonant(text[j]) and _script_word(text[j]) == script


def is_boundary(text: str, i: int) -> bool:
    """True when offset i (in code points) is an extended grapheme boundary."""
    if i <= 0 or i >= len(text):
        return True
    before, after = text[i - 1], text[i]
    if before == "\r" and after == "\n":
        return False
    hb, ha = _hangul(ord(before)), _hangul(ord(after))
    if (hb == "L" and ha in {"L", "V", "LV", "LVT"}) or (hb in {"LV", "V"} and ha in {"V", "T"}) \
            or (hb in {"LVT", "T"} and ha == "T"):
        return False
    if _extends(after):
        return False
    if ord(before) == 0x200D:
        return False
    if _conjunct(text, i):
        return False
    if _regional(before) and _regional(after):
        run = 0
        j = i - 1
        while j >= 0 and _regional(text[j]):
            run += 1
            j -= 1
        return run % 2 == 0
    return True


# --- export ---------------------------------------------------------------

def _language_script(language, script) -> None:
    if not isinstance(language, str) or not LANGUAGE.fullmatch(language):
        raise Invalid("language must be an author-selected language tag (e.g. en)")
    if not isinstance(script, str) or not SCRIPT.fullmatch(script):
        raise Invalid("script must be an author-selected four-letter ISO 15924 code (e.g. Latn)")


def _processor(commit, config_sha) -> dict:
    if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        raise Invalid("processor commit must be a full 40-character lowercase commit id")
    if not isinstance(config_sha, str) or not HASH.fullmatch(config_sha):
        raise Invalid("processor config hash must be sha256:<64 hex>")
    return {"repository": PROCESSOR_REPOSITORY, "commit": commit, "configSha256": config_sha}


def source_commit(repo: Path) -> str:
    try:
        out = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True,
                             text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise Invalid("source commit cannot be read; export from a git checkout") from exc
    if not COMMIT.fullmatch(out):
        raise Invalid("unexpected source commit id")
    return out


def _snapshot(repo: Path, piece_id: str, version_id: str, db) -> dict:
    import post_poem
    import script_realizations as realizations
    try:
        policy = realizations.release_policy(repo, piece_id, db)
        snap = realizations.source_snapshot(repo, piece_id, version_id, db)
    except (realizations.Invalid, post_poem.Stop, OSError, KeyError, TypeError, ValueError) as exc:
        raise Invalid(f"exact source cannot be resolved: {exc}") from exc
    if policy["visibility"] == "withheld":
        raise Invalid("the author has withheld this piece; no packet is written")
    return snap


def build_packet(repo, piece_id, version_id, *, language, script, processor_commit,
                 config_sha256, db=None, commit=None) -> dict:
    """Exact lines of one existing version; text is copied, never normalised."""
    repo = Path(repo)
    _language_script(language, script)
    processor = _processor(processor_commit, config_sha256)
    snap = _snapshot(repo, piece_id, version_id, db)
    commit = commit if commit is not None else source_commit(repo)
    if not COMMIT.fullmatch(commit):
        raise Invalid("source commit must be a full 40-character lowercase commit id")
    return {
        "contract": INPUT_CONTRACT,
        "sourceRepository": SOURCE_REPOSITORY,
        "sourceCommit": commit,
        "sourceFiles": snap["provenance"]["files"],
        "pieceId": snap["pieceId"],
        "versionId": snap["versionId"],
        "sourceFingerprint": snap["versionFingerprint"],
        "language": language,
        "script": script,
        "lines": [{"sourceLineId": row["lineId"], "text": row["text"]} for row in snap["lines"]],
        "processor": processor,
    }


def private_destination(path) -> Path:
    path = Path(os.path.abspath(os.path.expanduser(str(path))))
    if any(part.casefold() in FORBIDDEN_OUTPUT_PARTS for part in path.parts):
        raise Invalid("packets hold poem text: write them outside site, studio, release, dist or public")
    if not path.parent.is_dir():
        raise Invalid("destination directory does not exist")
    # Resolve the existing parent before applying the public-output rule;
    # otherwise an innocently named symlink can point into site/public.
    resolved = path.parent.resolve(strict=True) / path.name
    if any(part.casefold() in FORBIDDEN_OUTPUT_PARTS for part in resolved.parts):
        raise Invalid("packets hold poem text: write them outside site, studio, release, dist or public")
    if path.exists() or path.is_symlink():
        raise Invalid("destination already exists; choose a new private path")
    return path


def write_private(path: Path, value: dict) -> None:
    data = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)


# --- verify ---------------------------------------------------------------

def _load(path) -> dict:
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise Invalid(f"{path.name}: not a regular file")
    if path.stat().st_size > MAX_BYTES:
        raise Invalid(f"{path.name}: larger than {MAX_BYTES} bytes")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Invalid(f"{path.name}: not UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise Invalid(f"{path.name}: must be a JSON object")
    return value


def check_packet(packet: dict) -> dict:
    """Structural check; returns {sourceLineId: text}."""
    keys = {"contract", "sourceRepository", "sourceCommit", "sourceFiles", "pieceId", "versionId",
            "sourceFingerprint", "language", "script", "lines", "processor"}
    if not isinstance(packet, dict) or set(packet) != keys:
        raise Invalid("packet fields differ from the input contract")
    if packet["contract"] != INPUT_CONTRACT or packet["sourceRepository"] != SOURCE_REPOSITORY:
        raise Invalid("not a journal linguistic input packet")
    if not isinstance(packet["sourceCommit"], str) or not COMMIT.fullmatch(packet["sourceCommit"]):
        raise Invalid("packet source commit is malformed")
    if not isinstance(packet["sourceFingerprint"], str) or not HASH.fullmatch(packet["sourceFingerprint"]):
        raise Invalid("packet source fingerprint is malformed")
    _language_script(packet["language"], packet["script"])
    p = packet["processor"]
    if not isinstance(p, dict) or set(p) != {"repository", "commit", "configSha256"} \
            or p["repository"] != PROCESSOR_REPOSITORY:
        raise Invalid("packet processor identity is malformed")
    _processor(p["commit"], p["configSha256"])
    lines = packet["lines"]
    if not isinstance(lines, list) or not lines:
        raise Invalid("packet has no lines")
    out = {}
    for line in lines:
        if not isinstance(line, dict) or set(line) != {"sourceLineId", "text"} \
                or not isinstance(line["sourceLineId"], str) or not line["sourceLineId"] \
                or not isinstance(line["text"], str):
            raise Invalid("packet line is malformed")
        if line["sourceLineId"] in out:
            raise Invalid("duplicate source line id in packet")
        out[line["sourceLineId"]] = line["text"]
    return out


def check_current(packet: dict, repo, db=None) -> None:
    """The packet must still describe the current exact reading of its version."""
    snap = _snapshot(Path(repo), packet["pieceId"], packet["versionId"], db)
    if snap["versionFingerprint"] != packet["sourceFingerprint"]:
        raise Invalid("packet is stale: the version's reading changed since export; export again")
    current = [{"sourceLineId": r["lineId"], "text": r["text"]} for r in snap["lines"]]
    if current != packet["lines"]:
        raise Invalid("packet lines differ from the current exact source")


def verify_diagnostics(packet: dict, diagnostics: dict) -> dict:
    """Accept returned spans only when each is the exact source substring it names."""
    lines = check_packet(packet)
    keys = {"contract", "input", "processor", "spans"}
    if not isinstance(diagnostics, dict) or set(diagnostics) != keys:
        raise Invalid("diagnostics fields differ from the output contract")
    if diagnostics["contract"] != OUTPUT_CONTRACT:
        raise Invalid("not a journal linguistic diagnostics file")
    expected_input = {"packetSha256": packet_digest(packet), "sourceFingerprint": packet["sourceFingerprint"]}
    if diagnostics["input"] != expected_input:
        raise Invalid("diagnostics were produced from a different packet")
    if diagnostics["processor"] != packet["processor"]:
        raise Invalid("diagnostics processor/commit/config differ from the packet")
    spans = diagnostics["spans"]
    if not isinstance(spans, list) or not spans:
        raise Invalid("diagnostics have no spans")
    if len(spans) > MAX_SPANS:
        raise Invalid("too many spans")
    counts = {unit: 0 for unit in UNITS}
    for n, span in enumerate(spans):
        where = f"span {n}"
        if not isinstance(span, dict) or not SPAN_KEYS <= set(span) \
                or set(span) - SPAN_KEYS - OPTIONAL_SPAN_KEYS:
            raise Invalid(f"{where}: fields differ from the span contract")
        line_id = span["sourceLineId"]
        if line_id not in lines:
            raise Invalid(f"{where}: unknown source line id")
        text = lines[line_id]
        start, end = span["start"], span["end"]
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text):
            raise Invalid(f"{where}: offsets outside the line (code points, end exclusive)")
        if span["text"] != text[start:end]:
            raise Invalid(f"{where}: text is not the exact source substring at its offsets")
        if not is_boundary(text, start) or not is_boundary(text, end):
            raise Invalid(f"{where}: offsets split a grapheme cluster")
        if span["unit"] not in counts:
            raise Invalid(f"{where}: unit must be one of {', '.join(UNITS)}")
        for key in ("atomId", "parentAtomId", "label"):
            if key in span and (not isinstance(span[key], str) or not span[key] or len(span[key]) > MAX_LABEL):
                raise Invalid(f"{where}: {key} must be a short non-empty string (processor-local)")
        counts[span["unit"]] += 1
    return {"pieceId": packet["pieceId"], "versionId": packet["versionId"],
            "sourceFingerprint": packet["sourceFingerprint"], "spans": len(spans),
            "units": {k: v for k, v in counts.items() if v}}


# --- CLI ------------------------------------------------------------------

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    ex = sub.add_parser("export", help="write a private exact-source input packet")
    ex.add_argument("piece")
    ex.add_argument("version")
    ex.add_argument("--language", required=True)
    ex.add_argument("--script", required=True)
    ex.add_argument("--processor-commit", required=True)
    ex.add_argument("--config", required=True, type=Path, help="processor config file (hashed, not copied)")
    ex.add_argument("--out", required=True, type=Path)
    ve = sub.add_parser("verify", help="prove returned spans against the packet and current source")
    ve.add_argument("packet", type=Path)
    ve.add_argument("diagnostics", type=Path)
    for command in (ex, ve):
        command.add_argument("--repo", type=Path, default=ROOT)
        command.add_argument("--db", type=Path, help="explicit studio export (adds accepted corrections and sort)")
    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            config = Path(args.config)
            if config.is_symlink() or not config.is_file() or config.stat().st_size > MAX_BYTES:
                raise Invalid("processor config must be a regular file")
            out = private_destination(args.out)
            packet = build_packet(args.repo, args.piece, args.version, language=args.language,
                                  script=args.script, processor_commit=args.processor_commit,
                                  config_sha256=sha(config.read_bytes()), db=args.db)
            write_private(out, packet)
            print(json.dumps({"written": str(out), "lines": len(packet["lines"]),
                              "sourceFingerprint": packet["sourceFingerprint"],
                              "packetSha256": packet_digest(packet)}, indent=2))
        else:
            packet = _load(args.packet)
            check_packet(packet)
            check_current(packet, args.repo, args.db)
            print(json.dumps(verify_diagnostics(packet, _load(args.diagnostics)), indent=2, sort_keys=True))
    except Invalid as exc:
        print(f"linguistic_packet: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
