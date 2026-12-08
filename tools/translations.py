#!/usr/bin/env python3
"""Translations of a poem version: contributor files, validation, reader sidecar (JHW #227).

The structure only. This tool never writes, suggests or generates translated
text: every line of a translation is typed by its translator into a
contributor file under ``source/translations/``. See ``docs/translations.md``
for the data model and ``source/translations/README.md`` for the contributor
procedure.

A contributor file is one translation of one version, of one type:

    source/translations/<versionId>/<versionId>.<language>.<type>.<translatorId>.json

Its lines align to the variorum line coordinates of that version (``L01``,
``L02``, ... poem-total, as ``tools/variorum_ast.py`` numbers them), and it
binds to the version's current source fingerprint, so a translation of a
reading that has since changed is reported as stale instead of shown beside
the wrong line.

    python3 tools/translations.py show --version p001-diary1-0
    python3 tools/translations.py template --version p001-diary1-0 --language el \\
        --type literal --translator-id author --translator-name "Name" --role author
    python3 tools/translations.py validate
    python3 tools/translations.py build            # exit 1 if site/data/translations.json is stale
    python3 tools/translations.py build --write    # regenerate site/data/translations.json

Exit status: 0 clean, 1 a problem was found (printed one per line), 2 bad arguments.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

import validate_coord

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = Path("source/translations")
SIDECAR = Path("site/data/translations.json")

FILE_FORMAT = "versforms-translation"
SIDECAR_FORMAT = "versforms-translations"
FORMAT_VERSION = 1

TYPES = ("literal", "creative")
ROLES = ("author", "collaborator")
STATUSES = ("draft", "preview", "public")  # the variorum's three-state pub_status
DIRECTIONS = ("ltr", "rtl")
# Statuses that enter the reader sidecar. Drafts never leave source/.
SIDECAR_STATUSES = ("preview", "public")
SOURCE_LANGUAGE = "en"

FIELDS = ("format", "formatVersion", "id", "pieceId", "versionId", "sourceFingerprint",
          "language", "direction", "type", "translator", "date", "status", "lines")
OPTIONAL_FIELDS = ("fixture",)
TRANSLATOR_FIELDS = ("id", "name", "role")
LINE_FIELDS = ("source", "text", "transclude")
TRANSCLUSION_RE = re.compile(r"^(vf-[a-z]\d{3,}\.[1-9]\d*)/(L\d{2})$")

# BCP 47, the subset a translation needs: language, optional script, optional
# region (e.g. el, ja-Jpan, sr-Cyrl-RS, ar, zh-Hant-TW).
LANGUAGE_RE = re.compile(r"^[a-z]{2,3}(?:-[A-Z][a-z]{3})?(?:-(?:[A-Z]{2}|\d{3}))?$")
SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
LINE_COORD_RE = re.compile(r"^L(\d{2})$")
FINGERPRINT_RE = re.compile(r"^sha256:[a-f0-9]{64}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ---------------------------------------------------------------- source lines

def load_repo(root: Path):
    """(canonical, reader data) for a checkout."""
    canonical = json.loads((root / "source" / "canonical.json").read_text(encoding="utf-8"))
    reader = json.loads((root / "site" / "data" / "j.json").read_text(encoding="utf-8"))
    return canonical, reader


def version_lines(canonical, version_id):
    """The variorum line coordinates of one version, in reading order.

    Returns [{"L": "L01", "P": "P01", "lineId": "diary1-0-0"}, ...]. The order
    and numbering are exactly ``tools/variorum_ast.load_canonical_piece``'s:
    members, then their blocks as stanzas, then each block's lines; ``L`` is
    poem-total. Raises KeyError for an unknown version.
    """
    versions = {v["id"]: v for v in canonical["versions"]}
    version = versions[version_id]
    blocks = {b["id"]: b for b in canonical["blocks"]}
    out = []
    stanza = 0
    for member in version["members"]:
        for block_id in member["blockIds"]:
            stanza += 1
            for line_id in blocks[block_id]["lineIds"]:
                out.append({"L": f"L{len(out) + 1:02d}", "P": f"P{stanza:02d}", "lineId": line_id})
    return out


def reader_text(reader, line_id):
    """The text the reader shows for a line: its accepted reading, else the stored line."""
    accepted = (reader.get("acceptedReadings") or {}).get(line_id)
    if isinstance(accepted, str):
        return accepted
    for page in reader["pages"]:
        if not line_id.startswith(page["id"] + "-"):
            continue
        for bi, b in enumerate(page["B"]):
            ids = b.get("lineIds") or [f"{page['id']}-{bi}-{li}" for li in range(len(b["L"]))]
            if line_id in ids:
                return b["L"][ids.index(line_id)]
    return None


def binding(reader, piece_id, version_id):
    entry = (reader.get("sourceBindings") or {}).get(f"{piece_id}/{version_id}") or {}
    return entry.get("sourceFingerprint")


# ------------------------------------------------------------------ validation

def is_real_date(value):
    if not isinstance(value, str) or not DATE_RE.match(value):
        return False
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def expected_id(record):
    t = record.get("translator") if isinstance(record.get("translator"), dict) else {}
    return f"{record.get('versionId')}.{record.get('language')}.{record.get('type')}.{t.get('id')}"


def validate_record(record, canonical, reader, rel=None, allow_fixture=False):
    """Problems with one contributor record (a list of strings; empty when valid)."""
    tag = rel or (record.get("id") if isinstance(record, dict) else "?")
    problems = []

    def bad(msg):
        problems.append(f"{tag}: {msg}")

    if not isinstance(record, dict):
        bad("not a JSON object")
        return problems
    unknown = sorted(set(record) - set(FIELDS) - set(OPTIONAL_FIELDS))
    if unknown:
        bad(f"unknown fields {unknown}")
    missing = [f for f in FIELDS if f not in record]
    if missing:
        bad(f"missing fields {missing}")
        return problems
    if record["format"] != FILE_FORMAT or record["formatVersion"] != FORMAT_VERSION:
        bad(f"format must be {FILE_FORMAT!r} version {FORMAT_VERSION}")
    if "fixture" in record:
        if record["fixture"] is not True:
            bad("fixture, when present, must be true")
        elif not allow_fixture:
            bad("a fixture record belongs in tests/fixtures/translations, never in source/translations")

    lang = record["language"]
    if not isinstance(lang, str) or not LANGUAGE_RE.match(lang):
        bad(f"language {lang!r} is not a BCP 47 tag such as el, ja-Jpan or sr-Cyrl-RS")
    elif lang.split("-")[0] == SOURCE_LANGUAGE:
        bad(f"language {lang!r} is the source language")
    if record["direction"] not in DIRECTIONS:
        bad(f"direction must be one of {list(DIRECTIONS)}")
    if record["type"] not in TYPES:
        bad(f"type must be one of {list(TYPES)}")
    if record["status"] not in STATUSES:
        bad(f"status must be one of {list(STATUSES)}")
    if not is_real_date(record["date"]):
        bad(f"date {record['date']!r} is not a real YYYY-MM-DD date")

    tr = record["translator"]
    if not isinstance(tr, dict):
        bad("translator must be an object with id, name, role")
    else:
        extra = sorted(set(tr) - set(TRANSLATOR_FIELDS))
        if extra:
            bad(f"translator has unknown fields {extra}")
        if not isinstance(tr.get("id"), str) or not SLUG_RE.match(tr.get("id") or ""):
            bad("translator.id must be a lowercase slug (a-z, 0-9, hyphen)")
        if not isinstance(tr.get("name"), str) or not tr.get("name", "").strip():
            bad("translator.name must be the name to credit")
        if tr.get("role") not in ROLES:
            bad(f"translator.role must be one of {list(ROLES)}")

    if record["id"] != expected_id(record):
        bad(f"id must be {expected_id(record)!r} (version.language.type.translator)")

    versions = {v["id"]: v for v in canonical["versions"]}
    version = versions.get(record["versionId"])
    if version is None:
        bad(f"no version {record['versionId']!r} in source/canonical.json")
        return problems
    if version["pieceId"] != record["pieceId"]:
        bad(f"version {record['versionId']!r} belongs to {version['pieceId']!r}, not {record['pieceId']!r}")

    fp = record["sourceFingerprint"]
    current = binding(reader, version["pieceId"], version["id"])
    if not isinstance(fp, str) or not FINGERPRINT_RE.match(fp):
        bad("sourceFingerprint must be sha256:<64 hex>")
    elif current is None:
        bad(f"no source binding for {version['pieceId']}/{version['id']} in site/data/j.json")
    elif fp != current:
        bad(f"stale: the source of {version['id']} has changed since this translation "
            f"(file {fp[:19]}..., now {current[:19]}...); check each line against the current reading, "
            "then set sourceFingerprint to the current value (`translations.py show` prints it)")

    coords = [ln["L"] for ln in version_lines(canonical, version["id"])]
    known = set(coords)
    lines = record["lines"]
    if not isinstance(lines, list) or not lines:
        bad("lines must be a non-empty list")
        return problems
    used = []
    for i, line in enumerate(lines, 1):
        where = f"line {i}"
        if not isinstance(line, dict):
            bad(f"{where}: not an object")
            continue
        extra = sorted(set(line) - set(LINE_FIELDS))
        if extra:
            bad(f"{where}: unknown fields {extra}")
        text, ref = line.get("text"), line.get("transclude")
        if (text is None) == (ref is None):
            bad(f"{where}: give exactly one of text or transclude")
        elif text is not None:
            if not isinstance(text, str) or not text.strip():
                bad(f"{where}: text is empty")
            elif "\n" in text or "\r" in text:
                bad(f"{where}: text holds a line break; one translation line per entry")
        elif not isinstance(ref, str) or not validate_coord.TRANSCLUSION_RE.fullmatch(ref):
            bad(f"{where}: transclude must be a version line coordinate such as vf-p001.2/L01")
        src = line.get("source")
        if not isinstance(src, list):
            bad(f"{where}: source must be a list of line coordinates such as [\"L01\"]")
            continue
        if len(set(src)) != len(src):
            bad(f"{where}: source repeats a coordinate")
        for c in src:
            if not isinstance(c, str) or not LINE_COORD_RE.match(c):
                bad(f"{where}: {c!r} is not a line coordinate (L01, L02, ...)")
            elif c not in known:
                bad(f"{where}: {c} is not a line of {version['id']} (it has L01-{coords[-1]})")
            else:
                used.append((i, c))

    if record["type"] == "literal":
        seen, last = {}, 0
        for i, c in used:
            n = int(c[1:])
            if c in seen:
                bad(f"line {i}: literal translation uses {c} again (already line {seen[c]})")
            seen.setdefault(c, i)
            if n < last:
                bad(f"line {i}: literal translation goes back to {c}; keep the source order")
            last = max(last, n)
        if any(isinstance(ln, dict) and ln.get("source") == [] for ln in lines):
            bad("literal translation has a line with no source; only a creative translation may add lines")
        if record["status"] != "draft":
            uncovered = [c for c in coords if c not in seen]
            if uncovered:
                bad(f"literal translation at {record['status']} leaves {', '.join(uncovered)} untranslated "
                    "(a partial literal translation stays draft)")
    return problems


def contributor_files(source_dir: Path):
    if not source_dir.is_dir():
        return []
    return sorted(p for p in source_dir.rglob("*.json") if p.is_file())


def load_records(root: Path, source_dir: Path | None = None, allow_fixture=False):
    """(records, problems) for every contributor file under source_dir."""
    source_dir = source_dir or (root / SOURCE_DIR)
    canonical, reader = load_repo(root)
    records, problems, ids = [], [], {}
    for path in contributor_files(source_dir):
        try:
            rel = str(path.relative_to(root))
        except ValueError:
            rel = str(path)
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            problems.append(f"{rel}: unreadable JSON ({e})")
            continue
        found = validate_record(record, canonical, reader, rel, allow_fixture=allow_fixture)
        if isinstance(record, dict) and isinstance(record.get("id"), str):
            if path.name != record["id"] + ".json":
                found.append(f"{rel}: file name must be {record['id']}.json")
            if path.parent.name != record.get("versionId"):
                found.append(f"{rel}: file must sit in a folder named for its version ({record.get('versionId')})")
            if record["id"] in ids:
                found.append(f"{rel}: id {record['id']} already used by {ids[record['id']]}")
            ids.setdefault(record["id"], rel)
        problems.extend(found)
        if not found:
            records.append(record)
    if not problems and any("transclude" in line for record in records for line in record["lines"]):
        try:
            records, ref_problems = resolve_transclusions(records, canonical, reader, version_registry(root))
            problems.extend(ref_problems)
        except (OSError, json.JSONDecodeError) as e:
            problems.append(f"site/data/ids.json: cannot resolve transclusions ({e})")
    return records, problems


# ---------------------------------------------------------------- transclusion

def version_registry(root: Path):
    """Permanent version id -> native version id. The permanent coordinate form is unchanged."""
    data = json.loads((root / "site/data/ids.json").read_text(encoding="utf-8"))
    return {ident: entry["native"] for ident, entry in data.get("ids", {}).items()
            if entry.get("kind") == "version" and isinstance(entry.get("native"), str)}


def resolve_transclusions(records, canonical, reader, registry):
    """Return deep-enough resolved records and coordinate-naming errors.

    A reference first reuses a matching contributor line (same language, type and
    translator) when one exists; otherwise it reads the referenced canonical
    version line. Contributor chains are followed with cycle detection.
    """
    versions = {v["id"]: v for v in canonical["versions"]}
    coords = {vid: {x["L"]: x for x in version_lines(canonical, vid)} for vid in versions}
    nodes = {}
    for record in records:
        tr = record.get("translator", {})
        for i, line in enumerate(record["lines"]):
            for coord in line.get("source", []):
                nodes[(record["language"], record["type"], tr.get("id"), record["versionId"], coord)] = (record, i)
    memo, visiting, errors = {}, [], []

    def value(record, i):
        key = (record["id"], i)
        line = record["lines"][i]
        if "text" in line:
            return line["text"]
        ref = line["transclude"]
        if key in memo:
            return memo[key]
        if key in visiting:
            errors.append(f"{record['id']}: transclusion cycle at {ref}")
            return None
        visiting.append(key)
        if not line.get("source"):
            errors.append(f"{record['id']}: line {i} transcludes {ref} but names no source line; "
                          "a reused line must say which source line it answers")
            visiting.pop()
            memo[key] = None
            return None
        match = TRANSCLUSION_RE.match(ref)
        native = registry.get(match.group(1)) if match else None
        coord = match.group(2) if match else None
        target = coords.get(native, {}).get(coord) if native else None
        if target is None:
            errors.append(f"{record['id']}: transclusion target {ref} does not exist")
            out = None
        else:
            tr = record.get("translator", {})
            linked = nodes.get((record["language"], record["type"], tr.get("id"), native, coord))
            out = value(*linked) if linked and linked != (record, i) else reader_text(reader, target["lineId"])
            if out is None and not linked:
                errors.append(f"{record['id']}: transclusion target {ref} has no readable line")
        visiting.pop()
        memo[key] = out
        return out

    resolved = []
    for record in records:
        copy = {**record, "lines": []}
        for i, line in enumerate(record["lines"]):
            text = value(record, i)
            copy["lines"].append({"source": list(line["source"]), "text": text} if text is not None else dict(line))
        resolved.append(copy)
    return resolved, errors


# --------------------------------------------------------------------- sidecar

def sidecar_entry(record, canonical):
    by_l = {ln["L"]: ln["lineId"] for ln in version_lines(canonical, record["versionId"])}
    return {
        "id": record["id"],
        "pieceId": record["pieceId"],
        "versionId": record["versionId"],
        "sourceFingerprint": record["sourceFingerprint"],
        "language": record["language"],
        "direction": record["direction"],
        "type": record["type"],
        "translator": {"name": record["translator"]["name"], "role": record["translator"]["role"]},
        "date": record["date"],
        "status": record["status"],
        "lines": [{"source": list(ln["source"]), "lineIds": [by_l[c] for c in ln["source"]], "text": ln["text"]}
                  for ln in record["lines"]],
    }


def build_sidecar(records, canonical, statuses=SIDECAR_STATUSES):
    """The reader sidecar for valid records, in a stable order."""
    chosen = [r for r in records if r["status"] in statuses]
    chosen.sort(key=lambda r: (r["pieceId"], r["versionId"], r["language"], TYPES.index(r["type"]), r["id"]))
    return {"format": SIDECAR_FORMAT, "formatVersion": FORMAT_VERSION,
            "translations": [sidecar_entry(r, canonical) for r in chosen]}


def sidecar_text(sidecar):
    return json.dumps(sidecar, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def public_sidecar(sidecar, bindings):
    """Only public translations of published versions whose fingerprint matches the release.

    ``bindings`` is the public build's {"piece/version": {"sourceFingerprint": ...}}.
    Anything else (preview status, an unpublished version, a source that changed)
    is left out: fail closed.
    """
    keep = []
    for t in (sidecar or {}).get("translations", []):
        b = (bindings or {}).get(f"{t.get('pieceId')}/{t.get('versionId')}") or {}
        if t.get("status") == "public" and b.get("sourceFingerprint") == t.get("sourceFingerprint"):
            keep.append(t)
    return {"format": SIDECAR_FORMAT, "formatVersion": FORMAT_VERSION, "translations": keep}


def check_sidecar(root: Path):
    """Problems for the check: invalid contributor files, or a sidecar out of step with them."""
    records, problems = load_records(root)
    canonical, _ = load_repo(root)
    want = sidecar_text(build_sidecar(records, canonical))
    path = root / SIDECAR
    if not path.is_file():
        problems.append(f"{SIDECAR} missing; run python3 tools/translations.py build --write")
    elif path.read_text(encoding="utf-8") != want:
        problems.append(f"{SIDECAR} is out of step with {SOURCE_DIR}; run python3 tools/translations.py build --write")
    return problems


# ------------------------------------------------------------------------ CLI

def find_version(canonical, version_id):
    for v in canonical["versions"]:
        if v["id"] == version_id:
            return v
    return None


def cmd_show(a, root):
    canonical, reader = load_repo(root)
    v = find_version(canonical, a.version)
    if v is None:
        print(f"no version {a.version!r}", file=sys.stderr)
        return 2
    print(f"{v['pieceId']} / {v['id']}")
    print(f"sourceFingerprint {binding(reader, v['pieceId'], v['id'])}")
    for ln in version_lines(canonical, v["id"]):
        print(f"{ln['L']}  {ln['P']}  {reader_text(reader, ln['lineId']) or ''}")
    return 0


def cmd_template(a, root):
    canonical, reader = load_repo(root)
    v = find_version(canonical, a.version)
    if v is None:
        print(f"no version {a.version!r}", file=sys.stderr)
        return 2
    record = {
        "format": FILE_FORMAT, "formatVersion": FORMAT_VERSION,
        "id": f"{v['id']}.{a.language}.{a.type}.{a.translator_id}",
        "pieceId": v["pieceId"], "versionId": v["id"],
        "sourceFingerprint": binding(reader, v["pieceId"], v["id"]),
        "language": a.language, "direction": a.direction, "type": a.type,
        "translator": {"id": a.translator_id, "name": a.translator_name, "role": a.role},
        "date": a.date or dt.date.today().isoformat(),
        "status": "draft",
        "lines": [{"source": [ln["L"]], "text": ""} for ln in version_lines(canonical, v["id"])],
    }
    text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    if a.write:
        path = root / SOURCE_DIR / v["id"] / f"{record['id']}.json"
        if path.exists():
            print(f"refused: {path.relative_to(root)} exists", file=sys.stderr)
            return 2
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.relative_to(root)} ({len(record['lines'])} empty lines to fill)")
    else:
        sys.stdout.write(text)
    return 0


def cmd_validate(a, root):
    source_dir = Path(a.dir).resolve() if a.dir else None
    records, problems = load_records(root, source_dir, allow_fixture=a.allow_fixture)
    for p in problems:
        print(p)
    print(f"translations: {len(records)} valid, {len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_build(a, root):
    records, problems = load_records(root)
    if problems:
        for p in problems:
            print(p)
        print("refused: fix the contributor files first; sidecar unchanged")
        return 1
    canonical, _ = load_repo(root)
    text = sidecar_text(build_sidecar(records, canonical))
    path = root / SIDECAR
    current = path.read_text(encoding="utf-8") if path.is_file() else None
    if current == text:
        print(f"{SIDECAR} up to date ({len(records)} valid contributor file(s))")
        return 0
    if not a.write:
        print(f"{SIDECAR} is stale; run with --write")
        return 1
    path.write_text(text, encoding="utf-8")
    print(f"wrote {SIDECAR}; run python3 tools/check.py --write to record its checksum")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=str(ROOT), help="repository root (default: this checkout)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show", help="print a version's line coordinates and current readings")
    s.add_argument("--version", required=True)
    t = sub.add_parser("template", help="a contributor file with one empty line per source line")
    t.add_argument("--version", required=True)
    t.add_argument("--language", required=True, help="BCP 47 tag, e.g. el, ja-Jpan, ar")
    t.add_argument("--type", required=True, choices=TYPES)
    t.add_argument("--translator-id", required=True, help="lowercase slug for the file name, e.g. author")
    t.add_argument("--translator-name", required=True, help="the name to credit")
    t.add_argument("--role", required=True, choices=ROLES)
    t.add_argument("--direction", default="ltr", choices=DIRECTIONS)
    t.add_argument("--date", help="YYYY-MM-DD (default today)")
    t.add_argument("--write", action="store_true", help="write it under source/translations/ instead of stdout")
    v = sub.add_parser("validate", help="check every contributor file")
    v.add_argument("--dir", help="validate this folder instead of source/translations")
    v.add_argument("--allow-fixture", action="store_true", help="accept fixture records (tests only)")
    b = sub.add_parser("build", help="check or regenerate site/data/translations.json")
    b.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.repo).resolve()
    if a.cmd == "template":
        if not LANGUAGE_RE.match(a.language) or a.language.split("-")[0] == SOURCE_LANGUAGE:
            print(f"refused: {a.language!r} is not a target-language BCP 47 tag", file=sys.stderr)
            return 2
        if not SLUG_RE.match(a.translator_id):
            print("refused: --translator-id must be a lowercase slug", file=sys.stderr)
            return 2
        if a.date and not is_real_date(a.date):
            print("refused: --date must be YYYY-MM-DD", file=sys.stderr)
            return 2
    return {"show": cmd_show, "template": cmd_template, "validate": cmd_validate, "build": cmd_build}[a.cmd](a, root)


if __name__ == "__main__":
    sys.exit(main())
