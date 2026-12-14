#!/usr/bin/env python3
"""Checkable facts for the visibility-flagged pages, and a private review sheet (#225).

studio/data/review.json flags 32 pages for visibility, with no recorded reasons (the
manifest that held them is gone). The author ruled that they are posted
(release/facsimile/rulings.json), so the facsimile queue holds one only where the Studio records
another choice. This tool decides nothing. For each flagged page it reports:

  share     the pieces and non-poem items written on the page, the other pages those
            pieces also appear on, the facing page(s) of the same spread and what is
            written there, and which flag keys name the page or its spread
  gate      the four lighter-gate checks (tools/facsimile_gate.py), run on a real
            facsimile package built for the page into a temporary folder and thrown away
  files     for each repository image of the page: pixel size, bytes, the first 16 hex
            digits of its sha256 and the metadata segments it carries (Exif, XMP, ICC,
            IPTC, comments); plus the image-lineage record from source/canonical.json

    python3 tools/flagged_review.py report [--db EXPORT] [--date YYYY-MM-DD] [--pages A,B] [--json FILE]
    python3 tools/flagged_review.py sheet  [--db EXPORT] [--date YYYY-MM-DD] [--pages A,B] [--out FILE]
    python3 tools/flagged_review.py apply  CHOICES.json --db EXPORT [--out PACK_DIR] [--at ISO] [--write]

`sheet` writes one self-contained HTML file (default release/review/flagged-pages.html,
git-ignored): one row per flagged page with its thumbnail, the facts, and three
choices (post, withhold, remove from the public repository), none preselected. The
author's marks stay in that browser and can be saved as a JSON file from the sheet.
The sheet is never written under a published folder (site/, studio/, studio-cf/,
playground/, release/posts/) and nothing links to it.

`apply` carries the author's saved choices (flagged-pages-choices.json from the sheet) into
the Studio, as a dry run unless --write is given (#452). It validates the file (only flagged
pages; only post, withhold, remove or null; anything else exits 2 naming the entry), then:

  pack      the Studio decision documents the choices imply, in the form the Studio writes
            ({"choice", "note", "at"}): post -> "public", withhold -> "private",
            remove -> "private", one per flag key naming the page plus vis-<page> (the key
            the gate reads). A null page, or a key already holding that choice, gets none.
            --write writes them to PACK_DIR/decisions/<key>.json (default
            release/review/flagged-pages-pack, git-ignored) for the author to import with
            studio-cf/import_export.py. Nothing is uploaded and no database is written.
  removal   for each page marked remove, every tracked repository path named for the page
            and every tracked text file that names it, plus the git-history fact. Printed;
            with --write also PACK_DIR/REMOVAL-PLAN.txt. Nothing is ever deleted.
  summary   counts per choice, and which pages the queue would release, hold or skip.

No poem text is read into the report, the sheet or the plan: pieces are named by id and kind.
Exit codes: 0 written, 2 choices file invalid, 3 inputs unreadable, 64 usage.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import facsimile_gate as gate  # noqa: E402
import facsimile_post as fp  # noqa: E402

TOOL_VERSION = "flagged-review/1"
DEFAULT_OUT = ROOT / "release" / "review" / "flagged-pages.html"
DEFAULT_PACK = ROOT / "release" / "review" / "flagged-pages-pack"
PUBLISHED = ("site", "studio", "studio-cf", "playground", "release/posts")
CHOICES = (("post", "post"), ("withhold", "withhold"), ("remove", "remove from the public repository"))
IMAGE_TIERS = (("p", "site/img/p/{}.jpg"), ("i", "site/img/i/{}.jpg"), ("m", "site/img/m/{}.jpg"),
               ("thumb", "studio/img/thumbs/{}.jpg"))
THUMB = "studio/img/thumbs/{}.jpg"


class Refused(Exception):
    pass


# ------------------------------------------------------------------ facts

def flagged_pages(inp: fp.Inputs) -> list[str]:
    """The flagged pages, once each, in notebook order."""
    return [p for p in inp.order if p in inp.flagged]


def flag_keys(inp: fp.Inputs, page_id: str) -> list[dict]:
    return [{"key": f["key"], "spread": bool(f.get("spread"))}
            for f in inp.review.get("flagged", []) if f.get("page") == page_id]


def spread_of(inp: fp.Inputs, page_id: str) -> dict:
    return ((inp.pages[page_id].get("reader") or {}).get("sp") or {})


def item_summary(inp: fp.Inputs, it: dict, page_id: str) -> dict:
    """A piece or item, by id and kind only (no text)."""
    pages = []
    for v in it["versions"]:
        if v["page"] not in pages:
            pages.append(v["page"])
    return {"id": it["id"], "kind": it.get("kind"), "status": it.get("status"),
            "versions": len(it["versions"]),
            "also_on": [{"page": p, "id": inp.vf(p), "flagged": p in inp.flagged}
                        for p in pages if p != page_id and p in inp.pages]}


def share_facts(inp: fp.Inputs, page_id: str) -> dict:
    sp = spread_of(inp, page_id)
    k = sp.get("k")
    facing = [p for p in inp.order if p != page_id and spread_of(inp, p).get("k") == k] if k else []
    items = [item_summary(inp, it, page_id) for it in inp.items_on(page_id)]
    return {
        "side": sp.get("s"),
        "spread_file": k,
        "spread_no": inp.spreads.index(k) + 1 if k in inp.spreads else None,
        "flags": flag_keys(inp, page_id),
        "pieces": items,
        "non_poem": [i["id"] for i in items if i["kind"] != "poem"],
        "facing": [{"page": p, "id": inp.vf(p), "side": spread_of(inp, p).get("s"), "flagged": p in inp.flagged,
                    "pieces": [{"id": it["id"], "kind": it.get("kind")} for it in inp.items_on(p)]}
                   for p in facing],
    }


def file_facts(inp: fp.Inputs, page_id: str) -> dict:
    from PIL import Image
    out = []
    for tier, pattern in IMAGE_TIERS:
        rel = pattern.format(page_id)
        p = inp.root / rel
        if not p.is_file():
            out.append({"tier": tier, "path": rel, "present": False})
            continue
        data = p.read_bytes()
        try:
            segs = gate.jpeg_metadata_segments(data)
            err = None
        except ValueError as e:
            segs, err = [], str(e)
        with Image.open(p) as im:
            size = list(im.size)
        row = {"tier": tier, "path": rel, "present": True, "px": size, "bytes": len(data),
               "sha256": fp.sha256_bytes(data)[:16], "metadata": segs}
        if err:
            row["error"] = err
        out.append(row)
    lineage = inp.pages[page_id].get("imageLineage") or {}
    return {"images": out,
            "archival_original": (lineage.get("archivalOriginal") or {}).get("status"),
            "lineage": lineage.get("relationship")}


def gate_facts(inp: fp.Inputs, page_id: str, date: str) -> dict:
    """Build the facsimile package into a throwaway folder and keep only the gate result."""
    with tempfile.TemporaryDirectory(prefix="flagged-review-") as tmp:
        res = fp.build(inp, page_id, date, Path(tmp) / "pkg")
    results = res["gate"]
    return {"pass": gate.passed(results),
            "checks": [{"name": n, "pass": bool(results[n][0]), "detail": results[n][1]} for n in gate.NAMES]}


def decision_of(inp: fp.Inputs, page_id: str) -> str | None:
    """The choice the Studio records under vis-<page>; None when there is none, ruling or not."""
    doc = (inp.db.get("decisions") or {}).get(f"vis-{page_id}")
    if fp.by_ruling(inp, f"vis-{page_id}"):
        return None
    choice = doc.get("choice") if isinstance(doc, dict) else None
    return choice if isinstance(choice, str) else None


def page_facts(inp: fp.Inputs, page_id: str, date: str) -> dict:
    return {"page": page_id, "id": inp.vf(page_id), "position": inp.order.index(page_id) + 1,
            "decision": decision_of(inp, page_id), "ruling": fp.by_ruling(inp, f"vis-{page_id}"),
            "share": share_facts(inp, page_id), "gate": gate_facts(inp, page_id, date),
            "files": file_facts(inp, page_id)}


def report(inp: fp.Inputs, date: str, pages: list[str] | None = None) -> dict:
    flagged = flagged_pages(inp)
    if pages:
        unknown = [p for p in pages if p not in flagged]
        if unknown:
            raise Refused("not a flagged page: " + ", ".join(unknown))
        flagged = [p for p in flagged if p in pages]
    return {"tool": TOOL_VERSION, "date": date,
            "studio_export": inp.db_dir is not None,
            "inputs": {"source/canonical.json": fp.sha256_bytes(inp.canon_path.read_bytes()),
                       "studio/data/review.json": fp.sha256_bytes(inp.review_path.read_bytes())},
            "count": len(flagged),
            "pages": [page_facts(inp, p, date) for p in flagged]}


# ------------------------------------------------------------------ sheet

CSS = """
:root{--bg:#fafaf8;--fg:#1b1b1b;--mute:#666;--line:#ddd;--pass:#1d7a3a;--fail:#b3261e;--sel:#eef3ff}
@media (prefers-color-scheme:dark){:root{--bg:#141414;--fg:#e8e8e8;--mute:#9a9a9a;--line:#333;--pass:#5cc47e;--fail:#ff8a80;--sel:#1e2638}}
*{box-sizing:border-box}
body{margin:0;padding:16px;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,sans-serif}
h1{font-size:18px;margin:0 0 4px}
.top{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin-bottom:16px}
.top p{margin:0;color:var(--mute)}
button{font:inherit;padding:6px 12px}
.row{display:grid;grid-template-columns:120px 1fr 220px;gap:16px;border-top:1px solid var(--line);padding:16px 0}
.row img{width:120px;height:auto;display:block;border:1px solid var(--line)}
.facts h2{font-size:15px;margin:0 0 6px}
.facts dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 12px;margin:0}
.facts dt{color:var(--mute)}
.facts dd{margin:0;overflow-wrap:anywhere}
.pass{color:var(--pass)}.fail{color:var(--fail)}
fieldset{border:1px solid var(--line);margin:0;padding:8px 12px}
fieldset label{display:block;padding:4px 0;cursor:pointer}
.row.marked fieldset{background:var(--sel)}
@media (max-width:640px){.row{grid-template-columns:1fr}.row img{width:160px}}
"""

SCRIPT = """
(function(){
  var KEY='flagged-review/choices', marks={};
  try{marks=JSON.parse(localStorage.getItem(KEY)||'{}')||{};}catch(e){marks={};}
  function count(){
    var n=document.querySelectorAll('.row').length, m=0;
    document.querySelectorAll('.row').forEach(function(r){
      var c=r.querySelector('input:checked'); r.classList.toggle('marked',!!c); if(c)m++;});
    document.getElementById('count').textContent=m+' of '+n+' marked';
  }
  document.querySelectorAll('input[type=radio]').forEach(function(i){
    if(marks[i.name]===i.value) i.checked=true;
    i.addEventListener('change',function(){marks[i.name]=i.value;
      try{localStorage.setItem(KEY,JSON.stringify(marks));}catch(e){} count();});
  });
  document.getElementById('save').addEventListener('click',function(){
    var out={tool:document.body.dataset.tool,sheet:document.body.dataset.sheet,choices:{}};
    document.querySelectorAll('.row').forEach(function(r){
      var c=r.querySelector('input:checked'); out.choices[r.dataset.page]=c?c.value:null;});
    var a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([JSON.stringify(out,null,1)+'\\n'],{type:'application/json'}));
    a.download='flagged-pages-choices.json'; document.body.appendChild(a); a.click(); a.remove();
  });
  document.getElementById('clear').addEventListener('click',function(){
    marks={}; try{localStorage.removeItem(KEY);}catch(e){}
    document.querySelectorAll('input[type=radio]').forEach(function(i){i.checked=false;}); count();
  });
  count();
})();
"""


def _e(x) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def _pieces(items: list[dict]) -> str:
    if not items:
        return "none"
    return ", ".join(f"{_e(i['id'])} ({_e(i.get('kind'))})" for i in items)


def _also(items: list[dict]) -> str:
    parts = []
    for i in items:
        for a in i.get("also_on", []):
            parts.append(f"{_e(i['id'])} on {_e(a['page'])} ({_e(a['id'])}{', flagged' if a['flagged'] else ''})")
    return "; ".join(parts) or "none"


def _gate(g: dict) -> str:
    return "<br>".join(
        f"<span class=\"{'pass' if c['pass'] else 'fail'}\">{_e(c['name'])} {'pass' if c['pass'] else 'fail'}</span>"
        f" · {_e(c['detail'])}" for c in g["checks"])


def _files(f: dict) -> str:
    rows = []
    for im in f["images"]:
        if not im["present"]:
            rows.append(f"{_e(im['path'])}: missing")
            continue
        meta = ", ".join(im["metadata"]) or "none"
        if im.get("error"):
            meta = "unreadable: " + im["error"]
        rows.append(f"{_e(im['path'])}: {im['px'][0]} x {im['px'][1]} px, {im['bytes']} bytes, "
                    f"sha256 {_e(im['sha256'])}, metadata {_e(meta)}")
    rows.append(f"archival original: {_e(f['archival_original'])}")
    return "<br>".join(rows)


def thumb_uri(inp: fp.Inputs, page_id: str) -> str | None:
    p = inp.root / THUMB.format(page_id)
    if not p.is_file():
        return None
    return "data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode("ascii")


def render_sheet(inp: fp.Inputs, rep: dict) -> str:
    body_id = hashlib.sha256(json.dumps(rep, sort_keys=True).encode()).hexdigest()[:16]
    rows = []
    for pg in rep["pages"]:
        s = pg["share"]
        facing = "; ".join(f"{_e(f['page'])} ({_e(f['id'])}, {_e(f['side'])}{', flagged' if f['flagged'] else ''}): "
                           f"{_pieces(f['pieces'])}" for f in s["facing"]) or "none"
        flags = ", ".join(_e(f["key"]) + (" (spread)" if f["spread"] else "") for f in s["flags"])
        uri = thumb_uri(inp, pg["page"])
        img = f'<img src="{uri}" alt="{_e(pg["page"])}" loading="lazy">' if uri else "<div>no thumbnail</div>"
        radios = "".join(
            f'<label><input type="radio" name="{_e(pg["page"])}" value="{_e(v)}"> {_e(label)}</label>'
            for v, label in CHOICES)
        rows.append(f"""<section class="row" data-page="{_e(pg['page'])}">
{img}
<div class="facts"><h2>{_e(pg['page'])} · {_e(pg['id'])} · p.{pg['position']}</h2><dl>
<dt>flags</dt><dd>{flags}</dd>
<dt>Studio decision</dt><dd>{_e(pg['decision'] or 'none')}{' (standing ruling: public)' if pg.get('ruling') else ''}</dd>
<dt>side</dt><dd>{_e(s['side'])}, spread {_e(s['spread_no'])} ({_e(s['spread_file'])})</dd>
<dt>on this page</dt><dd>{_pieces(s['pieces'])}</dd>
<dt>non-poem</dt><dd>{_e(', '.join(s['non_poem']) or 'none')}</dd>
<dt>also on</dt><dd>{_also(s['pieces'])}</dd>
<dt>facing page</dt><dd>{facing}</dd>
<dt>gate</dt><dd>{_gate(pg['gate'])}</dd>
<dt>files</dt><dd>{_files(pg['files'])}</dd>
</dl></div>
<fieldset><legend>{_e(pg['page'])}</legend>{radios}</fieldset>
</section>""")
    export = "Studio export read" if rep["studio_export"] else "no Studio export given: the Studio sort was not read"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Flagged pages</title>
<style>{CSS}</style></head>
<body data-tool="{TOOL_VERSION}" data-sheet="{body_id}">
<h1>Flagged pages</h1>
<div class="top"><p>{rep['count']} pages · {_e(rep['date'])} · {_e(export)}</p>
<p id="count"></p><button id="save" type="button">Save choices</button>
<button id="clear" type="button">Clear</button></div>
{''.join(rows)}
<script>{SCRIPT}</script>
</body></html>
"""


def check_out(out: Path, root: Path) -> Path:
    out = Path(out).resolve()
    for d in PUBLISHED:
        base = (root / d).resolve()
        if out == base or base in out.parents:
            raise Refused(f"the sheet is private: not written under {d}/")
    return out


def write_sheet(inp: fp.Inputs, rep: dict, out: Path) -> Path:
    out = check_out(out, inp.root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_sheet(inp, rep), encoding="utf-8")
    return out


# ------------------------------------------------------------------ apply (#452)

# The sheet's choice -> the Studio visibility decision (studio/index.html, "Visibility of flagged
# pages": public / private / later). A page to be removed must not be posted meanwhile, so it is
# held exactly as a withheld page is; the removal itself is the author's own step.
VIS_CHOICE = {"post": "public", "withhold": "private", "remove": "private"}
SHEET_CHOICES = tuple(v for v, _ in CHOICES)
QUEUE_EFFECT = {"post": "release", "withhold": "hold", "remove": "skip"}
PLAN_FILE = "REMOVAL-PLAN.txt"
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}
MAX_SCAN_BYTES = 64 * 1024 * 1024


class Invalid(Exception):
    """The choices file is not what the sheet saves (exit 2)."""


def load_choices(path: Path, inp: fp.Inputs) -> dict[str, str | None]:
    """The author's choices by page, in notebook order. Raises Invalid naming the bad entry."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Invalid(f"{path}: not readable JSON ({e})") from e
    if not isinstance(doc, dict) or not isinstance(doc.get("choices"), dict):
        raise Invalid(f"{path}: no \"choices\" object")
    if "tool" in doc and doc["tool"] != TOOL_VERSION:
        raise Invalid(f"tool: {doc['tool']!r} is not {TOOL_VERSION}")
    flagged = set(flagged_pages(inp))
    out = {}
    for page, val in doc["choices"].items():
        if page not in inp.pages:
            raise Invalid(f"{page}: unknown page")
        if page not in flagged:
            raise Invalid(f"{page}: not a flagged page")
        if val is not None and val not in SHEET_CHOICES:
            raise Invalid(f"{page}: {val!r} is not one of post, withhold, remove or null")
        out[page] = val
    return {p: out[p] for p in inp.order if p in out}


def decision_keys(inp: fp.Inputs, page_id: str) -> list[str]:
    """vis-<page> (the key the gate reads) and every flag key naming the page (the Studio's cards)."""
    keys = [f"vis-{page_id}"]
    for f in flag_keys(inp, page_id):
        if f["key"] not in keys:
            keys.append(f["key"])
    return keys


def now_iso() -> str:
    """The Studio's timestamp form (new Date().toISOString())."""
    t = dt.datetime.now(dt.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def pack_docs(inp: fp.Inputs, choices: dict, at: str) -> tuple[dict[str, dict], list[dict]]:
    """(docs to write by key, one row per key considered). A null page yields nothing; a key whose
    stored choice already matches is left alone. An existing note is kept, as the Studio keeps it."""
    decisions = inp.db.get("decisions") or {}
    docs, rows = {}, []
    for page, val in choices.items():
        if val is None:
            continue
        want = VIS_CHOICE[val]
        for key in decision_keys(inp, page):
            cur = decisions.get(key)
            # a standing ruling is not a document the Studio holds: the author's own choice is still written
            cur = cur if isinstance(cur, dict) else {}
            if cur.get("by") == "ruling":
                cur = {"note": cur.get("note")}  # only the note is the Studio's
            had = cur.get("choice") if isinstance(cur.get("choice"), str) and cur.get("choice") else None
            row = {"page": page, "key": key, "sheet": val, "choice": want, "was": had}
            if had == want:
                row["action"] = "unchanged"
            else:
                note = cur.get("note") if isinstance(cur.get("note"), str) else ""
                docs[key] = {"choice": want, "note": note, "at": at}
                row["action"] = "write" if had is None else "replace"
            rows.append(row)
    return docs, rows


def check_pack_out(out: Path, root: Path) -> Path:
    out = Path(out).resolve()
    for d in PUBLISHED:
        base = (root / d).resolve()
        if out == base or base in out.parents:
            raise Refused(f"the pack is private: not written under {d}/")
    return out


def write_pack(docs: dict[str, dict], plan_text: str | None, out: Path, root: Path) -> Path:
    out = check_pack_out(out, root)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise Refused(f"--out must be missing or an empty folder: {out}")
    d = out / "decisions"
    d.mkdir(parents=True, exist_ok=True)
    for key, doc in docs.items():
        (d / f"{key}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if plan_text:
        (out / PLAN_FILE).write_text(plan_text, encoding="utf-8")
    return out


def tracked_files(root: Path) -> list[str]:
    """Every file the public repository carries (git ls-files), or every file under root when it is
    not a git working tree (a test fixture)."""
    try:
        r = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True)
        files = [f for f in r.stdout.decode("utf-8", "surrogateescape").split("\0") if f]
        if files and (Path(root).resolve() / ".git").exists():
            return sorted(f for f in files if (Path(root) / f).is_file())
    except (OSError, subprocess.CalledProcessError):
        pass
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(n for n in dirnames if n not in SKIP_DIRS)
        for n in filenames:
            out.append(Path(dirpath, n).relative_to(root).as_posix())
    return sorted(out)


def page_word(page_id: str) -> re.Pattern:
    """The page id as a whole token: page "d5" matches d5.jpg and "d5", not d5a."""
    return re.compile(rb"(?<![A-Za-z0-9_])" + re.escape(page_id.encode()) + rb"(?![A-Za-z0-9_])")


def removal_plan(inp: fp.Inputs, pages: list[str], files: list[str] | None = None) -> list[dict]:
    """For each page: the files named for it (whole files to remove) and the files that name it
    (entries to take out). Reads files; changes none."""
    if not pages:
        return []
    files = tracked_files(inp.root) if files is None else files
    pats = {p: page_word(p) for p in pages}
    named = {p: [] for p in pages}
    mention = {p: [] for p in pages}
    for rel in files:
        base = rel.rsplit("/", 1)[-1]
        stem = base.split(".", 1)[0]
        hit_named = [p for p in pages if stem == p]
        for p in hit_named:
            named[p].append(rel)
        path = inp.root / rel
        try:
            if path.stat().st_size > MAX_SCAN_BYTES:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:8192]:
            continue  # an image or other binary file: matched by name only
        for p, pat in pats.items():
            if p not in hit_named and pat.search(data):
                mention[p].append(rel)
    out = []
    for p in pages:
        sp = spread_of(inp, p)
        k = sp.get("k")
        facing = [q for q in inp.order if q != p and k and spread_of(inp, q).get("k") == k]
        out.append({"page": p, "id": inp.vf(p), "spread_file": k, "facing": facing,
                    "files": named[p], "entries": mention[p]})
    return out


HISTORY_FACT = (
    "Git history: deleting these files in a new commit removes them from the current tree only. Every\n"
    "earlier commit of this public repository still holds them, and anyone with a clone or fork keeps\n"
    "them. A full removal needs a rewrite of the repository's history (and of the published site\n"
    "repository 4444J99/versforms, which carries site/ as built), followed by a force-push. Whether\n"
    "to rewrite history is the author's call; this tool does not do it.\n"
    "Source scans: the notebook scans originate in 4444J99/etceter4 (img/photos/diary/, recorded in\n"
    "site/data/j.json prov); that repository is outside this plan.\n")


def plan_text(plan: list[dict]) -> str:
    if not plan:
        return ""
    lines = ["Removal plan (nothing has been deleted; the author removes these himself)", ""]
    for pg in plan:
        lines.append(f"{pg['page']} ({pg['id']})")
        if pg["spread_file"]:
            lines.append(f"  spread scan {pg['spread_file']}; facing page: {', '.join(pg['facing']) or 'none'}")
        lines.append(f"  files named for the page ({len(pg['files'])}):")
        lines += [f"    {f}" for f in pg["files"]] or ["    none"]
        lines.append(f"  files with entries naming the page ({len(pg['entries'])}):")
        lines += [f"    {f}" for f in pg["entries"]] or ["    none"]
        lines.append("")
    lines.append("Removing a page's files changes content: run python3 tools/check.py --write afterwards and")
    lines.append("commit the manifest/ shards.")
    lines.append("")
    return "\n".join(lines) + "\n" + HISTORY_FACT


def queue_summary(inp: fp.Inputs, choices: dict, docs: dict | None = None) -> dict:
    """Counts per choice, and what the queue would do with each marked page once the pack is imported:
    release (vis-<page> public: the gate's people check passes), hold (withhold: private) or skip
    (remove: private until the files are gone). For a page marked post, still_held names whatever
    else the queue would still hold it for, read with the pack's decisions in place
    (facsimile_post.before_gate: the queue's own pre-gate holds)."""
    counts = {c: 0 for c in SHEET_CHOICES}
    counts["null"] = 0
    effect = {"release": [], "hold": [], "skip": []}
    notes = {}
    saved = inp.db
    inp.db = {**saved, "decisions": {**(saved.get("decisions") or {}), **(docs or {})}}
    try:
        posted = fp.posted_pages(inp.root)
        for page, val in choices.items():
            counts["null" if val is None else val] += 1
            if val is None:
                continue
            effect[QUEUE_EFFECT[val]].append(page)
            if val != "post":
                continue
            still = []
            why = fp.before_gate(inp, page, posted)
            # a page up now or marked posted is done, not held; a withdrawn page waits for its re-post
            if why is not None and (why[0] == "held" or str(why[1] or "").startswith("withdrawn")):
                still.append(why[1] or why[0])
                if page in inp.flagged:
                    held = fp.quoted_hold(inp, page)  # before_gate stops at the first hold
                    if held is not None and fp.quoted_reason(held) not in still:
                        still.append(fp.quoted_reason(held))
            if still:
                notes[page] = still
    finally:
        inp.db = saved
    unmarked = [p for p in flagged_pages(inp) if p not in choices]
    return {"counts": counts, "not_in_file": unmarked, "queue": effect, "still_held": notes}


def apply(inp: fp.Inputs, choices_path: Path, at: str | None = None, files: list[str] | None = None) -> dict:
    choices = load_choices(choices_path, inp)
    docs, rows = pack_docs(inp, choices, at or now_iso())
    plan = removal_plan(inp, [p for p, v in choices.items() if v == "remove"], files)
    return {"choices": choices, "docs": docs, "rows": rows, "plan": plan,
            "summary": queue_summary(inp, choices, docs)}


def apply_text(res: dict, out: Path, written: bool) -> str:
    s = res["summary"]
    c = s["counts"]
    lines = [f"choices: post {c['post']}, withhold {c['withhold']}, remove {c['remove']}, null {c['null']}"
             + (f"; not in the file {len(s['not_in_file'])}" if s["not_in_file"] else "")]
    for name, how in (("release", "vis public: the gate's people check passes"),
                      ("hold", "vis private: withheld"), ("skip", "vis private until the author removes the files")):
        pages = s["queue"][name]
        lines.append(f"queue would {name} ({len(pages)}, {how}): {', '.join(pages) or 'none'}")
    for page, why in s["still_held"].items():
        lines.append(f"  {page} is still held by the queue: {'; '.join(why)}")
    lines.append("")
    lines.append(f"Studio decisions ({len(res['docs'])} to import):")
    for r in res["rows"]:
        was = r["was"] or "none"
        lines.append(f"  {r['action']:9} {r['key']}  {was} -> {r['choice']}  ({r['page']}: {r['sheet']})")
    if not res["rows"]:
        lines.append("  none")
    lines.append("")
    if written:
        lines.append(f"wrote {len(res['docs'])} decision document(s) under {out}/decisions")
        lines.append(f"next: python3 studio-cf/import_export.py {out} --dry-run   # then --sql-out FILE --remote")
    else:
        lines.append(f"dry run: nothing written (--write writes the pack to {out})")
    text = "\n".join(lines) + "\n"
    pt = plan_text(res["plan"])
    if pt:
        text += "\n" + pt
    return text


# ------------------------------------------------------------------ cli

def today() -> str:
    return dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("report", "sheet"):
        s = sub.add_parser(name)
        s.add_argument("--db", type=Path, help="a Studio export (studio-cf/export_db.py)")
        s.add_argument("--date", help="the date the gate's trial package carries (default: today, America/New_York)")
        s.add_argument("--pages", help="comma-separated flagged page ids (default: all)")
        if name == "report":
            s.add_argument("--json", type=Path, help="write the report here instead of stdout")
        else:
            s.add_argument("--out", type=Path, default=DEFAULT_OUT)
    s = sub.add_parser("apply", help="carry the saved sheet choices into a Studio import pack (dry run by default)")
    s.add_argument("choices", type=Path, help="flagged-pages-choices.json saved from the sheet")
    s.add_argument("--db", type=Path, required=True, help="a Studio export (studio-cf/export_db.py)")
    s.add_argument("--out", type=Path, default=DEFAULT_PACK, help="an empty folder for the import pack")
    s.add_argument("--at", help="the documents' \"at\" timestamp (default: now, UTC)")
    s.add_argument("--write", action="store_true", help="write the import pack (nothing else is ever written)")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 64 if e.code else 0
    if a.cmd == "apply":
        return apply_main(a)
    date = a.date or today()
    try:
        dt.date.fromisoformat(date)
    except ValueError:
        print(f"--date: not YYYY-MM-DD: {date}", file=sys.stderr)
        return 64
    pages = [p.strip() for p in a.pages.split(",") if p.strip()] if a.pages else None
    try:
        if a.cmd == "sheet":
            check_out(a.out, ROOT)
        inp = fp.Inputs(ROOT, a.db)
        rep = report(inp, date, pages)
        if a.cmd == "report":
            text = json.dumps(rep, indent=1, ensure_ascii=False) + "\n"
            if a.json:
                a.json.parent.mkdir(parents=True, exist_ok=True)
                a.json.write_text(text, encoding="utf-8")
            else:
                sys.stdout.write(text)
        else:
            out = write_sheet(inp, rep, a.out)
            print(f"{rep['count']} flagged pages -> {out}")
    except (Refused, fp.Refused) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64 if isinstance(e, Refused) else 3
    except (OSError, ValueError) as e:
        print(f"inputs unreadable: {e}", file=sys.stderr)
        return 3
    return 0


def apply_main(a) -> int:
    try:
        out = check_pack_out(a.out, ROOT)
        if a.at is not None:
            try:
                dt.datetime.fromisoformat(a.at.replace("Z", "+00:00"))
            except ValueError:
                print(f"--at: not an ISO timestamp: {a.at}", file=sys.stderr)
                return 64
        inp = fp.Inputs(ROOT, a.db)
        res = apply(inp, a.choices, a.at)
        if a.write:
            write_pack(res["docs"], plan_text(res["plan"]) or None, out, ROOT)
        sys.stdout.write(apply_text(res, out, a.write))
    except Invalid as e:
        print(f"invalid choices: {e}", file=sys.stderr)
        return 2
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    except (fp.Refused, OSError, ValueError) as e:
        print(f"inputs unreadable: {e}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
