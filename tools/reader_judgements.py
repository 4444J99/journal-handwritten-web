#!/usr/bin/env python3
"""Readers' judgements of a page's form and mode (journal-handwritten-web #421).

The author decided (#253, decision 11 in docs/decisions.md "Card and metadata") that a page's
judgement fields, form and mode, are filled three ways: he assigns them, readers assign them, or
they stay null. This tool is the readers' path. It records what readers assign, one assignment per
entry, in release/facsimile/reader-judgements.json (schema versforms.reader-judgements.v1,
schemas/reader-judgements.schema.json), and, only once the author has set a threshold, applies a
value that enough readers gave to release/facsimile/judgement.json, which the card reads.

    python3 tools/reader_judgements.py add --page P --field form|mode --value V --date YYYY-MM-DD --source instagram|site|other
    python3 tools/reader_judgements.py vocab add --field form|mode --value V
    python3 tools/reader_judgements.py tally [--page P]
    python3 tools/reader_judgements.py apply [--dry-run]
    python3 tools/reader_judgements.py check

What is stored, and what is not
    An entry holds page, field, value, date and source, plus its position (n) and the digest of the
    entry before it (prev). No commenter name, handle, comment text or link is stored, and the file
    refuses any other key, so there is nowhere to put one.

Vocabulary
    A value must be one of the file's `vocabulary` terms for that field; anything else is refused
    (exit 2). The vocabulary was seeded with the examples the author gave in #253 (form: free verse,
    blank verse, iambic, stress; mode: aphorism, romantic, expressionist, modernist). `vocab add`
    adds a term; the operator runs it on the author's word. Terms are never removed or renamed.

Append-only
    `add` only appends. Entries are numbered from 1 without gaps and each carries the sha256 of the
    entry before it (canonical JSON: sorted keys, no spaces), so a rewritten or removed entry breaks
    the chain. `check` (run by tools/check.py) also compares the file with its committed version
    (git HEAD): every committed entry and vocabulary term must still be there, unchanged, in order.

Threshold
    `threshold` is null: the 3 and 5 thresholds and the word for readers are undecided (Left open 10
    in docs/decisions.md). While it is null nothing reaches judgement.json or the card, and `apply`
    writes nothing. There is deliberately no command that sets it: it is changed by hand in the file
    on the author's word. Once it is a whole number N, `apply` writes {value, by: "readers", count}
    into judgement.json for a page field where one value has at least N assignments and more than
    every other value (a tie applies nothing), and only where the author has not set that field
    himself. An author's value (by: author) is never overwritten or removed. Readers' entries in
    judgement.json are kept equal to what the record supports: `check` fails a by: readers entry
    that `apply` would not write.

Nothing here posts, sends, or decides an item the author left open. Output names pages, fields,
vocabulary terms and counts only.

Exit codes: 0 done; 1 check found problems; 2 refused (bad value, unknown page, malformed file).
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
REL = Path("release") / "facsimile" / "reader-judgements.json"
JUDGEMENT_REL = Path("release") / "facsimile" / "judgement.json"
SCHEMA_REL = Path("schemas") / "reader-judgements.schema.json"
SCHEMA = "versforms.reader-judgements.v1"
JUDGEMENT_SCHEMA = "versforms.judgement.v1"
FIELDS = ("form", "mode")
SOURCES = ("instagram", "site", "other")
TOP_KEYS = {"_doc", "schema", "fields", "sources", "vocabulary", "threshold", "entries"}
ENTRY_KEYS = {"n", "page", "field", "value", "date", "source", "prev"}
MAX_TERM = 60

EXIT_OK, EXIT_PROBLEMS, EXIT_REFUSED = 0, 1, 2


class Refused(Exception):
    pass


# ------------------------------------------------------------------ reading and validating

def digest(entry: dict) -> str:
    raw = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _iso_day(text) -> bool:
    if not isinstance(text, str) or len(text) != 10:
        return False
    try:
        return dt.date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def _term_ok(t) -> bool:
    return isinstance(t, str) and t == t.strip() and 0 < len(t) <= MAX_TERM and "\n" not in t


def page_ids(root: Path) -> list[str] | None:
    """The page ids of source/canonical.json, or None in a checkout without it."""
    p = Path(root) / "source" / "canonical.json"
    if not p.is_file():
        return None
    return list(json.loads(p.read_text(encoding="utf-8"))["order"]["pages"])


def validate(doc, pages: list[str] | None = None) -> list[str]:
    """Problems with a reader-judgements document (empty when valid)."""
    if not isinstance(doc, dict):
        return ["not a JSON object"]
    out = []
    if doc.get("schema") != SCHEMA:
        out.append(f"schema is not {SCHEMA}")
    extra = set(doc) - TOP_KEYS
    if extra:
        out.append("unexpected keys: " + ", ".join(sorted(extra)))
    missing = TOP_KEYS - {"_doc"} - set(doc)
    if missing:
        return out + ["missing keys: " + ", ".join(sorted(missing))]
    if doc["fields"] != list(FIELDS):
        out.append(f"fields must be {list(FIELDS)}")
    if doc["sources"] != list(SOURCES):
        out.append(f"sources must be {list(SOURCES)}")
    th = doc["threshold"]
    if th is not None and (not isinstance(th, int) or isinstance(th, bool) or th < 1):
        out.append("threshold must be null or a whole number from 1")
    vocab = doc["vocabulary"]
    if not isinstance(vocab, dict) or set(vocab) != set(FIELDS):
        return out + [f"vocabulary must have exactly the fields {list(FIELDS)}"]
    for f in FIELDS:
        terms = vocab[f]
        if not isinstance(terms, list) or not all(_term_ok(t) for t in terms):
            out.append(f"vocabulary.{f} must be a list of short one-line terms")
        elif len({t.casefold() for t in terms}) != len(terms):
            out.append(f"vocabulary.{f} repeats a term")
    entries = doc["entries"]
    if not isinstance(entries, list):
        return out + ["entries is not a list"]
    known = set(pages) if pages is not None else None
    prev = None
    for i, e in enumerate(entries):
        where = f"entries[{i}]"
        if not isinstance(e, dict) or set(e) != ENTRY_KEYS:
            out.append(f"{where} must have exactly the keys {sorted(ENTRY_KEYS)}")
            prev = digest(e) if isinstance(e, dict) else None
            continue
        if e["n"] != i + 1:
            out.append(f"{where}: n is not {i + 1}")
        if e["prev"] != prev:
            out.append(f"{where}: prev does not match the entry before it (an entry was rewritten or removed)")
        if not isinstance(e["page"], str) or (known is not None and e["page"] not in known):
            out.append(f"{where}: page is not a page of source/canonical.json")
        if e["field"] not in FIELDS:
            out.append(f"{where}: field is not one of {list(FIELDS)}")
        elif not isinstance(vocab.get(e["field"]), list) or e["value"] not in vocab[e["field"]]:
            out.append(f"{where}: value is not in vocabulary.{e['field']}")
        if not _iso_day(e["date"]):
            out.append(f"{where}: date is not YYYY-MM-DD")
        if e["source"] not in SOURCES:
            out.append(f"{where}: source is not one of {list(SOURCES)}")
        prev = digest(e)
    return out


def append_only_problems(old, new) -> list[str]:
    """Problems when `new` does not keep every entry and vocabulary term of `old` unchanged and in order."""
    out = []
    oe, ne = (old or {}).get("entries") or [], (new or {}).get("entries") or []
    if len(ne) < len(oe):
        out.append(f"entries: {len(oe) - len(ne)} committed entr(y/ies) removed")
    for i, e in enumerate(oe[:len(ne)]):
        if ne[i] != e:
            out.append(f"entries[{i}]: a committed entry was rewritten")
    for f in FIELDS:
        ov = ((old or {}).get("vocabulary") or {}).get(f) or []
        nv = ((new or {}).get("vocabulary") or {}).get(f) or []
        if nv[:len(ov)] != ov:
            out.append(f"vocabulary.{f}: a committed term was removed, renamed or moved")
    return out


def load(path: Path, pages: list[str] | None = None) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"cannot read {Path(path).name}: {e}")
    problems = validate(doc, pages)
    if problems:
        raise Refused(f"{Path(path).name}: " + "; ".join(problems))
    return doc


def write(path: Path, doc: dict) -> None:
    Path(path).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ operations

def add(doc: dict, *, page: str, field: str, value: str, date: str, source: str,
        pages: list[str] | None = None) -> dict:
    """A new document with one reader assignment appended. Refused when any part is not allowed."""
    if field not in FIELDS:
        raise Refused(f"field must be one of {', '.join(FIELDS)}")
    if value not in doc["vocabulary"][field]:
        raise Refused(f"value is not in vocabulary.{field} ({', '.join(doc['vocabulary'][field])}); "
                      f"a new term is added with `vocab add` on the author's word")
    if pages is not None and page not in pages:
        raise Refused("page is not a page of source/canonical.json")
    if not _iso_day(date):
        raise Refused("date must be a calendar date written YYYY-MM-DD")
    if source not in SOURCES:
        raise Refused(f"source must be one of {', '.join(SOURCES)}")
    new = copy.deepcopy(doc)
    prev = digest(new["entries"][-1]) if new["entries"] else None
    new["entries"].append({"n": len(new["entries"]) + 1, "page": page, "field": field, "value": value,
                           "date": date, "source": source, "prev": prev})
    return new


def vocab_add(doc: dict, *, field: str, value: str) -> dict:
    if field not in FIELDS:
        raise Refused(f"field must be one of {', '.join(FIELDS)}")
    if not _term_ok(value):
        raise Refused(f"a term is one line of 1 to {MAX_TERM} characters without surrounding spaces")
    if value.casefold() in {t.casefold() for t in doc["vocabulary"][field]}:
        raise Refused(f"vocabulary.{field} already has that term")
    new = copy.deepcopy(doc)
    new["vocabulary"][field].append(value)
    return new


def tally(doc: dict, page: str | None = None) -> dict:
    """{page: {field: {value: count}}}, pages and fields in first-seen order, values by count then name."""
    out: dict = {}
    for e in doc["entries"]:
        if page is not None and e["page"] != page:
            continue
        c = out.setdefault(e["page"], {}).setdefault(e["field"], {})
        c[e["value"]] = c.get(e["value"], 0) + 1
    return {p: {f: dict(sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))) for f, c in fs.items()}
            for p, fs in out.items()}


def qualifying(doc: dict) -> dict:
    """{page: {field: {value, by: readers, count}}} that the record supports at the current threshold.
    Empty while the threshold is null. A tie between the leading values applies nothing."""
    th = doc["threshold"]
    if th is None:
        return {}
    out: dict = {}
    for page, fields in tally(doc).items():
        for field, counts in fields.items():
            ranked = list(counts.items())
            value, n = ranked[0]
            if n >= th and (len(ranked) == 1 or ranked[1][1] < n):
                out.setdefault(page, {})[field] = {"value": value, "by": "readers", "count": n}
    return out


def load_judgement_doc(path: Path) -> dict:
    p = Path(path)
    if not p.is_file():
        return {"schema": JUDGEMENT_SCHEMA, "fields": list(FIELDS), "pages": {}}
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        raise Refused(f"cannot read {p.name}: {e}")
    if not isinstance(doc, dict) or doc.get("schema") != JUDGEMENT_SCHEMA or not isinstance(doc.get("pages"), dict):
        raise Refused(f"{p.name}: schema is not {JUDGEMENT_SCHEMA} with a pages object")
    return doc


def applied(doc: dict, judgement: dict) -> tuple[dict, list[str]]:
    """judgement.json as `apply` leaves it, and one line per change. Author entries are kept as they are;
    readers' entries become exactly what qualifies, and none is written over an author's field."""
    new = copy.deepcopy(judgement)
    pages = new["pages"]
    want = qualifying(doc)
    changes = []
    for page in sorted(set(pages) | set(want)):
        fields = pages.get(page) or {}
        for field in FIELDS:
            cur = fields.get(field)
            if isinstance(cur, dict) and cur.get("by") == "author":
                continue
            target = (want.get(page) or {}).get(field)
            if cur == target or (cur is None and target is None):
                continue
            if target is None:
                fields.pop(field, None)
                changes.append(f"{page}.{field}: readers' value removed (no longer reaches the threshold)")
            else:
                fields[field] = target
                changes.append(f"{page}.{field}: {target['value']} by readers ({target['count']})")
        if fields:
            pages[page] = fields
        else:
            pages.pop(page, None)
    new["pages"] = dict(sorted(pages.items()))
    return new, changes


def committed(root: Path, rel: Path):
    """The committed (git HEAD) version of a file as parsed JSON, or None when there is none."""
    try:
        r = subprocess.run(["git", "-C", str(root), "show", f"HEAD:{rel.as_posix()}"],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def check(root: Path = ROOT) -> list[str]:
    """Problems with the record: invalid, not append-only against HEAD, or judgement.json carrying a
    readers' value the record does not support. tools/check.py runs this."""
    root = Path(root)
    path = root / REL
    if not path.is_file():
        return []
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        return [f"{REL}: cannot read: {e}"]
    problems = [f"{REL}: {p}" for p in validate(doc, page_ids(root))]
    schema_path = root / SCHEMA_REL
    if schema_path.is_file():
        import card_fields  # the repository's JSON Schema subset checker (type, required, enum, const, $ref ...)
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        problems += [f"{REL}: {p} ({SCHEMA_REL.as_posix()})"
                     for p in card_fields.check(doc, schema, "reader-judgements")]
    if problems:
        return problems
    problems += [f"{REL}: {p}" for p in append_only_problems(committed(root, REL), doc)]
    try:
        judgement = load_judgement_doc(root / JUDGEMENT_REL)
    except Refused as e:
        return problems + [f"{JUDGEMENT_REL}: {e}"]
    _, changes = applied(doc, judgement)
    problems += [f"{JUDGEMENT_REL}: {c} (python3 tools/reader_judgements.py apply)" for c in changes]
    return problems


# ------------------------------------------------------------------ command line

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Readers' judgements of form and mode (#421).")
    ap.add_argument("--root", type=Path, default=ROOT, help="checkout to work in (default: this one)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="append one reader assignment")
    a.add_argument("--page", required=True)
    a.add_argument("--field", required=True)
    a.add_argument("--value", required=True)
    a.add_argument("--date", required=True)
    a.add_argument("--source", required=True)
    v = sub.add_parser("vocab", help="the vocabulary")
    vsub = v.add_subparsers(dest="vcmd", required=True)
    va = vsub.add_parser("add", help="add a term (on the author's word)")
    va.add_argument("--field", required=True)
    va.add_argument("--value", required=True)
    t = sub.add_parser("tally", help="count the values per page and field")
    t.add_argument("--page")
    p = sub.add_parser("apply", help="write qualifying readers' values into judgement.json")
    p.add_argument("--dry-run", action="store_true")
    sub.add_parser("check", help="validate the record and judgement.json")
    args = ap.parse_args(argv)

    root = Path(args.root)
    path = root / REL
    try:
        if args.cmd == "check":
            problems = check(root)
            for x in problems:
                print(x)
            print(f"reader judgements: {len(problems)} problem(s)")
            return EXIT_PROBLEMS if problems else EXIT_OK
        pages = page_ids(root)
        doc = load(path, pages)
        if args.cmd == "add":
            doc = add(doc, page=args.page, field=args.field, value=args.value, date=args.date,
                      source=args.source, pages=pages)
            write(path, doc)
            print(f"added entry {len(doc['entries'])}: {args.page}.{args.field} = {args.value} ({args.source}, {args.date})")
        elif args.cmd == "vocab":
            doc = vocab_add(doc, field=args.field, value=args.value)
            write(path, doc)
            print(f"vocabulary.{args.field}: added {args.value}")
        elif args.cmd == "tally":
            if args.page is not None and pages is not None and args.page not in pages:
                raise Refused("page is not a page of source/canonical.json")
            counts = tally(doc, args.page)
            th = doc["threshold"]
            print(f"threshold: {'null (nothing is applied)' if th is None else th}")
            if not counts:
                print("no reader assignments recorded" + (f" for {args.page}" if args.page else ""))
            for pg, fields in counts.items():
                for fld, c in fields.items():
                    print(f"{pg}  {fld}  " + "  ".join(f"{val}: {n}" for val, n in c.items()))
        elif args.cmd == "apply":
            jpath = root / JUDGEMENT_REL
            judgement = load_judgement_doc(jpath)
            if doc["threshold"] is None and not any(
                    isinstance(e, dict) and e.get("by") == "readers"
                    for fs in judgement["pages"].values() if isinstance(fs, dict) for e in fs.values()):
                print("threshold is null: nothing is applied (docs/decisions.md, Left open 10)")
                return EXIT_OK
            new, changes = applied(doc, judgement)
            for c in changes:
                print(c)
            if not changes:
                print("judgement.json already matches the readers' record")
            elif not args.dry_run:
                write(jpath, new)
                print(f"wrote {JUDGEMENT_REL}")
        return EXIT_OK
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
