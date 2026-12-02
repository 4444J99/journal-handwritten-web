#!/usr/bin/env python3
"""Key Sheet and page:line:word book cipher (issue #52, contract
`docs/contracts/key-sheet-cipher.md`).

An author-operated, private tool. The author supplies the key sheet, the
sentence to encipher and any hints; this tool only checks the key against the
shared source-region manifest and the visibility policy, turns the sentence
into source coordinates, and resolves coordinates back to source regions. It
never invents a key, a message or a clue, never stores or prints the sentence,
and never writes its output inside the repository.

    python3 tools/key_sheet.py validate --manifest M --policy P --key K [--scope S] [--release-context C]
    python3 tools/key_sheet.py encipher --manifest M --policy P --key K \
        --plaintext-file PRIVATE.txt --out PRIVATE.json [--combinations-out PRIVATE.json] [--scope S] \
        [--release-context C]
    python3 tools/key_sheet.py resolve --manifest M diary1:1:1 diary1:2:3 ...

A reference is `page:line:word` (word atoms) or `page:line:word:glyph`
(glyph atoms). `line` counts the page's lines from 1 in reading order
(`global_line_index`); `word` and `glyph` count from 1 within their parent.

`cipher-public` is a public scope: the eligibility engine also needs the release
evidence (the exact output manifest and its clearance), given with
`--release-context` as for `tools/source_regions.py evaluate`. Its source
snapshots are historical, so the current source is resolved from this checkout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import source_regions as sr  # noqa: E402

KEY_SCHEMA = "versforms.key-sheet.v1"
CIPHER_SCHEMA = "versforms.book-cipher.v1"
METHOD_ID = "method:key-sheet-v1"
KEY_SCOPES = ("private-local", "author-cut-private", "cipher-public")
DUPLICATE_RULES = ("first", "cycle")
KEY_UNITS = ("word", "glyph")
SYNTHETIC_STATUS = "synthetic-fixture-not-authored"
# Text never belongs in a key sheet or in an output: the sentence, the clues
# and the solution stay in the author's private store.
FORBIDDEN_KEYS = set(sr.FORBIDDEN_TEXT_KEYS) | {
    "plaintext", "message", "clue", "clues", "hint", "hints", "solution", "answer",
}

METHOD = {
    "method_id": METHOD_ID,
    "kind": "book-cipher",
    "implementation": "tools/key_sheet.py",
    "status": "author-operated",
    "parameters": {"key": "page:line:word", "text_source": "author-supplied-only"},
    "limits": [
        "the key sheet, sentence, clues and solution are the author's and stay private",
        "enciphering a published poem needs its own cipher-public clearance",
    ],
}


class KeySheetError(Exception):
    """A key or a sentence the tool refuses; `report` says why."""

    def __init__(self, message: str, report: dict | None = None):
        super().__init__(message)
        self.report = report or {}


def _inside_repo(path: Path) -> bool:
    try:
        path.resolve().relative_to(ROOT.resolve())
        return True
    except ValueError:
        return False


def forbidden_fields(value: Any, path: str = "$") -> list[str]:
    """Every path in `value` whose key is a text field (sentence, clue, ...)."""
    found = []
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in FORBIDDEN_KEYS:
                found.append(f"{path}.{key}")
            found.extend(forbidden_fields(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            found.extend(forbidden_fields(child, f"{path}[{i}]"))
    return found


def _index(manifest: dict) -> dict:
    by_id = {a["atom_id"]: a for a in manifest.get("atoms", [])}
    lines_by_page: dict[str, list[dict]] = {}
    for atom in by_id.values():
        if atom.get("unit") == "line":
            lines_by_page.setdefault(atom["page_id"], []).append(atom)
    line_number: dict[str, int] = {}
    line_by_number: dict[tuple[str, int], str] = {}
    for page, lines in lines_by_page.items():
        lines.sort(key=lambda a: (a["source_ids"].get("global_line_index", 0), a["atom_id"]))
        for n, atom in enumerate(lines, 1):
            line_number[atom["atom_id"]] = n
            line_by_number[(page, n)] = atom["atom_id"]
    return {"by_id": by_id, "line_number": line_number, "line_by_number": line_by_number}


def _word_of(atom: dict, by_id: dict) -> dict | None:
    if atom.get("unit") == "word":
        return atom
    if atom.get("unit") == "glyph":
        parent = by_id.get(atom.get("parent_atom_id"))
        return parent if parent and parent.get("unit") == "word" else None
    return None


def reference(manifest: dict, atom_id: str, index: dict | None = None) -> str:
    """The `page:line:word[:glyph]` coordinate of a word or glyph atom."""
    index = index or _index(manifest)
    atom = index["by_id"].get(atom_id)
    if atom is None:
        raise KeyError(f"atom {atom_id} is not in the manifest")
    word = _word_of(atom, index["by_id"])
    if word is None:
        raise ValueError(f"atom {atom_id} is a {atom.get('unit')}, not a word or glyph")
    line = word.get("parent_atom_id")
    if line not in index["line_number"]:
        raise ValueError(f"atom {atom_id} has no line on its page")
    ref = f"{atom['page_id']}:{index['line_number'][line]}:{word['source_ids']['word_ordinal'] + 1}"
    if atom.get("unit") == "glyph":
        ref += f":{atom['source_ids']['glyph_ordinal'] + 1}"
    return ref


def resolve(manifest: dict, refs: list[str]) -> list[dict]:
    """Turn references back into atom ids and source-pixel boxes (never text)."""
    index = _index(manifest)
    children: dict[str, dict[int, str]] = {}
    for atom in index["by_id"].values():
        if atom.get("unit") == "word":
            children.setdefault(atom["parent_atom_id"], {})[atom["source_ids"]["word_ordinal"]] = atom["atom_id"]
        elif atom.get("unit") == "glyph":
            children.setdefault(atom["parent_atom_id"], {})[atom["source_ids"]["glyph_ordinal"]] = atom["atom_id"]
    out = []
    for ref in refs:
        parts = ref.split(":")
        if len(parts) not in (3, 4) or not all(p.isdigit() and int(p) > 0 for p in parts[1:]):
            raise ValueError(f"reference {ref!r} is not page:line:word or page:line:word:glyph")
        page, numbers = parts[0], [int(p) for p in parts[1:]]
        line = index["line_by_number"].get((page, numbers[0]))
        if line is None:
            raise KeyError(f"reference {ref!r}: page {page} has no line {numbers[0]}")
        atom_id = children.get(line, {}).get(numbers[1] - 1)
        if atom_id is None:
            raise KeyError(f"reference {ref!r}: line {numbers[0]} has no word {numbers[1]}")
        if len(numbers) == 3:
            atom_id = children.get(atom_id, {}).get(numbers[2] - 1)
            if atom_id is None:
                raise KeyError(f"reference {ref!r}: word {numbers[1]} has no glyph {numbers[2]}")
        atom = index["by_id"][atom_id]
        out.append({"ref": ref, "atom_id": atom_id, "unit": atom["unit"],
                    "page_id": atom["page_id"], "bbox": atom["region"]["bbox"]})
    return out


def key_sha256(key: dict) -> str:
    return hashlib.sha256(sr.canonical_bytes(key)).hexdigest()


def validate_key(key: dict, manifest: dict, policy: dict, scope: str = "private-local",
                 release_context: dict | None = None) -> dict:
    """Check a key sheet against the manifest and the policy for `scope`.

    `release_context` is the release evidence a public scope needs (the output
    manifest and its clearance), passed to the eligibility engine unchanged.

    Returns {ok, errors, warnings, missing_symbols, entries}. A key is usable
    only when `ok`; the eligibility engine decides every pool, veto and
    withheld rule, so a key is refused exactly where the engine refuses.
    """
    if scope not in KEY_SCOPES:
        raise ValueError(f"unknown key scope {scope!r}; expected one of {', '.join(KEY_SCOPES)}")
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(key, dict):
        return {"ok": False, "errors": ["key sheet must be a JSON object"], "warnings": [],
                "missing_symbols": [], "entries": []}
    if key.get("schema") not in (None, KEY_SCHEMA):
        errors.append(f"schema is {key.get('schema')!r}, expected {KEY_SCHEMA!r}")
    for path in forbidden_fields(key):
        errors.append(f"text field not allowed in a key sheet: {path}")
    if not key.get("key_id") or not isinstance(key.get("key_id"), str):
        errors.append("key_id must be a non-empty string")
    alphabet = key.get("alphabet")
    if (not isinstance(alphabet, list) or not alphabet
            or not all(isinstance(s, str) and s and not s.isspace() for s in alphabet)):
        errors.append("alphabet must be a non-empty list of non-blank strings")
        alphabet = []
    elif len(set(alphabet)) != len(alphabet):
        errors.append("alphabet lists a symbol twice")
    if key.get("case_fold") not in (None, True, False):
        errors.append("case_fold must be true or false")
    if key.get("case_fold") and len({s.lower() for s in alphabet}) != len(alphabet):
        errors.append("case_fold is on but two alphabet symbols differ only in case")
    entries = key.get("entries")
    if not isinstance(entries, list) or not entries:
        errors.append("entries must be a non-empty list")
        entries = []

    index = _index(manifest)
    by_id = index["by_id"]
    report = sr.evaluate(manifest, policy, scope, release_context=release_context)
    for reason in report["manifest_reasons"]:
        errors.append(f"{scope}: {reason}")
    symbol_count: dict[str, int] = {}
    checked = []
    for i, entry in enumerate(entries):
        where = f"entries[{i}]"
        if not isinstance(entry, dict):
            errors.append(f"{where}: must be an object")
            continue
        symbol = entry.get("symbol")
        if symbol not in alphabet:
            errors.append(f"{where}: symbol is not in the alphabet")
        else:
            symbol_count[symbol] = symbol_count.get(symbol, 0) + 1
        atom = by_id.get(entry.get("atom_id"))
        if atom is None:
            errors.append(f"{where}: atom {entry.get('atom_id')!r} is not in the manifest")
            continue
        if atom.get("unit") not in KEY_UNITS:
            errors.append(f"{where}: atom is a {atom.get('unit')}, a key entry must be a word or glyph")
            continue
        word = _word_of(atom, by_id)
        if word is None:
            errors.append(f"{where}: glyph has no parent word")
            continue
        if key.get("source_piece_id") and atom["piece_id"] != key["source_piece_id"]:
            errors.append(f"{where}: atom belongs to {atom['piece_id']}, not the key's source piece")
        if key.get("source_version_id") and atom["version_id"] != key["source_version_id"]:
            errors.append(f"{where}: atom belongs to version {atom['version_id']}, not the key's source version")
        if entry.get("page_id") != atom["page_id"]:
            errors.append(f"{where}: page_id disagrees with the atom")
        if entry.get("line_id") != word["source_ids"].get("line_id"):
            errors.append(f"{where}: line_id disagrees with the atom")
        if entry.get("word_ordinal") != word["source_ids"].get("word_ordinal"):
            errors.append(f"{where}: word_ordinal disagrees with the atom")
        if atom["unit"] == "glyph" and entry.get("glyph_ordinal") not in (None, atom["source_ids"].get("glyph_ordinal")):
            errors.append(f"{where}: glyph_ordinal disagrees with the atom")
        try:
            sr.lineage_closure(manifest, atom["atom_id"])
        except (KeyError, ValueError) as exc:
            errors.append(f"{where}: lineage does not close: {exc}")
        for reason in report["atom_reasons"].get(atom["atom_id"], []):
            errors.append(f"{where}: refused for {scope}: {reason}")
        checked.append({"symbol": symbol, "atom_id": atom["atom_id"],
                        "ref": reference(manifest, atom["atom_id"], index)})
    duplicates = sorted(s for s, n in symbol_count.items() if n > 1)
    if duplicates and key.get("duplicate_rule") not in DUPLICATE_RULES:
        errors.append(f"{len(duplicates)} symbol(s) have more than one entry; record duplicate_rule "
                      f"({' or '.join(DUPLICATE_RULES)})")
    if key.get("duplicate_rule") not in (None, *DUPLICATE_RULES):
        errors.append(f"duplicate_rule must be one of {', '.join(DUPLICATE_RULES)}")
    missing = [s for s in alphabet if s not in symbol_count]
    if missing:
        warnings.append(f"{len(missing)} alphabet symbol(s) have no entry; a sentence using them is refused")
    if report["warnings"]:
        warnings.extend(f"{scope}: {w}" for w in report["warnings"])
    return {"ok": not errors, "scope": scope, "key_id": key.get("key_id"),
            "errors": errors, "warnings": warnings, "missing_symbols": missing, "entries": checked}


def _tokens(plaintext: str, alphabet: list[str], case_fold: bool) -> tuple[list[list[tuple[int, str]]], list[dict]]:
    """Split the sentence into word groups of alphabet symbols (longest match first).

    Whitespace separates groups. Returns (groups, gaps); a gap names its offset
    and the unmatched character so the author can add it to the key.
    """
    fold = (lambda s: s.lower()) if case_fold else (lambda s: s)
    symbols = sorted(alphabet, key=len, reverse=True)
    groups: list[list[tuple[int, str]]] = [[]]
    gaps = []
    i = 0
    while i < len(plaintext):
        if plaintext[i].isspace():
            if groups[-1]:
                groups.append([])
            i += 1
            continue
        for symbol in symbols:
            if fold(plaintext[i:i + len(symbol)]) == fold(symbol):
                groups[-1].append((i, symbol))
                i += len(symbol)
                break
        else:
            gaps.append({"offset": i, "symbol": plaintext[i]})
            i += 1
    return [g for g in groups if g], gaps


def encipher(plaintext: str, key: dict, manifest: dict, policy: dict,
             scope: str = "private-local", release_context: dict | None = None) -> dict:
    """Encipher an author-supplied sentence with an author-supplied key.

    Returns the cipher record: groups of `page:line:word` references and the
    matching atom ids. The sentence itself is not in the result. Refuses an
    invalid key and stops at the first symbol the key cannot spell.
    """
    checked = validate_key(key, manifest, policy, scope, release_context)
    if not checked["ok"]:
        raise KeySheetError("key sheet is not usable for " + scope, checked)
    groups, gaps = _tokens(plaintext, key["alphabet"], bool(key.get("case_fold")))
    if not groups and not gaps:
        raise KeySheetError("the sentence is empty")
    by_symbol: dict[str, list[dict]] = {}
    for entry in checked["entries"]:
        by_symbol.setdefault(entry["symbol"], []).append(entry)
    for i, group in enumerate(groups):
        for offset, symbol in group:
            if symbol not in by_symbol:
                gaps.append({"offset": offset, "symbol": symbol})
    if gaps:
        gaps.sort(key=lambda g: g["offset"])
        raise KeySheetError("the key has no entry for some symbols; nothing was enciphered",
                            {"gaps": gaps})
    used: dict[str, int] = {}
    out_groups, atom_groups = [], []
    for group in groups:
        refs, atoms = [], []
        for _, symbol in group:
            options = by_symbol[symbol]
            n = used.get(symbol, 0)
            entry = options[n % len(options)] if key.get("duplicate_rule") == "cycle" else options[0]
            used[symbol] = n + 1
            refs.append(entry["ref"])
            atoms.append(entry["atom_id"])
        out_groups.append(refs)
        atom_groups.append(atoms)
    return {
        "schema": CIPHER_SCHEMA,
        "key_id": key["key_id"],
        "key_sha256": key_sha256(key),
        "manifest_sha256": sr.manifest_digest(manifest),
        "scope": scope,
        "symbols": sum(len(g) for g in out_groups),
        "groups": out_groups,
        "atom_ids": atom_groups,
    }


def cipher_combinations(manifest: dict, cipher: dict) -> dict:
    """The manifest plus one `cipher` combination atom per enciphered symbol.

    Each combination's input is the key entry's atom, so lineage closes back to
    the source line and scan; it carries no text and no position in the
    sentence beyond its ordinal.
    """
    atoms = []
    n = 0
    safe_key = "".join(c if c.isalnum() or c in "-_" else "-" for c in cipher["key_id"])
    for group in cipher["atom_ids"]:
        for atom_id in group:
            n += 1
            source = next(a for a in manifest["atoms"] if a["atom_id"] == atom_id)
            prefix = f"vf:atom:{source['piece_id']}/{source['version_id']}/{source['page_id']}/combination"
            atoms.append(sr.make_combination_atom(
                manifest, atom_id=f"{prefix}/cipher-{safe_key}-{n}", input_atom_ids=[atom_id],
                operation="cipher", method_id=METHOD_ID, rule="key-sheet:" + cipher["key_sha256"][:16]))
    return sr.add_combinations(manifest, atoms, methods=[METHOD])


def _private_path(path: Path, what: str) -> None:
    if _inside_repo(path):
        raise KeySheetError(f"{what} {path} is inside the repository; keep it in your private store")


def _load_key(path: Path) -> dict:
    key = sr.read_json(path)
    if _inside_repo(path) and (not isinstance(key, dict) or key.get("status") != SYNTHETIC_STATUS):
        raise KeySheetError(f"key sheet {path} is inside the repository; only a key marked "
                            f"{SYNTHETIC_STATUS!r} may live here")
    return key


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "encipher"):
        p = sub.add_parser(name)
        p.add_argument("--manifest", required=True, type=Path)
        p.add_argument("--policy", required=True, type=Path)
        p.add_argument("--key", required=True, type=Path)
        p.add_argument("--scope", default="private-local", choices=KEY_SCOPES)
        p.add_argument("--release-context", type=Path,
                       help="release evidence for cipher-public (output manifest and clearance), as for source_regions.py")
        if name == "encipher":
            p.add_argument("--plaintext-file", required=True, type=Path,
                           help="the sentence, in a private file outside the repository")
            p.add_argument("--out", required=True, type=Path, help="cipher record, outside the repository")
            p.add_argument("--combinations-out", type=Path,
                           help="manifest with the cipher combination atoms, outside the repository")
    p = sub.add_parser("resolve")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("refs", nargs="+")
    args = parser.parse_args(argv)
    try:
        manifest = sr.read_json(args.manifest)
        if args.command == "resolve":
            print(json.dumps(resolve(manifest, args.refs), indent=2))
            return 0
        key = _load_key(args.key)
        policy = sr.read_json(args.policy)
        context = None
        if args.release_context:
            context = sr.read_json(args.release_context)
            if not isinstance(context, dict):
                raise ValueError("--release-context must hold a JSON object")
            # As tools/source_regions.py evaluate: the file's snapshots are historical; resolve the current
            # source from this checkout.
            context.pop("source_snapshots", None)
            context["source_repo"] = ROOT
        if args.command == "validate":
            report = validate_key(key, manifest, policy, args.scope, context)
            print(json.dumps(report, indent=2))
            return 0 if report["ok"] else 1
        _private_path(args.plaintext_file, "sentence file")
        _private_path(args.out, "output")
        if args.combinations_out:
            _private_path(args.combinations_out, "combinations output")
        cipher = encipher(args.plaintext_file.read_text(encoding="utf-8"), key, manifest, policy, args.scope, context)
        sr.write_json(args.out, cipher)
        if args.combinations_out:
            combos = cipher_combinations(manifest, cipher)
            result = sr.verify_manifest(combos)
            if not result["ok"]:
                print(json.dumps(result, indent=2))
                return 1
            sr.write_json(args.combinations_out, combos)
        print(json.dumps({"out": str(args.out), "key_id": cipher["key_id"], "symbols": cipher["symbols"],
                          "groups": len(cipher["groups"])}, indent=2))
        return 0
    except KeySheetError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        if exc.report:
            print(json.dumps(exc.report, indent=2), file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
