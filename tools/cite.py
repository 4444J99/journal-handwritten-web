#!/usr/bin/env python3
"""The citation record of the released pieces, data/cite.json in a public build (journal-handwritten-web #394).

    python3 tools/cite.py OUT_DIR [--base-url URL] [--root REPO]   # (re)write OUT_DIR/data/cite.json
    python3 tools/cite.py --source [--write]                       # the source tree's record (lists no pieces)

The reader's Cite control (site/cite-layer.mjs, wired in site/index.html) builds a reference for a
released piece, a version of it, or a line or sub-word span of a version, from metadata only. This
file is the metadata it reads. tools/build_public.py calls write() for every non-empty public build,
right after tools/feeds.py, so the record is rebuilt with the site it describes. Nothing is read that
the build has not already decided may leave this repository, and nothing unreleased can appear:

  - pieces      exactly the pieces in the build's data/j.json, in its order (the release list,
                release/public.json, as tools/build_public.py applied it), each with the versions
                that build published, in the build's order;
  - identifiers the piece's and each version's permanent identifier from the registry
                (site/data/ids.json, docs/contracts/permanent-ids.md). A piece the registry does
                not name takes the scheme's rule (vf-<piece>); a version the registry does not name
                has null, and the reader then cites the version by its reader id;
  - address     each version's reader address, /#piece/<piece>/<version> (the form the registry
                gives a version and the redirect map keeps working), under `base`, the public
                site (tools/feeds.py BASE_URL unless --base-url names another);
  - dates       each version's computed range of writing from site/data/dates.json
                (tools/date_range.py, docs/dates.md): the version's own range, else the piece's,
                else open at both ends. A null bound is open and stays open; nothing is filled in;
  - credit      the author's recorded credit: the Studio's credit field (studio/notes.html, the
                value tools/public_guard.py holds every credit to), or tools/feeds.py AUTHOR when
                that file is absent;
  - site        the site's name, tools/feeds.py TITLE.

The source tree's own site/data/cite.json (`--source --write`) lists no pieces: the reader served from
site/ is not the published site, so nothing is citable there. It exists because the reader fetches the
file and tools/check.py holds every fetched data file to exist; tests/test_cite.py keeps it in step.

There are no titles and no words that are not the records' own. Output is deterministic: the same
inputs give the same bytes. Nothing is written for an empty release.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import feeds  # noqa: E402

FORMAT = "versforms-cite"
FORMAT_VERSION = 1
GENERATOR = "tools/cite.py cite/1"
FILE = "data/cite.json"
DATES = Path("site") / "data" / "dates.json"
CREDIT_RE = re.compile(r'<input[^>]*\bid="credit"[^>]*\bvalue="([^"]+)"')  # as tools/public_guard.py reads it
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SOURCE_FILE = Path("site") / "data" / "cite.json"
SOURCE_DOC = ("The source tree's citation record: no pieces. Only a public build (tools/build_public.py) "
              "writes a record that lists released pieces (tools/cite.py, docs/cite.md). Written by "
              "python3 tools/cite.py --source --write; do not edit by hand.")
DOC = ("Citation metadata of the released pieces, written into a public build by tools/cite.py "
       "(docs/cite.md). Read by the reader's Cite control; do not edit by hand.")


class CiteError(ValueError):
    pass


def recorded_credit(root: Path) -> str:
    """The author's recorded credit: the Studio's credit field, else the feed's author."""
    path = Path(root) / "studio" / "notes.html"
    if path.is_file():
        m = CREDIT_RE.search(path.read_text(encoding="utf-8"))
        if m and m.group(1).strip():
            return m.group(1).strip()
        raise CiteError(f"{path}: no credit field with a value (the recorded credit)")
    return feeds.AUTHOR


def _vf(registry: dict, native: str, kind: str) -> str | None:
    for ident in sorted(registry):
        entry = registry[ident]
        if entry.get("kind") == kind and entry.get("native") == native:
            return ident
    return ("vf-" + native) if kind == "piece" else None


def state_of(earliest, latest) -> str:
    """As tools/date_range.py and site/dates-layer.mjs compute it."""
    if earliest is None or latest is None:
        return "open"
    if earliest > latest:
        return "conflict"
    return "day" if earliest == latest else "range"


def _bounds(entry) -> tuple | None:
    if not isinstance(entry, dict):
        return None
    out = []
    for side in ("earliest", "latest"):
        b = entry.get(side)
        d = b.get("date") if isinstance(b, dict) else None
        if d is not None and not (isinstance(d, str) and DAY.match(d)):
            raise CiteError(f"{DATES}: {entry.get('pieceId') or entry.get('versionId')}: {side} is not a date: {d!r}")
        out.append(d)
    return tuple(out)


def date_index(dates_doc: dict | None) -> tuple[dict, dict]:
    """({piece id: (earliest, latest)}, {(piece id, version id): (earliest, latest)}) from dates.json."""
    pieces, versions = {}, {}
    for p in (dates_doc or {}).get("pieces") or []:
        if not isinstance(p, dict) or not isinstance(p.get("pieceId"), str):
            continue
        b = _bounds(p)
        if b:
            pieces[p["pieceId"]] = b
        for v in p.get("versions") or []:
            if isinstance(v, dict) and isinstance(v.get("versionId"), str):
                vb = _bounds(v)
                if vb:
                    versions[(p["pieceId"], v["versionId"])] = vb
    return pieces, versions


def document(pub: dict, registry: dict, dates_doc: dict | None, credit: str, base: str) -> dict:
    """The record of every piece in a public build's data/j.json."""
    if not isinstance(credit, str) or not credit.strip():
        raise CiteError("no recorded credit")
    base = base.rstrip("/")
    if not re.match(r"^https?://[^\s{}\\\"<>]+$", base):
        raise CiteError(f"not a site address: {base!r}")
    piece_dates, version_dates = date_index(dates_doc)
    pieces = []
    for pc in pub.get("pieces") or []:
        pid = pc["id"]
        versions = []
        for v in pc.get("V") or []:
            lo, hi = version_dates.get((pid, v["id"])) or piece_dates.get(pid) or (None, None)
            versions.append({
                "versionId": v["id"],
                "vf": _vf(registry, v["id"], "version"),
                "address": f"/#piece/{pid}/{v['id']}",
                "earliest": lo,
                "latest": hi,
                "state": state_of(lo, hi),
            })
        pieces.append({"pieceId": pid, "vf": _vf(registry, pid, "piece"), "versions": versions})
    return {
        "_doc": DOC,
        "format": FORMAT,
        "formatVersion": FORMAT_VERSION,
        "generator": GENERATOR,
        "credit": credit.strip(),
        "site": feeds.TITLE,
        "base": base,
        "pieces": pieces,
    }


def text(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=1) + "\n"


def write(out: Path, root: Path = feeds.ROOT, base: str = feeds.BASE_URL, registry: dict | None = None) -> dict:
    """Write OUT/data/cite.json for a public build directory.

    root is the private repository the registry, the computed dates and the credit are read from."""
    out, root = Path(out), Path(root)
    pub = json.loads((out / "data" / "j.json").read_text(encoding="utf-8"))
    if registry is None:
        reg_path = root / "site" / "data" / "ids.json"
        registry = (json.loads(reg_path.read_text(encoding="utf-8")).get("ids") or {}) if reg_path.is_file() else {}
    dates_path = root / DATES
    dates_doc = json.loads(dates_path.read_text(encoding="utf-8")) if dates_path.is_file() else None
    doc = document(pub, registry, dates_doc, recorded_credit(root), base)
    (out / FILE).write_text(text(doc), encoding="utf-8")
    return {"file": FILE, "pieces": [p["pieceId"] for p in doc["pieces"]]}


def source_text(root: Path = ROOT) -> str:
    """The source tree's record: the header with no pieces."""
    doc = document({"pieces": []}, {}, None, recorded_credit(root), feeds.BASE_URL)
    doc["_doc"] = SOURCE_DOC
    return text(doc)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path, nargs="?", help="a public build directory (tools/build_public.py OUT_DIR)")
    ap.add_argument("--source", action="store_true", help="the source tree's site/data/cite.json (lists no pieces)")
    ap.add_argument("--write", action="store_true", help="with --source: write the file (default: check it)")
    ap.add_argument("--base-url", default=feeds.BASE_URL)
    ap.add_argument("--root", type=Path, default=feeds.ROOT,
                    help="private repository for identifiers, dates and the credit (default: this one)")
    a = ap.parse_args(argv)
    if a.source:
        want, path = source_text(a.root), a.root / SOURCE_FILE
        if a.write:
            path.write_text(want, encoding="utf-8")
            print(f"{SOURCE_FILE}: written")
            return 0
        ok = path.is_file() and path.read_text(encoding="utf-8") == want
        print(f"{SOURCE_FILE}: {'in step' if ok else 'stale or missing; run python3 tools/cite.py --source --write'}")
        return 0 if ok else 1
    if a.out is None:
        ap.error("OUT_DIR is required (or --source)")
    if not (a.out / "data" / "j.json").is_file():
        print(f"{a.out}: no data/j.json (an empty release builds no citation record)", file=sys.stderr)
        return 2
    try:
        res = write(a.out, root=a.root, base=a.base_url)
    except CiteError as e:
        print(f"cite: {e}", file=sys.stderr)
        return 1
    print(f"{res['file']}: {len(res['pieces'])} released piece(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
