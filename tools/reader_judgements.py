#!/usr/bin/env python3
"""Readers' judgements of a page's form and mode (journal-handwritten-web #421, from #253 decision 11).

The author decided (#253) that a page's judgement fields, form and mode, "are filled three ways: he
assigns them, readers assign them, or they stay null". This tool keeps the readers' path: what
readers assign, recorded one assignment at a time in release/facsimile/reader-judgements.json
(append-only, like posted.json), and carried into release/facsimile/judgement.json only past the
author's threshold.

    python3 tools/reader_judgements.py add --page P --field form|mode --value V --date YYYY-MM-DD \\
                                           --source instagram|site|other
    python3 tools/reader_judgements.py vocab add --field form|mode --value V     # on the author's word
    python3 tools/reader_judgements.py threshold set N                           # on the author's word
    python3 tools/reader_judgements.py tally [--page P]
    python3 tools/reader_judgements.py apply
    python3 tools/reader_judgements.py check

The record holds page, field, value, date and source only. No commenter name, handle, comment text
or link is stored: the file's entries have exactly those five keys (and their number `n`), and the
tool has no option to carry anything else.

`value` must be a term of the file's `vocabulary` for that field (seeded with the examples the
author gave in #253). Any other value is refused (exit 2). A new term is added only with
`vocab add`, which the operator runs on the author's word.

`threshold` is null: how many reader assignments of one value make a judgement (#207: "perhaps
3 witnesses suggests one thing--5 another"; entries carry no reader identity, so the tool counts
assignments, not distinct readers) and the word shown for readers are Left open 10 in docs/decisions.md. While it is
null, `apply` writes nothing and judgement.json and the card are unchanged. Once the author sets
it, `apply` writes {value, by: "readers", count} into judgement.json for each page and field whose
most-assigned value has at least `threshold` assignments and no other value as many, and only where
the author has not set the field himself: an author value is never overwritten.

Append-only: `add` and `vocab add` only append. `check` (also run by tools/check.py) validates the
file and, where the base version can be read from git (origin/main, else main, as
tools/public_guard.py resolves its base), refuses a change that rewrote or removed an entry or a
vocabulary term instead of appending. A shallow checkout with neither ref (the GitHub workflows)
has no base to compare: `check` then says so on its output and checks the file alone.

Exit codes: 0 done; 1 check found problems; 2 refused (bad value, bad file).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import card_fields  # noqa: E402  (the repository's JSON Schema subset checker)

SCHEMA_PATH = ROOT / "schemas" / "reader-judgements.schema.json"
REL = Path("release") / "facsimile" / "reader-judgements.json"
JUDGEMENT_REL = Path("release") / "facsimile" / "judgement.json"
SCHEMA = "versforms.reader-judgements.v1"
JUDGEMENT_SCHEMA = "versforms.judgement.v1"
FIELDS = ("form", "mode")
SOURCES = ("instagram", "site", "other")
ENTRY_KEYS = ("n", "page", "field", "value", "date", "source")
TOP_KEYS = {"_doc", "schema", "vocabulary", "threshold", "entries"}
# The author's examples in #253 (decision 11).
SEED_VOCABULARY = {
    "form": ["free verse", "blank verse", "iambic", "stress"],
    "mode": ["aphorism", "romantic", "expressionist", "modernist"],
}
DOC = ("Readers' assignments of a page's judgement fields (author, #253 decision 11; #421). Append-only: "
       "one entry per reader assignment, holding page, field, value, date and source only (no name, handle, "
       "comment text or link). value is a term of vocabulary (seeded from the author's #253 examples; a term is "
       "added only on the author's word). threshold is null (Left open 10): while null nothing reaches "
       "judgement.json. Written by tools/reader_judgements.py.")
PAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
TERM_RE = re.compile(r"^[a-z][a-z \-]{0,38}[a-z]$")
EXIT_OK, EXIT_PROBLEMS, EXIT_REFUSED = 0, 1, 2


class Refused(Exception):
    pass


# ------------------------------------------------------------------ reading and validating

def empty_doc() -> dict:
    return {"_doc": DOC, "schema": SCHEMA,
            "vocabulary": {f: list(v) for f, v in SEED_VOCABULARY.items()},
            "threshold": None, "entries": []}


def _iso_day(text) -> bool:
    if not isinstance(text, str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", text):
        return False
    try:
        return dt.date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def page_ids(root: Path) -> set | None:
    """The page ids of source/canonical.json, or None where the checkout has no canonical source."""
    p = Path(root) / "source" / "canonical.json"
    if not p.is_file():
        return None
    doc = json.loads(p.read_text(encoding="utf-8"))
    return {pg["id"] for pg in doc.get("pages", []) if isinstance(pg, dict) and "id" in pg}


def problems(doc, pages: set | None = None) -> list[str]:
    """Every way `doc` departs from versforms.reader-judgements.v1 (schemas/reader-judgements.schema.json).
    Findings name keys, positions, pages and terms only."""
    if not isinstance(doc, dict):
        return ["the file is not an object"]
    out = []
    extra = set(doc) - TOP_KEYS
    if extra:
        out.append(f"unknown keys: {', '.join(sorted(extra))}")
    if doc.get("schema") != SCHEMA:
        out.append(f"schema is not {SCHEMA}")
    vocab = doc.get("vocabulary")
    if not isinstance(vocab, dict) or set(vocab) != set(FIELDS):
        out.append(f"vocabulary must have exactly the fields {', '.join(FIELDS)}")
        vocab = {}
    for f, terms in vocab.items():
        if not isinstance(terms, list) or not terms:
            out.append(f"vocabulary.{f} must be a non-empty list")
            continue
        for t in terms:
            if not isinstance(t, str) or not TERM_RE.match(t):
                out.append(f"vocabulary.{f}: a term must be 2-40 lower-case letters, spaces or hyphens")
        if len(set(map(str, terms))) != len(terms):
            out.append(f"vocabulary.{f} repeats a term")
    th = doc.get("threshold", "missing")
    if th == "missing":
        out.append("threshold is missing (null until the author sets it)")
    elif th is not None and (not isinstance(th, int) or isinstance(th, bool) or th < 1):
        out.append("threshold must be null or a whole number of at least 1")
    entries = doc.get("entries")
    if not isinstance(entries, list):
        out.append("entries is not a list")
        entries = []
    for i, e in enumerate(entries):
        where = f"entries[{i}]"
        if not isinstance(e, dict):
            out.append(f"{where} is not an object")
            continue
        if set(e) != set(ENTRY_KEYS):
            out.append(f"{where} must have exactly the keys {', '.join(ENTRY_KEYS)}")
            continue
        if e["n"] != i + 1 or isinstance(e["n"], bool):
            out.append(f"{where}: n must be {i + 1} (entries are numbered from 1 without gaps)")
        if not isinstance(e["page"], str) or not PAGE_RE.match(e["page"]):
            out.append(f"{where}: page is not a page id")
        elif pages is not None and e["page"] not in pages:
            out.append(f"{where}: page {e['page']} is not in source/canonical.json")
        if e["field"] not in FIELDS:
            out.append(f"{where}: field must be one of {', '.join(FIELDS)}")
        elif e["value"] not in (vocab.get(e["field"]) or []):
            out.append(f"{where}: value is not a term of vocabulary.{e['field']}")
        if not _iso_day(e["date"]):
            out.append(f"{where}: date must be a calendar date YYYY-MM-DD")
        if e["source"] not in SOURCES:
            out.append(f"{where}: source must be one of {', '.join(SOURCES)}")
    return out


def load(path: Path, pages: set | None = None) -> dict:
    """The record at `path`; a missing file is the empty record. Refused when malformed."""
    path = Path(path)
    if not path.is_file():
        return empty_doc()
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise Refused(f"cannot read {path.name}: {e}")
    found = problems(doc, pages)
    if found:
        raise Refused(f"{path.name}: " + "; ".join(found))
    return doc


def append_only_problems(old, new) -> list[str]:
    """How `new` fails to be `old` with entries and vocabulary terms only appended."""
    if not isinstance(old, dict) or not isinstance(new, dict):
        return []
    out = []
    old_e, new_e = old.get("entries") or [], new.get("entries") or []
    if len(new_e) < len(old_e):
        out.append(f"entries removed: {len(old_e)} before, {len(new_e)} now (the record is append-only)")
    for i, (a, b) in enumerate(zip(old_e, new_e)):
        if a != b:
            out.append(f"entries[{i}] was rewritten (the record is append-only)")
    for f in FIELDS:
        a = (old.get("vocabulary") or {}).get(f) or []
        b = (new.get("vocabulary") or {}).get(f) or []
        if b[:len(a)] != a:
            out.append(f"vocabulary.{f}: a term was removed or reordered (terms are only appended)")
    return out


def write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _save(path: Path, before: dict, after: dict, pages) -> None:
    found = problems(after, pages) + append_only_problems(before, after)
    if found:
        raise Refused("; ".join(found))
    write(path, after)


# ------------------------------------------------------------------ commands

def add(path: Path, page: str, field: str, value: str, date: str, source: str, pages=None) -> dict:
    """Append one reader assignment. Refused for an unknown page, field, source, date or a value
    outside the field's vocabulary."""
    doc = load(path, pages)
    if field not in FIELDS:
        raise Refused(f"field must be one of {', '.join(FIELDS)}")
    value = " ".join(str(value).split()).lower()
    if value not in doc["vocabulary"][field]:
        raise Refused(f"value is not a term of vocabulary.{field} ({', '.join(doc['vocabulary'][field])}); "
                      f"a new term is added with `vocab add` on the author's word")
    if source not in SOURCES:
        raise Refused(f"source must be one of {', '.join(SOURCES)}")
    if not _iso_day(date):
        raise Refused("date must be a calendar date YYYY-MM-DD")
    if not isinstance(page, str) or not PAGE_RE.match(page) or (pages is not None and page not in pages):
        raise Refused(f"page {page!r} is not a page of source/canonical.json")
    after = json.loads(json.dumps(doc))
    entry = {"n": len(after["entries"]) + 1, "page": page, "field": field, "value": value,
             "date": date, "source": source}
    after["entries"].append(entry)
    _save(path, doc, after, pages)
    return entry


def vocab_add(path: Path, field: str, value: str, pages=None) -> bool:
    """Append a term to the field's vocabulary (on the author's word). False when already present."""
    doc = load(path, pages)
    if field not in FIELDS:
        raise Refused(f"field must be one of {', '.join(FIELDS)}")
    value = " ".join(str(value).split()).lower()
    if not TERM_RE.match(value):
        raise Refused("a term must be 2-40 lower-case letters, spaces or hyphens")
    if value in doc["vocabulary"][field]:
        return False
    after = json.loads(json.dumps(doc))
    after["vocabulary"][field].append(value)
    _save(path, doc, after, pages)
    return True


def threshold_set(path: Path, n: int, pages=None) -> None:
    """Record the author's threshold: a number of reader assignments (Left open 10 until he sets it)."""
    doc = load(path, pages)
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise Refused("threshold must be a whole number of at least 1")
    after = dict(doc, threshold=n)
    _save(path, doc, after, pages)


def tally(doc: dict, page: str | None = None) -> dict:
    """{page: {field: {value: count}}}, for one page or all."""
    out: dict = {}
    for e in doc["entries"]:
        if page is not None and e["page"] != page:
            continue
        c = out.setdefault(e["page"], {}).setdefault(e["field"], Counter())
        c[e["value"]] += 1
    return {p: {f: dict(sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))) for f, c in sorted(fs.items())}
            for p, fs in sorted(out.items())}


def leader(counts: dict, threshold: int):
    """(value, count) of the one most-assigned value when it reaches the threshold; None when no
    value reaches it or two values tie at the top."""
    if not counts:
        return None
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    value, count = ranked[0]
    if count < threshold or (len(ranked) > 1 and ranked[1][1] == count):
        return None
    return value, count


def load_judgement_doc(path: Path) -> dict:
    if not Path(path).is_file():
        raise Refused(f"{Path(path).name} is missing")
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("schema") != JUDGEMENT_SCHEMA or not isinstance(doc.get("pages"), dict):
        raise Refused(f"{Path(path).name}: schema is not {JUDGEMENT_SCHEMA} with a pages object")
    return doc


def page_order(root: Path) -> list[str]:
    """Notebook order (source/canonical.json order.pages), as facsimile_post's judgement writer uses."""
    p = Path(root) / "source" / "canonical.json"
    if not p.is_file():
        return []
    return list(((json.loads(p.read_text(encoding="utf-8")).get("order") or {}).get("pages")) or [])


def apply(path: Path, judgement_path: Path, pages=None, order=None) -> list[str]:
    """Carry readers' judgements past the threshold into judgement.json. Returns one line per change
    or held field. Writes nothing while the threshold is null; never touches a by: author field.
    Pages are written in notebook order (`order`), the order tools/facsimile_post.py judgement keeps."""
    doc = load(path, pages)
    th = doc["threshold"]
    if th is None:
        return ["threshold is null (Left open 10): nothing applied"]
    jdoc = load_judgement_doc(judgement_path)
    jpages = jdoc["pages"]
    report, changed = [], False
    for page, fields in tally(doc).items():
        for field, counts in fields.items():
            current = (jpages.get(page) or {}).get(field)
            if isinstance(current, dict) and current.get("by") == "author":
                report.append(f"{page} {field}: kept (set by the author)")
                continue
            top = leader(counts, th)
            if top is None:
                if isinstance(current, dict) and current.get("by") == "readers":
                    report.append(f"{page} {field}: kept (no single value now reaches {th})")
                continue
            new = {"value": top[0], "by": "readers", "count": top[1]}
            if current == new:
                continue
            jpages.setdefault(page, {})[field] = new
            changed = True
            report.append(f"{page} {field}: {top[0]} (readers, {top[1]})")
    if changed:
        rank = {p: i for i, p in enumerate(order or [])}
        jdoc["pages"] = {p: {f: jpages[p][f] for f in FIELDS if f in jpages[p]}
                         for p in sorted(jpages, key=lambda p: (rank.get(p, len(rank)), p))}
        write(judgement_path, jdoc)
    return report


def _git_base_doc(root: Path, ref: str = "origin/main"):
    """The record at `ref`: the parsed document; None when the ref has no such file (a base from
    before this record existed). Raises Refused when the file is there but cannot be read."""
    path = f"{ref}:{REL.as_posix()}"
    try:
        exists = subprocess.run(["git", "-C", str(root), "cat-file", "-e", path],
                                capture_output=True, text=True, timeout=30).returncode == 0
        if not exists:
            return None
        r = subprocess.run(["git", "-C", str(root), "show", path], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        raise Refused(f"cannot read the base record at {ref}: {e}")
    if r.returncode != 0:
        raise Refused(f"cannot read the base record at {ref}")
    try:
        return json.loads(r.stdout)
    except ValueError as e:
        raise Refused(f"the base record at {ref} is not JSON: {e}")


BASE_REFS = ("origin/main", "main")


def base_doc(root: Path, base_ref: str | None = None):
    """(record at the base, ref used): the given ref, else origin/main, else main. (None, None) when
    none can be read (a shallow checkout); a ref that has no record yet gives an empty record; a record
    there that cannot be read raises Refused."""
    for ref in ([base_ref] if base_ref else list(BASE_REFS)):
        try:
            r = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", ref + "^{commit}"],
                               capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None, None
        if r.returncode != 0:
            continue
        doc = _git_base_doc(root, ref)
        return (doc if doc is not None else empty_doc()), ref
    return None, None


def check(root: Path = ROOT, base_ref: str | None = "", report=None) -> list[str]:
    """Problems with the committed record: its shape, its pages, and that it only appended to the
    base record. base_ref "" (default) resolves origin/main, else main; None skips the comparison;
    a named ref that is not a commit is a problem. `report`, when given, receives a note on the base."""
    root = Path(root)
    path = root / REL
    if not path.is_file():
        return [f"{REL.as_posix()} is missing"]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        return [f"{REL.as_posix()}: cannot read: {e}"]
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    out = [f"{REL.as_posix()}: schema: {p}" for p in card_fields.check(doc, schema, "file")]
    out += [f"{REL.as_posix()}: {p}" for p in problems(doc, page_ids(root))]
    if base_ref is not None:
        try:
            base, used = base_doc(root, base_ref or None)
        except Refused as e:
            return out + [f"{REL.as_posix()}: {e}"]
        if used is None and base_ref:
            out.append(f"{REL.as_posix()}: base {base_ref!r} is not a commit; cannot check append-only")
        elif used is None:
            if report:
                report("append-only: no origin/main or main in this checkout (shallow clone); file checked alone")
        else:
            if report:
                report(f"append-only: compared with {used}")
            out += [f"{REL.as_posix()}: {p}" for p in append_only_problems(base, doc)]
    return out


# ------------------------------------------------------------------ CLI

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=str(ROOT), help="repository checkout (default: this one)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="append one reader assignment")
    a.add_argument("--page", required=True)
    a.add_argument("--field", required=True, choices=FIELDS)
    a.add_argument("--value", required=True)
    a.add_argument("--date", required=True)
    a.add_argument("--source", required=True, choices=SOURCES)
    v = sub.add_parser("vocab", help="the vocabulary (add a term on the author's word)")
    vs = v.add_subparsers(dest="vcmd", required=True)
    va = vs.add_parser("add")
    va.add_argument("--field", required=True, choices=FIELDS)
    va.add_argument("--value", required=True)
    t = sub.add_parser("threshold", help="the threshold (set it on the author's word)")
    ts = t.add_subparsers(dest="tcmd", required=True)
    tset = ts.add_parser("set")
    tset.add_argument("n", type=int)
    ta = sub.add_parser("tally", help="count each value per page and field")
    ta.add_argument("--page")
    sub.add_parser("apply", help="carry judgements past the threshold into judgement.json")
    c = sub.add_parser("check", help="validate the record (tools/check.py runs this)")
    c.add_argument("--base", default="", help="git ref the record must only append to (default origin/main, else main)")
    c.add_argument("--no-base", action="store_true", help="check the file alone, without the append-only comparison")
    args = ap.parse_args(argv)

    root = Path(args.root)
    path = root / REL
    try:
        pages = page_ids(root)
        if args.cmd == "add":
            e = add(path, args.page, args.field, args.value, args.date, args.source, pages)
            print(f"added #{e['n']}: {e['page']} {e['field']} {e['value']} ({e['source']}, {e['date']})")
        elif args.cmd == "vocab":
            added = vocab_add(path, args.field, args.value, pages)
            print(("added" if added else "already present") + f": vocabulary.{args.field}")
        elif args.cmd == "threshold":
            threshold_set(path, args.n, pages)
            print(f"threshold: {args.n}")
        elif args.cmd == "tally":
            counts = tally(load(path, pages), args.page)
            if not counts:
                print("no reader assignments" + (f" for {args.page}" if args.page else ""))
            for page, fields in counts.items():
                for field, values in fields.items():
                    print(f"{page}  {field}  " + "  ".join(f"{val}: {n}" for val, n in values.items()))
        elif args.cmd == "apply":
            for line in apply(path, root / JUDGEMENT_REL, pages, page_order(root)):
                print(line)
        elif args.cmd == "check":
            found = check(root, None if args.no_base else args.base, report=print)
            for p in found:
                print(p)
            print(f"reader judgements: {len(found)} problem(s)")
            return EXIT_PROBLEMS if found else EXIT_OK
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return EXIT_REFUSED
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
