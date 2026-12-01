#!/usr/bin/env python3
"""Checkable facts for the visibility-flagged pages, and a private review sheet (#225).

studio/data/review.json flags 32 pages for visibility, with no recorded reasons (the
manifest that held them is gone). The facsimile queue holds them back until the author
rules. This tool decides nothing. For each flagged page it reports:

  share     the pieces and non-poem items written on the page, the other pages those
            pieces also appear on, the facing page(s) of the same spread and what is
            written there, and which flag keys name the page or its spread
  gate      the five lighter-gate checks (tools/facsimile_gate.py), run on a real
            facsimile package built for the page into a temporary folder and thrown away
  files     for each repository image of the page: pixel size, bytes, the first 16 hex
            digits of its sha256 and the metadata segments it carries (Exif, XMP, ICC,
            IPTC, comments); plus the image-lineage record from source/canonical.json

    python3 tools/flagged_review.py report [--db EXPORT] [--date YYYY-MM-DD] [--pages A,B] [--json FILE]
    python3 tools/flagged_review.py sheet  [--db EXPORT] [--date YYYY-MM-DD] [--pages A,B] [--out FILE]

`sheet` writes one self-contained HTML file (default release/review/flagged-pages.html,
git-ignored): one row per flagged page with its thumbnail, the facts, and three
choices (post, withhold, remove from the public repository), none preselected. The
author's marks stay in that browser and can be saved as a JSON file from the sheet.
The sheet is never written under a published folder (site/, studio/, studio-cf/,
playground/, release/posts/) and nothing links to it.

No poem text is read into the report or the sheet: pieces are named by id and kind.
Exit codes: 0 written, 3 inputs unreadable, 64 usage.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import html
import json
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
    doc = (inp.db.get("decisions") or {}).get(f"vis-{page_id}")
    choice = doc.get("choice") if isinstance(doc, dict) else None
    return choice if isinstance(choice, str) else None


def page_facts(inp: fp.Inputs, page_id: str, date: str) -> dict:
    return {"page": page_id, "id": inp.vf(page_id), "position": inp.order.index(page_id) + 1,
            "decision": decision_of(inp, page_id),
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
<dt>Studio decision</dt><dd>{_e(pg['decision'] or 'none')}</dd>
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
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 64 if e.code else 0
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


if __name__ == "__main__":
    sys.exit(main())
