#!/usr/bin/env python3
"""Discourse track: the labelled scaffold for machine-generated commentary (JHW #269).

The structure only. This tool never writes, suggests or generates commentary. It
validates entry files that a separate, declared generation run produced, and builds
the section of the site that shows them: ``site/discourse/index.html`` (the entries)
and ``site/discourse/methods.html`` (how every entry was made, and the declared
methods). The section has its own layout and a permanent, visible label on every
page. Nothing here is linked from, or loaded by, a poem's own page.

Author constraints (#207, docs/decisions.md): generated verdicts are never put under
a real critic's name; machine output is labelled and its method is published; it lives
in its own venue, never on the poem's own page.

    source/discourse/methods.json                         declared methods (a registry)
    source/discourse/entries/<pieceId>/<entryId>.json     one entry: one generated text

    python3 tools/discourse.py validate                   check methods and every entry
    python3 tools/discourse.py build                      exit 1 if site/discourse/ is stale
    python3 tools/discourse.py build --write              regenerate site/discourse/

An entry renders only through ``render_entry``, which refuses one without the label,
a declared method, the prompt, the model or the date; a build with any invalid entry
or method writes nothing. See docs/discourse.md.

Exit status: 0 clean, 1 a problem was found (printed one per line), 2 bad arguments.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = Path("source/discourse")
METHODS_FILE = SOURCE_DIR / "methods.json"
ENTRIES_DIR = SOURCE_DIR / "entries"
OUT_DIR = Path("site/discourse")
INDEX_PAGE = "index.html"
METHODS_PAGE = "methods.html"
OUTPUTS = (INDEX_PAGE, METHODS_PAGE)

TOOL_VERSION = "discourse/1"
ENTRY_FORMAT = "versforms-discourse-entry"
METHODS_FORMAT = "versforms-discourse-methods"
FORMAT_VERSION = 1

# The permanent label. Every page of the section shows it at the top, and every entry
# carries it in its own file and on its own block. Plain functional words (CLAUDE.md).
LABEL = "Machine-generated"

VOICES = ("critical", "poetic")
STATUSES = ("draft", "public")  # drafts never leave source/
PUBLISHED_STATUSES = ("public",)

ENTRY_FIELDS = ("format", "formatVersion", "id", "pieceId", "method", "label",
                "prompt", "model", "date", "status", "text")
ENTRY_OPTIONAL = ("versionId", "fixture")
METHOD_FIELDS = ("id", "name", "voice", "description", "derivedFrom", "declared")
METHOD_OPTIONAL = ("fixture",)

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class Unrenderable(ValueError):
    """An entry that cannot be shown with its label and its method."""


# ---------------------------------------------------------------- inputs

def is_real_date(s) -> bool:
    if not isinstance(s, str) or not DATE_RE.match(s):
        return False
    try:
        dt.date.fromisoformat(s)
    except ValueError:
        return False
    return True


def nonempty_str(v) -> bool:
    return isinstance(v, str) and v.strip() != ""


def load_pieces(root: Path):
    """[(pieceId, [versionIds])] in canonical order."""
    canonical = json.loads((root / "source" / "canonical.json").read_text(encoding="utf-8"))
    return [(p["id"], list(p.get("versionIds") or [])) for p in canonical["pieces"]]


def read_json(path: Path, root: Path, problems: list[str]):
    rel = path.relative_to(root) if path.is_relative_to(root) else path
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if value is None:
            problems.append(f"{rel}: JSON null is not an object")
        return value
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        problems.append(f"{rel}: not readable JSON ({e.__class__.__name__})")
        return None


def validate_method(m, where: str, allow_fixture: bool) -> list[str]:
    if not isinstance(m, dict):
        return [f"{where}: a method must be an object"]
    out = []
    keys = set(m)
    for k in METHOD_FIELDS:
        if k not in keys:
            out.append(f"{where}: missing {k}")
    for k in sorted(keys - set(METHOD_FIELDS) - set(METHOD_OPTIONAL)):
        out.append(f"{where}: unknown field {k!r}")
    if m.get("fixture") is not None and m.get("fixture") is not True:
        out.append(f"{where}: fixture must be true or absent")
    if m.get("fixture") and not allow_fixture:
        out.append(f"{where}: fixture method outside tests")
    if "id" in m and not (isinstance(m["id"], str) and SLUG_RE.match(m["id"])):
        out.append(f"{where}: id must be a lowercase slug")
    if "name" in m and not nonempty_str(m["name"]):
        out.append(f"{where}: name must be a non-empty string")
    if "voice" in m and m["voice"] not in VOICES:
        out.append(f"{where}: voice must be one of {', '.join(VOICES)}")
    if "description" in m and not nonempty_str(m["description"]):
        out.append(f"{where}: description must be a non-empty string")
    if "declared" in m and not is_real_date(m["declared"]):
        out.append(f"{where}: declared must be a real YYYY-MM-DD date")
    derived = m.get("derivedFrom")
    if "derivedFrom" in m:
        if not isinstance(derived, list) or not all(nonempty_str(s) for s in derived):
            out.append(f"{where}: derivedFrom must be a list of non-empty strings")
        elif nonempty_str(m.get("name")):
            # The method is shown under its own name, never under the name of a person
            # whose published method it was derived from (#207).
            name = m["name"].casefold()
            for source in derived:
                if source.strip().casefold() in name:
                    out.append(f"{where}: name contains {source!r} from derivedFrom; "
                               "a method is never shown under a real person's name")
    return out


def load_methods(root: Path, allow_fixture: bool = False):
    """({methodId: method}, [method ids in file order], problems)."""
    problems: list[str] = []
    path = root / METHODS_FILE
    if not path.is_file():
        return {}, [], [f"{METHODS_FILE}: missing"]
    doc = read_json(path, root, problems)
    if doc is None:
        return {}, [], problems
    if not isinstance(doc, dict):
        return {}, [], [f"{METHODS_FILE}: must be an object"]
    if doc.get("format") != METHODS_FORMAT or doc.get("formatVersion") != FORMAT_VERSION:
        problems.append(f"{METHODS_FILE}: format must be {METHODS_FORMAT!r} version {FORMAT_VERSION}")
    extra = set(doc) - {"format", "formatVersion", "methods"}
    for k in sorted(extra):
        problems.append(f"{METHODS_FILE}: unknown field {k!r}")
    methods = doc.get("methods")
    if not isinstance(methods, list):
        problems.append(f"{METHODS_FILE}: methods must be a list")
        return {}, [], problems
    out, order = {}, []
    for i, m in enumerate(methods):
        where = f"{METHODS_FILE}: methods[{i}]"
        errs = validate_method(m, where, allow_fixture)
        problems.extend(errs)
        if errs:
            continue
        if m["id"] in out:
            problems.append(f"{where}: duplicate id {m['id']!r}")
            continue
        out[m["id"]] = m
        order.append(m["id"])
    return out, order, problems


def validate_entry(e, where: str, pieces: dict, methods: dict, allow_fixture: bool) -> list[str]:
    if not isinstance(e, dict):
        return [f"{where}: an entry must be an object"]
    out = []
    keys = set(e)
    for k in ENTRY_FIELDS:
        if k not in keys:
            out.append(f"{where}: missing {k}")
    for k in sorted(keys - set(ENTRY_FIELDS) - set(ENTRY_OPTIONAL)):
        # No byline, critic, author or attribution field exists: an unknown field is refused.
        out.append(f"{where}: unknown field {k!r}")
    if e.get("format", ENTRY_FORMAT) != ENTRY_FORMAT or e.get("formatVersion", FORMAT_VERSION) != FORMAT_VERSION:
        out.append(f"{where}: format must be {ENTRY_FORMAT!r} version {FORMAT_VERSION}")
    if e.get("fixture") is not None and e.get("fixture") is not True:
        out.append(f"{where}: fixture must be true or absent")
    if e.get("fixture") and not allow_fixture:
        out.append(f"{where}: fixture entry outside tests")
    if "id" in e and not (isinstance(e["id"], str) and SLUG_RE.match(e["id"])):
        out.append(f"{where}: id must be a lowercase slug")
    if "label" in e and e["label"] != LABEL:
        out.append(f"{where}: label must be exactly {LABEL!r}")
    if "pieceId" in e and e["pieceId"] not in pieces:
        out.append(f"{where}: unknown pieceId {e['pieceId']!r}")
    if "versionId" in e and e.get("pieceId") in pieces and e["versionId"] not in pieces[e["pieceId"]]:
        out.append(f"{where}: versionId {e['versionId']!r} is not a version of {e['pieceId']}")
    if "method" in e and e["method"] not in methods:
        out.append(f"{where}: method {e['method']!r} is not declared in {METHODS_FILE}")
    for k in ("prompt", "model"):
        if k in e and not nonempty_str(e[k]):
            out.append(f"{where}: {k} must be a non-empty string")
    if "date" in e and not is_real_date(e["date"]):
        out.append(f"{where}: date must be a real YYYY-MM-DD date")
    if "status" in e and e["status"] not in STATUSES:
        out.append(f"{where}: status must be one of {', '.join(STATUSES)}")
    text = e.get("text")
    if "text" in e and (not isinstance(text, list) or not text or not all(nonempty_str(p) for p in text)):
        out.append(f"{where}: text must be a non-empty list of non-empty paragraphs")
    return out


def load_entries(root: Path, methods: dict, pieces: dict, source_dir: Path | None = None,
                 allow_fixture: bool = False):
    """(valid entries, problems). Files live at entries/<pieceId>/<entryId>.json."""
    base = source_dir or (root / ENTRIES_DIR)
    problems: list[str] = []
    records: list[dict] = []
    if not base.is_dir():
        return records, problems
    seen: dict[str, str] = {}
    for path in sorted(base.rglob("*")):
        if path.is_dir():
            continue
        rel = path.relative_to(root) if path.is_relative_to(root) else path
        if path.name == "README.md":
            continue
        if path.suffix != ".json":
            problems.append(f"{rel}: only .json entry files belong here")
            continue
        parts = path.relative_to(base).parts
        if len(parts) != 2:
            problems.append(f"{rel}: entries live at entries/<pieceId>/<entryId>.json")
            continue
        e = read_json(path, root, problems)
        if e is None:
            continue
        errs = validate_entry(e, str(rel), pieces, methods, allow_fixture)
        if not errs:
            if parts[0] != e["pieceId"] or path.stem != e["id"]:
                errs.append(f"{rel}: path must be entries/{e['pieceId']}/{e['id']}.json")
            elif e["id"] in seen:
                errs.append(f"{rel}: duplicate id {e['id']!r} (also {seen[e['id']]})")
        problems.extend(errs)
        if not errs:
            seen[e["id"]] = str(rel)
            records.append(e)
    return records, problems


# ---------------------------------------------------------------- rendering

def esc(s) -> str:
    return html.escape(str(s), quote=True)


STYLE = """\
:root{--bg:#f3f2ee;--ink:#1d1d1b;--mute:#6f6d67;--rule:#cfccc4;--band:#1d1d1b;--band-ink:#f3f2ee}
@media (prefers-color-scheme:dark){:root{--bg:#121211;--ink:#e6e4de;--mute:#8d8a83;--rule:#34332f;--band:#e6e4de;--band-ink:#121211}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;font-size:16px;line-height:1.55}
.label{position:sticky;top:0;z-index:1;margin:0;background:var(--band);color:var(--band-ink);font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:13px;letter-spacing:.08em;text-transform:uppercase;padding:10px 16px;display:flex;justify-content:space-between;gap:16px}
.label a{color:inherit}
main{max-width:42em;margin:0 auto;padding:32px 16px 64px}
h1{font-size:20px;font-weight:600;margin:0 0 24px}
h2{font-size:16px;font-weight:600;margin:32px 0 8px}
.entry,.method{border-top:1px solid var(--rule);padding:16px 0}
.tag{display:inline-block;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;letter-spacing:.06em;text-transform:uppercase;border:1px solid currentColor;padding:1px 6px;margin:0 0 12px}
dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 16px;margin:0 0 12px;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:13px;color:var(--mute)}
dt{margin:0}dd{margin:0;overflow-wrap:anywhere}
dd a{color:inherit}
.text p{margin:0 0 .8em}
details{margin:8px 0 0;font-size:13px}
summary{cursor:pointer;color:var(--mute);width:fit-content}
summary:focus-visible,a:focus-visible{outline:1px solid var(--mute);outline-offset:3px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:13px;margin:8px 0 0}
.none{color:var(--mute)}
"""


def page(title: str, body: str, here: str) -> str:
    other = (METHODS_PAGE, "Methods") if here == INDEX_PAGE else (INDEX_PAGE, "Entries")
    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="robots" content="noindex">\n'
        f'<meta name="generator" content="{TOOL_VERSION}">\n'
        f"<title>{esc(title)}</title>\n<style>\n{STYLE}</style>\n</head>\n<body>\n"
        f'<p class="label" role="note"><span>{esc(LABEL)}</span>'
        f'<a href="{other[0]}">{esc(other[1])}</a></p>\n'
        f"<main>\n{body}</main>\n</body>\n</html>\n"
    )


def render_entry(entry: dict, methods: dict, versions: dict | None = None) -> str:
    """One entry's block. Refuses (raises Unrenderable) without the label and the method.
    versions is {pieceId: [versionIds]} of the repository being built (load_pieces); an entry
    with no versionId links to its piece's first version, and refuses when the piece has none."""
    if not isinstance(entry, dict):
        raise Unrenderable("an entry must be an object")
    eid = entry.get("id", "?")
    if entry.get("label") != LABEL:
        raise Unrenderable(f"{eid}: no {LABEL!r} label")
    method = methods.get(entry.get("method")) if isinstance(entry.get("method"), str) else None
    if method is None:
        raise Unrenderable(f"{eid}: method {entry.get('method')!r} is not declared")
    for k in ("prompt", "model"):
        if not nonempty_str(entry.get(k)):
            raise Unrenderable(f"{eid}: no {k}")
    if not is_real_date(entry.get("date")):
        raise Unrenderable(f"{eid}: no date")
    text = entry.get("text")
    if not isinstance(text, list) or not text or not all(nonempty_str(p) for p in text):
        raise Unrenderable(f"{eid}: no text")
    piece = entry.get("pieceId")
    # The reader's piece route always requires a source version: the piece's first canonical
    # version when the entry names none (the repository passed in, never this checkout).
    version = entry.get("versionId")
    if not version:
        known = (versions or {}).get(piece) or []
        if not known or not nonempty_str(known[0]):
            raise Unrenderable(f"{eid}: piece {piece!r} has no source version to link")
        version = known[0]
    target = f"{piece}/{version}"
    rows = [
        ("Label", esc(LABEL)),
        ("Piece", f'<a href="../index.html#piece/{esc(target)}">{esc(target)}</a>'),
        ("Method", f'<a href="{METHODS_PAGE}#{esc(method["id"])}">{esc(method["name"])}</a>'),
        ("Voice", esc(method["voice"])),
        ("Model", esc(entry["model"])),
        ("Date", esc(entry["date"])),
    ]
    dl = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
    paras = "".join(f"<p>{esc(p)}</p>" for p in text)
    return (
        f'<article class="entry" id="{esc(eid)}" data-method="{esc(method["id"])}">\n'
        f'<p class="tag">{esc(LABEL)}</p>\n'
        f"<dl>{dl}</dl>\n"
        f'<div class="text">{paras}</div>\n'
        f"<details><summary>Prompt</summary><pre>{esc(entry['prompt'])}</pre></details>\n"
        "</article>\n"
    )


def render_method(m: dict) -> str:
    rows = [("Voice", esc(m["voice"])), ("Declared", esc(m["declared"]))]
    if m["derivedFrom"]:
        rows.append(("Derived from", esc("; ".join(m["derivedFrom"]))))
    dl = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
    return (
        f'<section class="method" id="{esc(m["id"])}">\n'
        f"<h2>{esc(m['name'])}</h2>\n<dl>{dl}</dl>\n"
        f"<p>{esc(m['description'])}</p>\n</section>\n"
    )


# Technical description of the procedure (not commentary). Shown on the methods page.
PROCEDURE = (
    f"Every entry in this section is labelled {LABEL}: a language model produced its text from a declared method.",
    "The text is shown as the model produced it.",
    "Each entry records the piece it concerns, the method, the model, the date it was produced and the full prompt.",
    "A method is declared below before any entry uses it. A method is never named after a real person, "
    "and no entry is shown under a real person's name.",
    "Entries appear only in this section, never on a poem's own page.",
)


def build_pages(entries: list[dict], methods: dict, method_order: list[str], pieces_order: list[str],
                versions: dict | None = None) -> dict:
    """{file name: html} for site/discourse/. Raises Unrenderable for an entry that cannot render."""
    shown = [e for e in entries if e.get("status") in PUBLISHED_STATUSES]
    rank = {pid: i for i, pid in enumerate(pieces_order)}
    shown.sort(key=lambda e: (rank.get(e.get("pieceId"), len(rank)), e.get("date", ""), e.get("id", "")))
    parts = ["<h1>Entries</h1>\n"]
    if not shown:
        parts.append('<p class="none">No entries.</p>\n')
    current = None
    for e in shown:
        if e["pieceId"] != current:
            current = e["pieceId"]
            parts.append(f"<h2>{esc(current)}</h2>\n")
        parts.append(render_entry(e, methods, versions))
    index = page("Discourse", "".join(parts), INDEX_PAGE)

    mparts = ["<h1>Methods</h1>\n", '<div class="procedure">']
    mparts += [f"<p>{esc(s)}</p>" for s in PROCEDURE]
    mparts.append("</div>\n")
    if not method_order:
        mparts.append('<p class="none">No methods declared.</p>\n')
    for mid in method_order:
        mparts.append(render_method(methods[mid]))
    methods_html = page("Discourse methods", "".join(mparts), METHODS_PAGE)
    return {INDEX_PAGE: index, METHODS_PAGE: methods_html}


# ---------------------------------------------------------------- check and build

def collect(root: Path, allow_fixture: bool = False, source_dir: Path | None = None):
    """(pages or None, entries, methods, problems)."""
    methods, order, problems = load_methods(root, allow_fixture)
    piece_list = load_pieces(root)
    pieces = dict(piece_list)
    entries, entry_problems = load_entries(root, methods, pieces, source_dir, allow_fixture)
    problems += entry_problems
    if problems:
        return None, entries, methods, problems
    try:
        pages = build_pages(entries, methods, order, [p for p, _ in piece_list], pieces)
    except Unrenderable as e:
        return None, entries, methods, [f"unrenderable entry: {e}"]
    return pages, entries, methods, []


def stale_outputs(root: Path, pages: dict) -> list[str]:
    out_dir = root / OUT_DIR
    problems = []
    for name, text in pages.items():
        path = out_dir / name
        if not path.is_file():
            problems.append(f"{OUT_DIR / name}: missing (python3 tools/discourse.py build --write)")
        elif path.read_text(encoding="utf-8") != text:
            problems.append(f"{OUT_DIR / name}: stale (python3 tools/discourse.py build --write)")
    if out_dir.is_dir():
        for path in sorted(out_dir.rglob("*")):
            if path.is_file() and path.relative_to(out_dir).as_posix() not in pages:
                problems.append(f"{path.relative_to(root)}: not produced by tools/discourse.py")
    return problems


def check(root: Path) -> list[str]:
    """Everything tools/check.py needs: valid sources, current pages, no stray files,
    and no poem page that loads or links the section."""
    if not (root / "source" / "canonical.json").is_file():
        return []
    pages, _, _, problems = collect(root)
    if problems:
        return problems
    problems = stale_outputs(root, pages)
    return problems + poem_page_references(root)


def poem_page_references(root: Path) -> list[str]:
    """The section never appears on a poem's own page: the reader and the edition pages
    must not reference site/discourse/."""
    out = []
    candidates = [root / "site" / "index.html"] + sorted((root / "site" / "edition").glob("*.html"))
    for path in candidates:
        if path.is_file() and "discourse/" in path.read_text(encoding="utf-8"):
            out.append(f"{path.relative_to(root)}: references discourse/ (the section stays off the poem's page)")
    return out


def cmd_validate(a, root):
    source_dir = Path(a.dir).resolve() if a.dir else None
    methods, _, problems = load_methods(root, a.allow_fixture)
    entries, entry_problems = load_entries(root, methods, dict(load_pieces(root)), source_dir, a.allow_fixture)
    problems += entry_problems
    for p in problems:
        print(p)
    print(f"discourse: {len(methods)} method(s), {len(entries)} valid entr{'y' if len(entries) == 1 else 'ies'}, "
          f"{len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_build(a, root):
    pages, entries, methods, problems = collect(root)
    if problems:
        for p in problems:
            print(p)
        print(f"refused: fix the sources first; {OUT_DIR}/ unchanged")
        return 1
    stale = stale_outputs(root, pages)
    shown = sum(1 for e in entries if e["status"] in PUBLISHED_STATUSES)
    if not stale:
        print(f"{OUT_DIR}/ up to date ({len(methods)} method(s), {shown} entr{'y' if shown == 1 else 'ies'} shown)")
        return 0
    if not a.write:
        for p in stale:
            print(p)
        return 1
    out_dir = root / OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    for path in sorted(out_dir.rglob("*")):
        if path.is_file() and path.relative_to(out_dir).as_posix() not in pages:
            path.unlink()
    for name, text in pages.items():
        (out_dir / name).write_text(text, encoding="utf-8")
    print(f"wrote {OUT_DIR}/ ({len(methods)} method(s), {shown} entr{'y' if shown == 1 else 'ies'} shown); "
          "run python3 tools/check.py --write to record the checksums")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=str(ROOT), help="repository root (default: this checkout)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check the methods registry and every entry file")
    v.add_argument("--dir", help="validate entries in this folder instead of source/discourse/entries")
    v.add_argument("--allow-fixture", action="store_true", help="accept fixture records (tests only)")
    b = sub.add_parser("build", help="check or regenerate site/discourse/")
    b.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.repo).resolve()
    return {"validate": cmd_validate, "build": cmd_build}[a.cmd](a, root)


if __name__ == "__main__":
    sys.exit(main())
