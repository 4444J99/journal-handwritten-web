#!/usr/bin/env python3
"""Broadside: a printable single sheet of a released piece (journal-handwritten-web #343).

    python3 tools/broadside.py                       # dry run: which pieces get a broadside
    python3 tools/broadside.py --write               # write site/broadside/, remove sheets no longer released
    python3 tools/broadside.py --check               # exit 1 when site/broadside/ differs from a fresh build
    python3 tools/broadside.py --out DIR             # write the sheets to DIR instead (image links follow DIR)
    python3 tools/broadside.py --piece p001          # build only these pieces (each must be released)
    python3 tools/broadside.py --release FILE        # read another release list (default release/public.json)

Only a released piece gets a broadside: one named in the release list, release/public.json
(the list tools/build_public.py publishes from). Any other piece is refused (exit 3), and a
release list that names a piece the reader data does not hold is refused too (exit 2).

Each released piece gets two print pages, one per paper size:

    site/broadside/<piece>-letter.html     US Letter, 215.9 x 279.4 mm
    site/broadside/<piece>-a4.html         ISO A4, 210 x 297 mm

Each sheet holds, from the reader's own data (site/data/j.json) and nothing else:

- the facsimile: the page scan (../img/p/<page>.jpg from site/broadside/; from another --out
  directory, the path from that directory to <root>/site/img/p/, see img_base()) of every page the piece's top version (the
  version the reader opens first) sits on, printed at its true size or smaller, never enlarged.
  True size is the notebook page's own size: its crop box on the flatbed spread (the card's
  frame.page, source/canonical.json reader.sp.cb) at the set's recorded scan resolution
  (release/facsimile/set-C.json, 300 dpi). For a page with no crop box (diary25, diary25a) it is
  the reader scan's pixels at the CSS reference resolution (96 to the inch);
- the typeset text: every line of that version, as the reader shows it (the reader's accepted
  reading for the line where one is recorded, else the line in j.json). One manuscript line is one
  printed line, one block one stanza. Struck words print as <del>, inserted words as raised <ins>.
  Uncertain readings keep their marking as the reader draws it (docs/uncertain-readings.md): an
  illegible mark [[?]] is a dotted gap named "illegible" for assistive technology, an uncertain
  reading [[? x]] is the reading with a dotted underline described as "uncertain reading". A
  quoted passage (another author's words) is a short rule, as in the reader;
- the colophon: the catalogue card of each page, exactly the rows tools/facsimile_post.py
  build_card produces (the card the typeset edition shows), at the foot of the sheet.

Layout (plan()): every manuscript line stays on one printed row. A single portrait page prints
with the facsimile beside the text (the facsimile column 56% of the printable width) when the
longest line fits the column beside it; otherwise, and for a landscape page or a version on more
than one page, the facsimiles sit side by side above the text (60% of the printable height) and
the text takes the full width, in two columns when it runs past 30 lines and its longest line fits
half the width. The text is set at the largest of 10.5 to 8 pt at which the longest line fits; a
line wider than the full width even at 8 pt continues on a second row under a 2 em hanging indent
(data-fits="no"). The card's seven domains sit in four columns. Margins are 18 mm top and bottom,
16 mm at the sides, on both papers. Every dimension is fixed in millimetres
by this build, so what the sheet prints does not depend on the browser's window.

No heading, title line, note or label is added to the page: the visible text is the poem and the
card. Deterministic: the same inputs give the same bytes (no clock, no environment, no absolute
paths). See docs/broadside.md.

Exit codes: 0 done (or --check matched), 1 --check found a difference, 2 the inputs do not allow a
broadside (unknown piece in the release list, a released piece with no notebook facsimile),
3 a requested piece is not released, 64 usage error.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_edition as be  # noqa: E402

TOOL_VERSION = "broadside/1"
OUT_DIR = ROOT / "site" / "broadside"
RELEASE = ROOT / "release" / "public.json"

# paper (width, height) in mm, and the @page size keyword
PAPERS = {
    "letter": {"size": "letter", "w": 215.9, "h": 279.4},
    "a4": {"size": "A4", "w": 210.0, "h": 297.0},
}
MARGIN_TB, MARGIN_LR = 18.0, 16.0          # mm
GAP = 8.0                                  # mm between facsimile and text when beside
BESIDE_SHARE = 0.56                        # facsimile column's share of the printable width, beside
BELOW_SHARE = 0.6                          # facsimile's share of the printable height, below
MM_PER_PX = 25.4 / 96                      # the CSS reference pixel
TWO_COLUMNS_FROM = 30                      # below: text in two columns when lines + stanza gaps exceed this
TEXT_PT = (10.5, 10.0, 9.5, 9.0, 8.5, 8.0)   # text sizes tried, largest first, until the longest line fits its column
CHAR_EM = 0.52                             # a serif character's advance, generous (Times-like faces average below .5 em)
ILL_EM = 1.6                               # the illegible gap: 1.4 em wide plus its margins
TEXT_GAP = 10.0                            # mm between the two text columns, below
PT_MM = 25.4 / 72


class Refused(Exception):
    """A requested piece is not released."""


class Unbuildable(Exception):
    """The inputs do not allow a broadside."""


# ------------------------------------------------------------------ geometry

def printable(paper: str) -> tuple[float, float]:
    p = PAPERS[paper]
    return round(p["w"] - 2 * MARGIN_LR, 1), round(p["h"] - 2 * MARGIN_TB, 1)


DPI = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*dpi\s*$")


def scan_dpi(data: be.Data) -> float | None:
    """The set's recorded scan resolution (release/facsimile/set-C.json scan_provenance.resolution)."""
    m = DPI.match(str((data.inp.set.get("scan_provenance") or {}).get("resolution") or ""))
    return float(m.group(1)) if m and float(m.group(1)) > 0 else None


def true_size(data: be.Data, page_id: str, px: tuple[int, int]) -> tuple[float, float, str]:
    """(width mm, height mm, basis): the page's true size.

    'paper': the page's crop box on its flatbed spread (source/canonical.json reader.sp.cb, the
    card's frame.page) at the set's recorded scan resolution, i.e. the notebook page's own size.
    'pixels': where either is missing, the reader scan's pixels at the CSS reference resolution
    (96 to the inch), so the scan is at least never drawn above its own pixel size."""
    cb = ((data.inp.pages.get(page_id, {}).get("reader") or {}).get("sp") or {}).get("cb")
    dpi = scan_dpi(data)
    if dpi and isinstance(cb, list) and len(cb) == 4 and cb[2] > cb[0] and cb[3] > cb[1]:
        return (cb[2] - cb[0]) * 25.4 / dpi, (cb[3] - cb[1]) * 25.4 / dpi, "paper"
    return px[0] * MM_PER_PX, px[1] * MM_PER_PX, "pixels"


def fit(true_w: float, true_h: float, box_w: float, box_h: float) -> tuple[float, float]:
    """(width, height) in mm of a page of true size true_w x true_h mm drawn inside box_w x box_h mm:
    its true size, or smaller to fit, never larger. Rounded down to 0.1 mm so the result never
    exceeds the box or the true size."""
    s = min(1.0, box_w / true_w, box_h / true_h)
    return int(true_w * s * 10 + 1e-9) / 10, int(true_h * s * 10 + 1e-9) / 10


def layout(sizes: list[tuple[int, int]]) -> str:
    """'beside' for a single portrait page, else 'below' (before the text is measured; see plan())."""
    return "beside" if len(sizes) == 1 and sizes[0][0] < sizes[0][1] else "below"


def line_em(html_text: str, indent: int) -> float:
    """The printed width of a line in em, estimated generously from its visible characters, its
    illegible gaps and its indent (0.3 em a leading space, as the reader indents)."""
    gaps = html_text.count('class="ill"')
    visible = html.unescape(re.sub(r"<[^>]+>", "", html_text))
    return len(visible) * CHAR_EM + gaps * ILL_EM + indent * 0.3


def text_width(paper: str, mode: str, columns: int) -> float:
    """The width in mm of one text column."""
    pw, _ = printable(paper)
    if mode == "beside":
        return round(pw - facsimile_box(paper, "beside")[0] - GAP, 1)
    return round((pw - TEXT_GAP * (columns - 1)) / columns, 1)


def plan(paper: str, sh: dict) -> dict:
    """{mode, columns, pt, fits}: the layout that keeps every manuscript line on one printed row.

    The facsimile goes beside the text only when the page is a single portrait page and the longest
    line fits the column beside it at some size in TEXT_PT; otherwise the facsimile goes above and the
    text takes the full width (two columns when it is long and its longest line fits half the width).
    The text size is the largest in TEXT_PT at which the longest line fits. A line that is wider than
    the full width even at the smallest size continues on a second row under a 2 em hanging indent
    (fits False); no line is ever cut."""
    widest = max((ln["em"] for st in sh["stanzas"] for ln in st if ln["html"] is not None), default=0.0)
    n_lines = sum(len(st) + 1 for st in sh["stanzas"])
    options = []
    if layout([p["px"] for p in sh["pages"]]) == "beside":
        options.append(("beside", 1))
    if n_lines > TWO_COLUMNS_FROM:
        options.append(("below", 2))
    options.append(("below", 1))
    for pt in TEXT_PT:
        for mode, cols in options:
            if widest * pt * PT_MM <= text_width(paper, mode, cols):
                return {"mode": mode, "columns": cols, "pt": pt, "fits": True}
    return {"mode": "below", "columns": 1, "pt": TEXT_PT[-1], "fits": False}


def facsimile_box(paper: str, mode: str, n: int = 1) -> tuple[float, float]:
    """The box (width, height) in mm one page's facsimile may fill. Beside: the left column, the full
    printable height. Below: the printable width shared by the n pages side by side (GAP between
    them), BELOW_SHARE of the printable height."""
    pw, ph = printable(paper)
    if mode == "beside":
        return round(pw * BESIDE_SHARE, 1), ph
    return int((pw - GAP * (n - 1)) / n * 10) / 10, round(ph * BELOW_SHARE, 1)


# ------------------------------------------------------------------ the text, as the reader draws it

INDENT = re.compile(r"^ +")


def render_nodes(nodes: list[dict]) -> str:
    """site/index.html rn() in its default mode: the marks for uncertain readings are kept."""
    h = ""
    for n in nodes:
        t = n["t"]
        if t == "x":
            h += html.escape(n["s"], quote=False)
        elif t == "ill":
            h += '<span class="ill" role="img" aria-label="illegible"></span>'
        elif t == "gs":
            h += '<span class="gs" aria-description="uncertain reading">' + render_nodes(n["c"]) + "</span>"
        elif t == "st":
            h += "<del>" + render_nodes(n["c"]) + "</del>"
        elif t == "in":
            h += "<ins>" + render_nodes(n["c"]) + "</ins>"
        # "q": a quoted passage prints nothing inline (the reader's rule)
    return h


def is_quote(nodes: list[dict]) -> bool:
    """site/index.html isQuote(): a line that is only a quoted-passage placeholder."""
    def clean(ns):
        r = ""
        for n in ns:
            if n["t"] == "x":
                r += n["s"]
            elif n["t"] in ("in", "gs"):
                r += " " + clean(n["c"]) + " "
            elif n["t"] == "ill":
                r += " "
        return r
    return any(n["t"] == "q" for n in nodes) and not clean(nodes).strip()


def reader_line(data: be.Data, page: dict, bi: int, li: int) -> tuple[str, str]:
    """(line id, the line as the reader shows it): the accepted reading where one is recorded."""
    lid = be.line_id(page, bi, li)
    acc = data.accepted.get(lid)
    return lid, acc if isinstance(acc, str) else page["B"][bi]["L"][li]


# ------------------------------------------------------------------ inputs

def load_release(path: Path) -> list[str]:
    """The piece ids of a release list. A missing file, or one with no 'pieces' field, is refused rather
    than read as empty: an empty list makes --write remove every sheet. {"pieces": []} stays valid."""
    if not path.is_file():
        raise Unbuildable(f"release list {path.name} does not exist")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise Unbuildable(f"{path.name}: not valid JSON (line {e.lineno}, column {e.colno}: {e.msg})") from None
    except UnicodeDecodeError:
        raise Unbuildable(f"{path.name}: not valid JSON (not UTF-8 text)") from None
    pieces = doc.get("pieces") if isinstance(doc, dict) else None
    if not isinstance(pieces, list) or not all(isinstance(p, str) for p in pieces):
        raise Unbuildable(f"{path.name}: 'pieces' is not a list of piece ids")
    return list(dict.fromkeys(pieces))


def sheet_of(data: be.Data, piece: dict) -> dict:
    """The piece's top version: its pages with their scan sizes, and its stanzas as rendered lines."""
    pid = piece["id"]
    top = piece.get("top")
    if not isinstance(top, int) or not 0 <= top < len(piece.get("V", [])):
        raise Unbuildable(f"{pid}: no top version")
    v = piece["V"][top]
    if v.get("s") != "j" or not v.get("P"):
        raise Unbuildable(f"{pid}: the top version is not on a notebook page, so there is no facsimile")
    pages, stanzas = [], []
    for page_id, blocks in v["P"]:
        page = data.pages.get(page_id)
        if page is None:
            raise Unbuildable(f"{pid}: page {page_id} is not in the reader data")
        scan = data.root / "site" / "img" / "p" / f"{page_id}.jpg"
        if not scan.is_file():
            raise Unbuildable(f"{pid}: no scan for page {page_id}")
        with Image.open(scan) as im:
            size = im.size
        pages.append({"id": page_id, "px": size})
        for bi in blocks:
            if not 0 <= bi < len(page["B"]):
                raise Unbuildable(f"{pid}: {page_id} has no block {bi}")
            b = page["B"][bi]
            if b.get("t") == 5:        # a block the reader draws as space only
                continue
            lines = []
            for li in range(len(b["L"])):
                lid, text = reader_line(data, page, bi, li)
                nodes = be.parse(text)
                if b.get("t") == 4 or is_quote(nodes):
                    lines.append({"id": lid, "html": None, "indent": 0})
                    continue
                m = INDENT.match(text)
                h = render_nodes(nodes)
                ind = len(m.group(0)) if m else 0
                lines.append({"id": lid, "html": h, "indent": ind, "em": line_em(h, ind),
                              "kind": {1: "ttl", 3: "mg"}.get(b.get("t"), "")})
            if lines:
                stanzas.append(lines)
    if not stanzas:
        raise Unbuildable(f"{pid}: the top version has no lines")
    return {"piece": pid, "version": v["id"], "pages": pages, "stanzas": stanzas}


# ------------------------------------------------------------------ the page

def css(paper: str, mode: str, text_columns: int, pt: float = TEXT_PT[0]) -> str:
    p = PAPERS[paper]
    pw, ph = printable(paper)
    fw, _ = facsimile_box(paper, mode)
    grid = (f".sheet{{display:grid;grid-template-columns:{fw}mm minmax(0,1fr);column-gap:{GAP}mm;align-items:start}}"
            if mode == "beside" else ".sheet{display:block}")
    return "\n".join(x for x in [
        ":root{--paper:#fff;--ink:#111;--mark:#555;--rule:#bbb}",
        f"@page{{size:{p['size']};margin:{MARGIN_TB}mm {MARGIN_LR}mm}}",
        "*{box-sizing:border-box}",
        "html{-webkit-text-size-adjust:100%;background:#e7e5e0}",
        "body{margin:0;background:#e7e5e0;color:var(--ink);"
        "font-family:\"Iowan Old Style\",\"Palatino Linotype\",Palatino,\"Book Antiqua\",Georgia,\"Times New Roman\",serif;"
        f"font-size:{pt}pt;line-height:1.4}}",
        f"main{{width:{p['w']}mm;max-width:100%;margin:16px auto;padding:{MARGIN_TB}mm {MARGIN_LR}mm;background:var(--paper);"
        "box-shadow:0 1px 6px rgba(0,0,0,.18)}",
        f".page{{width:{pw}mm;max-width:100%;margin:0 auto}}",
        grid,
        ".fac{margin:0}",
        ".fac{display:flex;justify-content:center;align-items:flex-start;column-gap:%smm;margin:0 0 6mm}" % GAP,
        ".fac img{display:block;max-width:100%;height:auto;break-inside:avoid}",
        ".beside .fac{display:block}",
        ".text{margin:0;min-width:0}",
        ".below .text{width:fit-content;max-width:100%;margin:0 auto}",
        (f".below .text{{columns:{text_columns};column-gap:{TEXT_GAP}mm;width:auto}}" if text_columns > 1 else ""),
        ".stanza{margin:0 0 1.2em;break-inside:avoid}",
        ".line{padding-left:2em;text-indent:-2em;overflow-wrap:anywhere;min-height:1.4em}",
        ".line.ttl{font-weight:600}",
        ".line.mg{font-size:.9em}",
        ".line.q{height:1.45em;display:flex;align-items:center;text-indent:0}",
        ".line.q::before{content:\"\";display:block;width:2.6rem;height:1px;background:var(--mark)}",
        "del{text-decoration:line-through;text-decoration-thickness:1px}",
        "ins{text-decoration:none;vertical-align:.35em;font-size:.82em}",
        ".ill{display:inline-block;width:1.4em;height:.1em;border-bottom:1.5px dotted var(--mark);vertical-align:.15em;margin:0 .1em}",
        ".gs{text-decoration:underline dotted var(--mark);text-decoration-thickness:1.5px;text-underline-offset:.22em}",
        ".colophon{margin:6mm 0 0;padding-top:3mm;border-top:.3mm solid var(--rule);"
        "font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,\"DejaVu Sans Mono\",monospace;font-size:6pt;line-height:1.3}",
        ".card{columns:4;column-gap:5mm;margin:0 0 3mm}",
        ".domain{margin:0 0 2.5mm;white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;break-inside:avoid}",
        "@media screen and (max-width:640px){main{margin:0;padding:16px;box-shadow:none}"
        ".sheet{display:block}.fac{flex-wrap:wrap;row-gap:16px}.below .text{columns:1}.card{columns:2}}",
        "@media print{html,body{background:#fff}main{width:auto;margin:0;padding:0;box-shadow:none}.page{width:auto}}",
    ] if x)


IMG_BASE = "../img/p"  # the scans as seen from the default output directory, site/broadside/


def img_base(root: Path, out: Path) -> str:
    """The scans directory, <root>/site/img/p, as a relative URL path from the output directory.

    For the default output, <root>/site/broadside, this is IMG_BASE, so the committed sheets do not
    change. Relative, never absolute: the sheets carry no local path prefix of their own. An output
    directory with no relative path to the scans (another drive on Windows) is refused."""
    try:
        rel = os.path.relpath(Path(root).resolve() / "site" / "img" / "p", Path(out).resolve())
    except ValueError:
        raise Unbuildable(f"--out {out}: no relative path from there to the scans in site/img/p "
                          "(another drive); write the sheets on the repository's drive") from None
    return quote(Path(rel).as_posix())


def render(data: be.Data, sh: dict, paper: str, img: str = IMG_BASE) -> str:
    pid = sh["piece"]
    pl = plan(paper, sh)
    mode, text_columns = pl["mode"], pl["columns"]
    bw, bh = facsimile_box(paper, mode, len(sh["pages"]))
    out = ["<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           '<meta name="robots" content="noindex">',
           f'<meta name="generator" content="{TOOL_VERSION}">',
           f"<title>{html.escape(pid)} {paper}</title>",
           f"<style>\n{css(paper, mode, text_columns, pl['pt'])}\n</style>", "</head>", "<body>", "<main>",
           f'<div class="page {mode}" data-piece="{html.escape(pid)}" data-version="{html.escape(sh["version"])}" '
           f'data-paper="{paper}" data-layout="{mode}" data-columns="{text_columns}" data-pt="{pl["pt"]}" '
           f'data-fits="{"yes" if pl["fits"] else "no"}">',
           '<div class="sheet">', '<figure class="fac">']
    for pg in sh["pages"]:
        w_px, h_px = pg["px"]
        tw, th, basis = true_size(data, pg["id"], pg["px"])
        w_mm, h_mm = fit(tw, th, bw, bh)
        alt = f"scan of a handwritten notebook page, {data.inp.vf(pg['id'])}"
        out.append(f'<img src="{html.escape(img)}/{html.escape(pg["id"])}.jpg" width="{w_px}" height="{h_px}" '
                   f'style="width:{w_mm}mm" data-mm="{w_mm}x{h_mm}" data-true="{int(tw * 10 + 1e-9) / 10}x{int(th * 10 + 1e-9) / 10}" data-basis="{basis}" alt="{html.escape(alt)}">')
    out.append("</figure>")
    out.append('<article class="text">')
    for st in sh["stanzas"]:
        out.append('<div class="stanza">')
        for ln in st:
            if ln["html"] is None:
                out.append(f'<div class="line q" id="{html.escape(ln["id"])}" role="separator"></div>')
                continue
            cls = "line" + (" " + ln["kind"] if ln["kind"] else "")
            style = f' style="margin-left:{ln["indent"] * 0.3:.2f}em"' if ln["indent"] else ""
            out.append(f'<div class="{cls}" id="{html.escape(ln["id"])}"{style}>{ln["html"]}</div>')
        out.append("</div>")
    out.append("</article>")
    out.append("</div>")
    out.append('<footer class="colophon">')
    for pg in sh["pages"]:
        card = be.page_card(data, pg["id"])
        out.append('<div class="card">')
        for d in be.fp.DOMAINS:
            rows = "\n".join(f"{k}  {v}" for k, v in card[d])
            out.append(f'<pre class="domain">{html.escape(rows, quote=False)}</pre>')
        out.append("</div>")
    out.append("</footer>")
    out += ["</div>", "</main>", "</body>", "</html>"]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ build

def build(root: Path = ROOT, release: list[str] | None = None, pieces: list[str] | None = None,
          img: str = IMG_BASE) -> dict[str, str]:
    """-> {file name: html} for every released piece (or for `pieces`, each of which must be released).

    release  the released piece ids; default: <root>/release/public.json
    img      the URL path of <root>/site/img/p as seen from where the sheets will sit (img_base())
    Raises Refused for a requested piece that is not released, Unbuildable when the inputs do not allow it."""
    root = Path(root)
    released = load_release(root / "release" / "public.json") if release is None else list(dict.fromkeys(release))
    data = be.Data(root)
    by_id = {p["id"]: p for p in data.j["pieces"]}
    unknown = [p for p in released if p not in by_id]
    if unknown:
        raise Unbuildable(f"the release list names pieces the reader data does not hold: {', '.join(unknown)}")
    if pieces is not None:
        refused = [p for p in dict.fromkeys(pieces) if p not in released]
        if refused:
            raise Refused(f"not released (not in the release list): {', '.join(refused)}")
        want = list(dict.fromkeys(pieces))
    else:
        want = released
    files = {}
    for pid in sorted(want):
        sh = sheet_of(data, by_id[pid])
        for paper in PAPERS:
            files[f"{pid}-{paper}.html"] = render(data, sh, paper, img)
    return files


def on_disk(out: Path) -> dict[str, str]:
    if not out.is_dir():
        return {}
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(out.iterdir()) if p.is_file() and p.suffix == ".html"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true", help="write the sheets and remove those no longer released")
    g.add_argument("--check", action="store_true", help="exit 1 when the sheets on disk differ from a fresh build")
    ap.add_argument("--root", type=Path, default=ROOT, help="repository root to read (default: this checkout)")
    ap.add_argument("--out", type=Path, help="output directory (default: <root>/site/broadside)")
    ap.add_argument("--release", type=Path, help="release list (default: <root>/release/public.json)")
    ap.add_argument("--piece", action="append", help="build only this piece (repeatable); it must be released")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 64 if e.code else 0
    if a.piece and a.check:
        print("--piece builds a subset; --check compares the whole directory", file=sys.stderr)
        return 64
    out = a.out or (a.root / "site" / "broadside")
    try:
        release = load_release(a.release) if a.release else None
        files = build(a.root, release, a.piece, img_base(a.root, out))
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 3
    except Unbuildable as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    names = sorted({n.rsplit("-", 1)[0] for n in files})
    print(f"broadsides: {len(names)} piece(s) ({', '.join(names) or 'none'}), {len(files)} sheet(s)")
    if a.check:
        have = on_disk(out)
        diff = sorted(set(have) ^ set(files)) + sorted(n for n in files if n in have and have[n] != files[n])
        for n in diff:
            print(f"DIFFERS  {n}")
        print("broadside: up to date" if not diff else f"broadside: {len(diff)} file(s) differ (run --write)")
        return 1 if diff else 0
    if a.write or a.out:
        if a.piece is None:
            for n in sorted(set(on_disk(out)) - set(files)):
                (out / n).unlink()
                print(f"removed  {n}")
        if files:
            out.mkdir(parents=True, exist_ok=True)
        for n, text in files.items():
            (out / n).write_text(text, encoding="utf-8")
            print(f"wrote    {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
