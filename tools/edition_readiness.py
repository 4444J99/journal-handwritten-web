#!/usr/bin/env python3
"""Edition readiness for every piece, nearest to publishable first.

For each piece in site/data/j.json this reports the state of each typeset Edition gate as
`tools/post_poem.py` evaluates it, against the Studio export(s) in exports/:

    (a) pool          series, unsorted, reserve, archive, or a value the studio never writes
    (b) verified      lines confirmed or corrected by the author, out of the piece's lines
                      (plus stale reviews: made against a line that has since changed)
    (c) batch         in a filed or registered copyright batch, or not
    shared scan       other pieces or lines visible in the same scan, and what each needs
    next              the single action that would move the piece forward

    python3 tools/edition_readiness.py                     # text report on stdout
    python3 tools/edition_readiness.py --out edition-readiness
                                                           # ... and readiness.txt + index.html there
    python3 tools/edition_readiness.py --db exports/studio-db-2026-11-05
                                                           # one named export, no layering
    python3 tools/edition_readiness.py --pieces p001 p002  # only these pieces

Which export: by default the newest export in exports/ (by the YYYY-MM-DD in its folder name) that
holds a collection supplies that collection; a collection the newest export does not hold comes from
the newest export that does. The report's header names the export each collection came from. `--db`
reads exactly one export instead.

Read-only: nothing in the repository is changed. Output goes to stdout and, with `--out`, to a
directory that must be outside the repository or the git-ignored `edition-readiness/`, because the
report names unpublished pages. Poem text is never read into the report: every field is an id, a
count, a pool or a gate detail.

Exit codes: 0 report produced, 64 usage error, 3 the inputs cannot be loaded.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import post_poem as pp  # noqa: E402

EXIT_OK, EXIT_STOP, EXIT_USAGE = 0, 3, 64
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
PRIVATE_OUT = "edition-readiness"


# ------------------------------------------------------------------ exports

def export_dirs(exports: Path) -> list[Path]:
    """Folders under `exports` that hold at least one studio collection folder, oldest first.
    Order: the first YYYY-MM-DD in the folder name (a folder with no date sorts first), then the name."""
    if not exports.is_dir():
        return []
    found = [p for p in exports.iterdir() if p.is_dir() and any((p / c).is_dir() for c in pp.COLLECTIONS)]

    def key(p: Path):
        m = DATE_RE.search(p.name)
        return (m.group(1) if m else "", p.name)

    return sorted(found, key=key)


def read_collection(folder: Path) -> dict:
    docs = {}
    for f in sorted(folder.glob("*.json")):
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise pp.Stop(f"cannot read {f}: {e}")
        if not isinstance(doc, dict):
            raise pp.Stop(f"{f}: not a JSON object; a studio document is always an object, so this export is damaged")
        docs[f.stem] = doc
    return docs


# Written by studio-cf/export_db.py into a full export's README (FULL_EXPORT_MARK there).
FULL_EXPORT_MARK = "Full export: every collection was read; a count of 0 means the collection was empty."


def declared_empty(export: Path, collection: str) -> bool:
    """True when `export` is a full export whose README records `collection` with 0 documents.
    A README without FULL_EXPORT_MARK (older exports, partial or delta snapshots) declares
    nothing: its 0 rows may mean "not included", so older exports still supply the collection."""
    readme = export / "README.md"
    if (export / collection).is_dir() or not readme.is_file():
        return False
    try:
        text = readme.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    if FULL_EXPORT_MARK not in text:
        return False
    return re.search(rf"^\|\s*{re.escape(collection)}\s*\|\s*0\s*\|\s*$", text, re.M) is not None


def load_layered(exports: Path, piece_ids: set) -> tuple[dict, dict]:
    """-> (db, {collection: export folder name or None}). Each collection from the newest export holding it."""
    dirs = export_dirs(exports)
    if not dirs:
        raise pp.Stop(f"no studio export under {exports}: no folder there holds any of {', '.join(pp.COLLECTIONS)}")
    db, origin = {}, {}
    for c in pp.COLLECTIONS:
        src = next((d for d in reversed(dirs) if (d / c).is_dir() or declared_empty(d, c)), None)
        origin[c] = src.name if src else None
        if src is not None and c == "release":
            pp.check_export_names(src, piece_ids)
        db[c] = read_collection(src / c) if src and (src / c).is_dir() else {}
    return db, origin


def load_single(path: Path, piece_ids: set) -> tuple[dict, dict]:
    root = pp.find_db_root(path)
    pp.check_export_names(root, piece_ids)
    db, origin = {}, {}
    for c in pp.COLLECTIONS:
        folder = root / c
        db[c] = read_collection(folder) if folder.is_dir() else {}
        origin[c] = root.name if folder.is_dir() else None
    return db, origin


# ------------------------------------------------------------------ assessment

def line_counts(src, db, pid):
    """-> (verified, total, stale). Same rule as post_poem gate (b); stale = a review whose `original`
    is not the line as it now reads in j.json (post_poem stops on those for the published blocks)."""
    ids = src.item_line_ids(pid)
    if ids is None:
        return 0, 0, 0
    verified = stale = 0
    for lid in ids:
        doc = db["reviews"].get(lid)
        if doc is None:
            continue
        if doc.get("status") == "confirmed" or (doc.get("status") == "corrected" and isinstance(doc.get("text"), str)):
            verified += 1
        pg, b, li = lid.rsplit("-", 2)
        try:
            current = src.jpages[pg]["B"][int(b)]["L"][int(li)]
        except (KeyError, IndexError, ValueError):
            current = None
        if "original" in doc and doc.get("original") != current:
            stale += 1
    return verified, len(ids), stale


def assess(src, db, pid):
    """One row of the report for piece `pid`. Only ids, counts and gate details."""
    pool = pp.pool_of(db, pid)
    verified, total, _ = line_counts(src, db, pid)
    batch_ok, batch_detail = pp.gate_filed(db, pid)
    findings, scan_error = [], None
    try:
        # the publisher's selection (post_poem.main): a piece in release/public.json
        # `all_versions` publishes its whole stack, so its stale reviews and cut-ups count too
        idx = (list(range(len(src.pieces[pid]["V"]))) if pid in src.all_versions
               else pp.select_versions(src, db, pid, False)[0])
        _, _, stale_ids = pp.load_corrections(src, db, pid, idx)
        stale = len(stale_ids)
        cut_ok, cut_detail = pp.gate_cut_up(src, db, pid, idx)
        findings = pp.shared_scan(src, db, pid, idx, set(src.public), set())
    except pp.Stop as e:
        scan_error = str(e)
        # one Stop is one blocker: it is counted under scan_error, not again as a cut-up failure
        stale, cut_ok, cut_detail = 0, True, None
    stops = sorted({f["id"] for f in findings if f["status"] == "stop"})
    accepts = sorted({f["id"] for f in findings if f["status"] == "needs-accept"})
    row = dict(
        piece=pid,
        pool=pool,
        pool_ok=pool == "series",
        verified=verified,
        total=total,
        stale=stale,
        batch_ok=batch_ok,
        batch=batch_detail,
        scan_stop=stops,
        scan_accept=accepts,
        scan_error=scan_error,
        cut_ok=cut_ok,
        cut_detail=cut_detail,
        edition_page=(src.site / "edition" / f"{pid}.html").is_file(),
        public=pid in src.public,
    )
    row["next"] = next_action(row)
    row["withheld"] = pool in ("reserve", "archive")
    row["blockers"] = blockers(row)
    return row


def blockers(row) -> int:
    n = 0
    n += 0 if row["pool_ok"] else 1
    n += 0 if row["total"] and row["verified"] == row["total"] else 1
    n += 1 if row["stale"] else 0
    n += 0 if row["batch_ok"] else 1
    n += 1 if (row["scan_stop"] or row["scan_error"]) else 0
    n += 1 if row["scan_accept"] else 0
    n += 0 if row["cut_ok"] else 1
    return n


def next_action(row) -> str:
    """The one action that would move the piece forward, in the order post_poem.py checks."""
    pool = row["pool"]
    if pool in ("reserve", "archive"):
        return f"none: withheld in {pool.capitalize()} (only the author can move it)"
    if pool == "unknown":
        return "author: set the pool in the Studio Release tab (the stored value is not one the studio writes)"
    if pool == "unsorted":
        return "author: sort into Series in the Studio Release tab"
    if row["total"] == 0:
        return "no review item for this piece: add it to studio/data/review.json"
    if row["stale"]:
        return f"author: review again {row['stale']} line(s) whose transcript changed after review (Studio Verify tab)"
    left = row["total"] - row["verified"]
    if left:
        return f"author: verify {left} line(s) in the Studio Verify tab"
    if not row["batch_ok"]:
        return "author: put the piece in a copyright batch and file it (Studio Copyright tab)"
    if row["scan_error"]:
        return "resolve the shared-scan check: " + row["scan_error"]
    if row["scan_stop"]:
        return "shared scan: writing of non-Series piece(s) is visible in the scan: " + ", ".join(row["scan_stop"])
    if row["scan_accept"]:
        return "author: accept the shared scan (post_poem.py --accept-shared-scan " + ",".join(row["scan_accept"]) + ")"
    if not row["cut_ok"]:
        return "resolve the cut-up source gate: " + row["cut_detail"]
    if row["public"]:
        return "none: already public"
    return f"run python3 tools/post_poem.py {row['piece']} --db EXPORT_DIR --dry-run"


def sort_key(row):
    left = row["total"] - row["verified"] if row["total"] else 10**6
    return (row["withheld"], row["pool"] == "unknown", row["blockers"], not row["pool_ok"], left, row["stale"], row["piece"])


def build_rows(src, db, pieces=None):
    ids = pieces if pieces else [p["id"] for p in src.j["pieces"]]
    return sorted((assess(src, db, pid) for pid in ids), key=sort_key)


# ------------------------------------------------------------------ output

COLUMNS = ("rank", "piece", "pool", "verified", "stale", "batch", "shared scan", "edition page", "next")


def batch_label(row) -> str:
    if row["batch"].startswith("standing GRUW policy is 'skip'"):
        return "yes: policy skip"
    return ("yes: " if row["batch_ok"] else "no: ") + row["batch"]


def cells(i, row):
    scan = []
    if row["scan_error"]:
        scan.append("cannot check")
    if row["scan_stop"]:
        scan.append("stop: " + ", ".join(row["scan_stop"]))
    if row["scan_accept"]:
        scan.append("needs accept: " + ", ".join(row["scan_accept"]))
    return (
        str(i),
        row["piece"],
        row["pool"],
        f"{row['verified']}/{row['total']}",
        str(row["stale"]),
        batch_label(row),
        "; ".join(scan) or "clear",
        "yes" if row["edition_page"] else "no",
        row["next"],
    )


def header_lines(origin, rows):
    out = ["Edition readiness"]
    for c in pp.COLLECTIONS:
        out.append(f"  {c:<9} {origin.get(c) or '(none)'}")
    ready = sum(1 for r in rows if r["blockers"] == 0)
    out.append(f"  pieces {len(rows)}, all gates clear {ready}")
    return out


def render_text(origin, rows):
    lines = header_lines(origin, rows) + [""]
    table = [COLUMNS] + [cells(i, r) for i, r in enumerate(rows, 1)]
    widths = [max(len(t[k]) for t in table) for k in range(len(COLUMNS) - 1)]
    for t in table:
        lines.append("  ".join(t[k].ljust(widths[k]) for k in range(len(COLUMNS) - 1)) + "  " + t[-1])
    return "\n".join(lines) + "\n"


CSS = """
:root{--bg:#fff;--fg:#111;--mute:#666;--rule:#ddd;--ok:#1a6b2f;--no:#9a2a1a}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#111;--fg:#eee;--mute:#999;--rule:#333;--ok:#7fd18f;--no:#f08a78}}
:root[data-theme="dark"]{--bg:#111;--fg:#eee;--mute:#999;--rule:#333;--ok:#7fd18f;--no:#f08a78}
body{background:var(--bg);color:var(--fg);font:14px/1.4 system-ui,sans-serif;margin:0;padding:16px}
h1{font-size:18px;margin:0 0 8px}
dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 12px;color:var(--mute);margin:0 0 16px}
dd{margin:0}
.wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%}
th,td{text-align:left;vertical-align:top;padding:4px 8px;border-bottom:1px solid var(--rule)}
th{position:sticky;top:0;background:var(--bg)}
.ok{color:var(--ok)}.no{color:var(--no)}
"""


def render_html(origin, rows):
    e = html.escape
    out = [
        "<!doctype html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="robots" content="noindex, nofollow">',
        "<title>Edition readiness</title>",
        f"<style>{CSS}</style></head><body>",
        "<h1>Edition readiness</h1>",
        "<dl>",
    ]
    for c in pp.COLLECTIONS:
        out.append(f"<dt>{e(c)}</dt><dd>{e(origin.get(c) or '(none)')}</dd>")
    ready = sum(1 for r in rows if r["blockers"] == 0)
    out.append(f"<dt>pieces</dt><dd>{len(rows)}, all gates clear {ready}</dd></dl>")
    out.append('<div class="wrap"><table><thead><tr>' + "".join(f"<th>{e(c)}</th>" for c in COLUMNS) + "</tr></thead><tbody>")
    for i, r in enumerate(rows, 1):
        c = cells(i, r)
        flags = (None, None, r["pool_ok"], r["total"] > 0 and r["verified"] == r["total"], r["stale"] == 0, r["batch_ok"],
                 not (r["scan_stop"] or r["scan_accept"] or r["scan_error"]), None, None)
        tds = []
        for text, flag in zip(c, flags):
            cls = "" if flag is None else f' class="{"ok" if flag else "no"}"'
            tds.append(f"<td{cls}>{e(text)}</td>")
        out.append(f'<tr id="{e(r["piece"])}">' + "".join(tds) + "</tr>")
    out.append("</tbody></table></div></body></html>")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ cli

class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        sys.exit(EXIT_USAGE)


def out_allowed(out: Path, root: Path) -> bool:
    out = out.resolve()
    root = root.resolve()
    if out == root or root in out.parents:
        private = root / PRIVATE_OUT
        return out == private or private in out.parents
    return True


def main(argv=None) -> int:
    ap = Parser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--source", default=str(ROOT), help="repository root holding site/, studio/, release/ (default: this one)")
    ap.add_argument("--exports", default=None, help="folder of studio exports (default: <source>/exports)")
    ap.add_argument("--db", default=None, help="read exactly this one export instead of layering exports/")
    ap.add_argument("--pieces", nargs="+", default=None, help="only these piece ids")
    ap.add_argument("--out", default=None, help=f"write readiness.txt and index.html here (outside the repository, or {PRIVATE_OUT}/)")
    a = ap.parse_args(argv)

    root = Path(a.source)
    if a.out and not out_allowed(Path(a.out), root):
        ap.error(f"--out must be outside the repository or under {PRIVATE_OUT}/ (git-ignored): the report names unpublished pages")
    try:
        src = pp.Source(root)
        ids = set(src.pieces)
        if a.db:
            db, origin = load_single(Path(a.db), ids)
        else:
            db, origin = load_layered(Path(a.exports) if a.exports else root / "exports", ids)
    except pp.Stop as e:
        print(f"cannot load inputs: {e}", file=sys.stderr)
        return EXIT_STOP
    if a.pieces:
        unknown = [p for p in a.pieces if p not in src.pieces]
        if unknown:
            ap.error("unknown piece id(s): " + ", ".join(unknown))
    rows = build_rows(src, db, list(dict.fromkeys(a.pieces)) if a.pieces else None)
    text = render_text(origin, rows)
    sys.stdout.write(text)
    if a.out:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "readiness.txt").write_text(text, encoding="utf-8")
        (out / "index.html").write_text(render_html(origin, rows), encoding="utf-8")
        print(f"wrote {out / 'readiness.txt'} and {out / 'index.html'}", file=sys.stderr)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
