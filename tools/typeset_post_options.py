#!/usr/bin/env python3
"""Typeset post OPTION samples for one verified piece (journal-handwritten-web #414; #253 decision 6).

The author decided (#253, decision 6) that the typeset text is a separate post type with its own
look, not extra slides on the facsimile post, and gave a reference: typeset as the Woolfs would
have (hand-press-era book typography). The look itself is his to choose, and he asked to be shown
options first (#207). This tool sets the text of one piece in several technically different ways
as 1080 x 1350 JPEG posts and writes a contact sheet that labels each option by its parameters
only. Nothing is marked chosen, nothing is posted, nothing is added to the facsimile queue or batch.

    python3 tools/typeset_post_options.py --piece p001 [--out DIR]

The piece must have a typeset edition: its top version fully verified, by the same test as
tools/build_edition.py (edition_of). Any other piece is refused with exit 3.

The text is the edition's text and nothing else: each line is the author's reviewed reading of
that line, one manuscript line per typeset line, one block per stanza, leading spaces kept,
[[struck: ...]] drawn struck through and [[ins: ...]] drawn raised and smaller (as the edition and
the reader show them). The tool writes no caption, title, heading or other words onto a slide;
the only furniture is a numeral folio (the slide number) and a plain rule, where an option has
them. A line wider than the measure turns over onto a further row indented by one em (a turnover,
counted in the manifest); it is never re-broken into two lines of the poem.

Slides: stanzas fill the text area in order; a stanza that does not fit on the current slide
starts the next one (a stanza taller than a whole text area is split between lines). Up to ten
slides (the platform's carousel limit).

DIR defaults to release/typeset-options/<piece>/ (git-ignored); --out elsewhere in the repository
is refused, and never under site/, studio/ or release/posts/. It receives:
    index.html             the contact sheet: each option's slides and parameters, the font licences
    <key>/slide-N.jpg      1080 x 1350, baseline JPEG, no metadata segments (JFIF APP0 only)
    manifest.json          per option: parameters, slides (sha256, line ids, rows, text box, baselines),
                           the facsimile_gate.check_limits results; fonts with sha256 and licence;
                           "chosen": null. No line text.

Deterministic: the same inputs give the same bytes (basic text layout, no clock). Printed output
names ids and counts only, never poem text.

Exit codes: 0 written, 2 the inputs disagree (build_edition.Disagree), 3 the piece has no verified
top version, 64 refused (usage, --out).
"""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import re
import sys
import tempfile
from pathlib import Path

import PIL
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_edition as be  # noqa: E402
import facsimile_gate as fg  # noqa: E402

TOOL_VERSION = "typeset-post-options/1"
W, H = fg.SLIDE_SIZE                      # 1080 x 1350, the post format (#253)
IGNORED_OUT = ROOT / "release" / "typeset-options"
FORBIDDEN_OUT = (ROOT / "site", ROOT / "studio", ROOT / "release" / "posts")
JPEG_QUALITY = 92
RAISED_SCALE = 0.8                        # [[ins: ...]]: size and lift as the edition's CSS (.82em, .35em)
RAISED_LIFT = 0.35
STRIKE_HEIGHT = 0.28                      # the rule through struck words, as a share of the size above the baseline

FONT_DIR = ROOT / "tools" / "fonts"
# Every face the options use, committed with its licence. Variable fonts are drawn at their default
# instance (wght 400).
FONTS = {
    "libre-caslon-text": {"family": "Libre Caslon Text", "file": "LibreCaslonText-Variable.ttf",
                          "instance": "wght 400 (default)", "licence": "SIL Open Font License 1.1",
                          "licence_file": "LibreCaslonText-OFL.txt"},
    "eb-garamond": {"family": "EB Garamond", "file": "EBGaramond-Variable.ttf",
                    "instance": "wght 400 (default)", "licence": "SIL Open Font License 1.1",
                    "licence_file": "EBGaramond-OFL.txt"},
    "im-fell-english": {"family": "IM FELL English", "file": "IMFellEnglish-Regular.ttf",
                        "instance": "regular", "licence": "SIL Open Font License 1.1",
                        "licence_file": "IMFellEnglish-OFL.txt"},
    "dejavu-sans-mono": {"family": "DejaVu Sans Mono", "file": "DejaVuSansMono.ttf",
                         "instance": "book", "licence": "Bitstream Vera licence (DejaVu changes public domain)",
                         "licence_file": "DejaVu-LICENSE.txt"},
}

# The options. Parameters only; the order is not a ranking. margins: top, right, bottom, left (px).
# block: "centred" = flush left, the block's widest line centred on the measure; "left" = flush left
# at the left margin. vertical: "top" = the text starts at the top margin; "centred" = the slide's
# text is centred in the text area. furniture: "folio" (slide number, foot centre), "head rule"
# (a rule the width of the text block, above the text area).
OPTIONS = [
    {"font": "libre-caslon-text", "size": 26, "leading": 36, "margins": [130, 150, 150, 150],
     "paper": "#f3ecdc", "ink": "#231e19", "block": "centred", "vertical": "top",
     "furniture": ["head rule", "folio"]},
    {"font": "libre-caslon-text", "size": 34, "leading": 50, "margins": [170, 170, 190, 170],
     "paper": "#f3ecdc", "ink": "#231e19", "block": "centred", "vertical": "top",
     "furniture": ["folio"]},
    {"font": "eb-garamond", "size": 30, "leading": 38, "margins": [140, 150, 160, 150],
     "paper": "#efe6d2", "ink": "#2b2620", "block": "centred", "vertical": "centred",
     "furniture": ["folio"]},
    {"font": "im-fell-english", "size": 27, "leading": 37, "margins": [130, 140, 150, 140],
     "paper": "#ece2cb", "ink": "#2a241d", "block": "centred", "vertical": "top",
     "furniture": ["head rule", "folio"]},
    {"font": "eb-garamond", "size": 28, "leading": 38, "margins": [120, 120, 120, 120],
     "paper": "#ffffff", "ink": "#000000", "block": "left", "vertical": "centred",
     "furniture": []},
    {"font": "libre-caslon-text", "size": 38, "leading": 54, "margins": [160, 140, 160, 140],
     "paper": "#ffffff", "ink": "#000000", "block": "left", "vertical": "top",
     "furniture": []},
    {"font": "dejavu-sans-mono", "size": 22, "leading": 34, "margins": [120, 120, 120, 120],
     "paper": "#ffffff", "ink": "#111111", "block": "left", "vertical": "top",
     "furniture": []},
]
STANZA_GAP = 1.0          # blank space between stanzas, in leadings
FOLIO_SCALE = 0.8         # folio size as a share of the text size
RULE_PX = 2               # head rule thickness
# Limits from facsimile_gate.check_limits that apply to a typeset slide. The other two do not:
NOT_APPLICABLE = {"scale": "no scan is drawn on a typeset slide",
                  "alt": "alt text is the author's to write; this tool writes none"}
APPLICABLE = tuple(n for n in fg.LIMIT_NAMES if n not in NOT_APPLICABLE)


class Refused(Exception):
    code = 64


class NotVerified(Refused):
    code = 3


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def rgb(hexcode: str) -> tuple[int, int, int]:
    h = hexcode.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ------------------------------------------------------------------ the text

def load_edition(piece: str, root: Path = ROOT) -> dict:
    """The edition of `piece` (build_edition.edition_of), or NotVerified."""
    data = be.Data(root)
    match = [p for p in data.j["pieces"] if p.get("id") == piece]
    if not match:
        raise NotVerified(f"{piece}: not a piece in the reader data")
    ed, why = be.edition_of(data, match[0])
    if ed is None:
        raise NotVerified(f"{piece}: no verified top version ({why})")
    return ed


def runs_of(text: str) -> list[tuple[str, str]]:
    """The line as (text, style) runs; style '' plain, 'st' struck, 'in' raised (nested marks flatten)."""
    out: list[tuple[str, str]] = []

    def walk(nodes, style):
        for n in nodes:
            if n["t"] == "x":
                if n["s"]:
                    out.append((n["s"], style))
            elif n["t"] in ("st", "in"):
                walk(n["c"], style or n["t"])
            elif "c" in n:
                walk(n["c"], style)
    walk(be.parse(text), "")
    return out


# ------------------------------------------------------------------ setting

class Face:
    def __init__(self, key: str, size: int):
        meta = FONTS[key]
        path = FONT_DIR / meta["file"]
        self.key, self.size = key, size
        self.main = ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.BASIC)
        self.small = ImageFont.truetype(str(path), round(size * RAISED_SCALE), layout_engine=ImageFont.Layout.BASIC)
        from fontTools.ttLib import TTFont
        with TTFont(str(path), lazy=True) as tt:
            self.cmap = set(tt.getBestCmap())

    def font(self, style: str):
        return self.small if style == "in" else self.main

    def width(self, runs) -> float:
        return sum(self.font(s).getlength(t) for t, s in runs)

    def missing(self, text: str) -> set[str]:
        return {c for c in text if ord(c) not in self.cmap and not c.isspace()}


def turn_over(face: Face, runs, measure: float) -> list[list[tuple[str, str]]]:
    """One line as rows: the line itself when it fits the measure, else broken at spaces into rows,
    each turnover row indented one em (that indent is added when drawing)."""
    if measure <= 0:
        raise Refused("an option's measure holds no text")
    if face.width(runs) <= measure:
        return [runs]
    tokens = []                                   # words with their trailing spaces, style kept
    for text, style in runs:
        word = ""
        for ch in text:
            word += ch
            if ch == " ":
                tokens.append((word, style))
                word = ""
        if word:
            tokens.append((word, style))
    rows, row = [], []
    for tok in tokens:
        stripped = (tok[0].rstrip(" "), tok[1])
        limit = measure - (face.size if rows else 0)
        if row and face.width(row + [stripped]) > limit and tok[0].strip():
            rows.append(row)
            row = []
            limit = measure - face.size
        if tok[0].strip() and (limit <= 0 or face.width(row + [stripped]) > limit):
            raise Refused(f"a token exceeds the available measure ({limit:.0f} px)")
        row.append(tok)
    if row:
        rows.append(row)
    return rows


def paginate(face: Face, opt: dict, stanzas: list[list[dict]], measure: float) -> list[list[dict]]:
    """-> slides, each a list of items {"kind": "row"/"gap", "line": id, "runs", "turnover": bool}."""
    top, right, bottom, left = opt["margins"]
    capacity = int((H - top - bottom) // opt["leading"])
    if capacity < 1:
        raise Refused("an option's text area holds no line")
    gap = STANZA_GAP
    slides, cur, used = [], [], 0.0

    def flush():
        nonlocal cur, used
        while cur and cur[-1]["kind"] == "gap":
            cur.pop()
        if cur:
            slides.append(cur)
        cur, used = [], 0.0

    for si, stanza in enumerate(stanzas):
        line_groups = [
            [{"kind": "row", "line": ln["id"], "runs": row, "turnover": ri > 0}
             for ri, row in enumerate(turn_over(face, runs_of(ln["text"]), measure))]
            for ln in stanza
        ]
        need = sum(len(g) for g in line_groups) + (gap if cur else 0)
        if cur and used + need > capacity:
            flush()
        if cur:
            cur.append({"kind": "gap"})
            used += gap
        for rows in line_groups:
            if cur and used + len(rows) > capacity:
                flush()
            if len(rows) <= capacity:
                cur.extend(rows)
                used += len(rows)
            else:
                for item in rows:
                    if used + 1 > capacity:
                        flush()
                    cur.append(item)
                    used += 1
    flush()
    return slides


def draw_runs(d: ImageDraw.ImageDraw, face: Face, x: float, baseline: float, runs, ink) -> None:
    for text, style in runs:
        f = face.font(style)
        y = baseline - (face.size * RAISED_LIFT if style == "in" else 0)
        d.text((x, y), text, font=f, fill=ink, anchor="ls")
        w = f.getlength(text)
        if style == "st" and text.strip():
            lead = len(text) - len(text.lstrip(" "))
            x0 = x + f.getlength(text[:lead])
            x1 = x + f.getlength(text.rstrip(" "))
            ys = round(baseline - face.size * STRIKE_HEIGHT)
            d.rectangle((round(x0), ys, round(x1), ys + max(1, round(face.size / 20)) - 1), fill=ink)
        x += w


def render_slide(face: Face, opt: dict, items: list[dict], n: int, block_x: float, block_w: float) -> tuple[Image.Image, list[int], list[float]]:
    """-> (the slide, the text box [x0, y0, x1, y1] the text rows were drawn in, each row's baseline y)."""
    top, right, bottom, left = opt["margins"]
    paper, ink = rgb(opt["paper"]), rgb(opt["ink"])
    img = Image.new("RGB", (W, H), paper)
    d = ImageDraw.Draw(img)
    lead = opt["leading"]
    height = sum(lead if it["kind"] == "row" else lead * STANZA_GAP for it in items)
    y0 = top
    if opt["vertical"] == "centred":
        y0 = top + max(0.0, ((H - top - bottom) - height) / 2)
    asc, desc = face.main.getmetrics()
    first_baseline = y0 + (lead - (asc + desc)) / 2 + asc
    y = first_baseline
    baselines = []
    for it in items:
        if it["kind"] == "row":
            x = block_x + (face.size if it["turnover"] else 0)
            draw_runs(d, face, x, y, it["runs"], ink)
            baselines.append(round(y, 2))
            y += lead
        else:
            y += lead * STANZA_GAP
    box = [int(block_x), int(y0), int(block_x + block_w + 0.999), int(y0 + height + 0.999)]
    if "head rule" in opt["furniture"]:
        ry = round(top - lead * 0.6)
        d.rectangle((box[0], ry, box[2] - 1, ry + RULE_PX - 1), fill=ink)
    if "folio" in opt["furniture"]:
        folio = ImageFont.truetype(str(FONT_DIR / FONTS[face.key]["file"]), round(face.size * FOLIO_SCALE),
                                   layout_engine=ImageFont.Layout.BASIC)
        d.text((W / 2, H - bottom / 2), str(n), font=folio, fill=ink, anchor="ms")
    return img, box, baselines


def jpeg_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=JPEG_QUALITY, subsampling=0, optimize=False, progressive=False)
    return buf.getvalue()


def render_option(key: str, opt: dict, ed: dict) -> tuple[dict, dict[str, bytes]]:
    face = Face(opt["font"], opt["size"])
    top, right, bottom, left = opt["margins"]
    measure = W - left - right
    slides = paginate(face, opt, ed["stanzas"], measure)
    if len(slides) > fg.SLIDES_MAX:
        raise Refused(f"option {key}: {len(slides)} slides (at most {fg.SLIDES_MAX})")
    rows = [it for s in slides for it in s if it["kind"] == "row"]
    widest = max(face.width(it["runs"]) + (face.size if it["turnover"] else 0) for it in rows)
    block_w = min(widest, measure)
    block_x = left + ((measure - block_w) / 2 if opt["block"] == "centred" else 0)
    files, slide_rec = {}, []
    for n, items in enumerate(slides, 1):
        img, box, baselines = render_slide(face, opt, items, n, block_x, block_w)
        name = f"{key}/slide-{n}.jpg"
        files[name] = jpeg_bytes(img)
        ids = []
        for it in items:
            if it["kind"] == "row" and not it["turnover"] and (not ids or ids[-1] != it["line"]):
                ids.append(it["line"])
        slide_rec.append({"file": name, "sha256": sha256(files[name]), "line_ids": ids, "lines": len(ids),
                          "rows": sum(1 for it in items if it["kind"] == "row"),
                          "stanza_gaps": sum(1 for it in items if it["kind"] == "gap"), "text_box": box,
                          "baselines": baselines})
    text = "".join(ln["text"] for s in ed["stanzas"] for ln in s)
    meta = FONTS[opt["font"]]
    rec = {"key": key, "chosen": False,
           "parameters": {"typeface": meta["family"], "font_file": meta["file"], "instance": meta["instance"],
                          "size_px": opt["size"], "leading_px": opt["leading"], "measure_px": measure,
                          "margins_px": dict(zip(("top", "right", "bottom", "left"), opt["margins"])),
                          "block": opt["block"], "vertical": opt["vertical"],
                          "stanza_gap_leadings": STANZA_GAP, "paper": opt["paper"], "ink": opt["ink"],
                          "furniture": list(opt["furniture"])},
           "slides": slide_rec,
           "lines": sum(s["lines"] for s in slide_rec),
           "turnovers": sum(s["rows"] for s in slide_rec) - sum(s["lines"] for s in slide_rec),
           "missing_glyphs": len(face.missing(text))}
    return rec, files


# ------------------------------------------------------------------ output

def _inside(p: Path, parent: Path) -> bool:
    try:
        p.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def check_out(out: Path) -> None:
    for bad in FORBIDDEN_OUT:
        if _inside(out, bad):
            raise Refused(f"--out under {bad.relative_to(ROOT)}/ is never allowed")
    if _inside(out, ROOT) and not _inside(out, IGNORED_OUT):
        raise Refused("--out is inside the repository: use a folder outside it, or under release/typeset-options/ (git-ignored)")


def font_records() -> list[dict]:
    out = []
    for key, m in FONTS.items():
        if not any(o["font"] == key for o in OPTIONS):
            continue
        lic = (FONT_DIR / m["licence_file"]).read_text(encoding="utf-8", errors="replace")
        first = next((ln.strip() for ln in lic.splitlines() if ln.strip()), "")
        out.append({"key": key, "family": m["family"], "file": f"tools/fonts/{m['file']}",
                    "sha256": sha256((FONT_DIR / m["file"]).read_bytes()), "licence": m["licence"],
                    "licence_file": f"tools/fonts/{m['licence_file']}", "copyright": first})
    return out


def sheet(manifest: dict) -> str:
    def dl(pairs):
        return "<dl>" + "".join(f"<dt>{html.escape(k)}</dt><dd>{html.escape(str(v))}</dd>" for k, v in pairs) + "</dl>"

    sections = []
    for o in manifest["options"]:
        p = o["parameters"]
        mg = p["margins_px"]
        pairs = [("typeface", f"{p['typeface']} ({p['instance']})"), ("size / leading", f"{p['size_px']} / {p['leading_px']} px"),
                 ("measure", f"{p['measure_px']} px"),
                 ("margins t r b l", f"{mg['top']} {mg['right']} {mg['bottom']} {mg['left']} px"),
                 ("block", p["block"]), ("vertical", p["vertical"]),
                 ("stanza gap", f"{p['stanza_gap_leadings']} leading"), ("paper", p["paper"]), ("ink", p["ink"]),
                 ("furniture", ", ".join(p["furniture"]) or "none"),
                 ("slides", f"{len(o['slides'])} ({' + '.join(str(s['lines']) for s in o['slides'])} lines)"),
                 ("turnovers", o["turnovers"]), ("missing glyphs", o["missing_glyphs"]),
                 ("limits", ", ".join(f"{n} {'pass' if o['limits'][n]['ok'] else 'FAIL'}" for n in APPLICABLE))]
        imgs = "".join(f'<img src="{html.escape(s["file"])}" width="360" height="450" alt="">' for s in o["slides"])
        sections.append(f'<section><h2>{html.escape(o["key"])}</h2><div class="imgs">{imgs}</div>{dl(pairs)}</section>')
    fonts = "".join(f"<tr><td>{html.escape(f['family'])}</td><td>{html.escape(f['file'])}</td>"
                    f"<td>{html.escape(f['licence'])}</td><td>{html.escape(f['licence_file'])}</td>"
                    f"<td>{html.escape(f['copyright'])}</td></tr>" for f in manifest["fonts"])
    return ("<!doctype html><html lang=en><meta charset=utf-8><meta name=robots content=noindex>"
            "<meta name=viewport content='width=device-width,initial-scale=1'><title>typeset post options</title>"
            "<style>body{font:14px/1.4 ui-monospace,monospace;background:#777;color:#fff;margin:16px}"
            "section{margin:0 0 32px}.imgs{display:flex;gap:16px;flex-wrap:wrap}img{max-width:100%;height:auto}"
            "dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 12px}dt{opacity:.7}dd{margin:0}"
            "table{border-collapse:collapse}td{border-top:1px solid #999;padding:4px 8px;vertical-align:top}</style>"
            f"<p>{html.escape(manifest['piece'])} {html.escape(manifest['version'])}: {manifest['lines']} lines, "
            f"{len(manifest['stanzas'])} stanzas. Options only: none is chosen (#253 decision 6). "
            f"Slides are {W} x {H} JPEG.</p>"
            + "".join(sections)
            + f"<h2>fonts</h2><table>{fonts}</table></html>\n")


def build(piece: str, out: Path | None = None, root: Path = ROOT, edition: dict | None = None) -> dict:
    """Render every option for `piece` into `out` (default release/typeset-options/<piece>/)."""
    out = Path(out) if out is not None else IGNORED_OUT / piece
    check_out(out)
    ed = edition if edition is not None else load_edition(piece, root)
    options, files = [], {}
    for i, opt in enumerate(OPTIONS):
        rec, written = render_option(f"{i + 1:02d}", opt, ed)
        options.append(rec)
        files.update(written)
    with tempfile.TemporaryDirectory(prefix="typeset-options-stage-") as stage_dir:
        stage = Path(stage_dir)
        for name, body in files.items():
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
        for rec in options:
            res = fg.check_limits([stage / s["file"] for s in rec["slides"]], "", [], [], [])
            rec["limits"] = {n: {"ok": res[n][0], "detail": res[n][1]} for n in APPLICABLE}
            rec["limits_not_applicable"] = dict(NOT_APPLICABLE)
            failed = [n for n in APPLICABLE if not res[n][0]]
            if failed:
                raise Refused(f"option {rec['key']}: outside the platform limits: " + "; ".join(f"{n}: {res[n][1]}" for n in failed))
    out.mkdir(parents=True, exist_ok=True)
    for d in list(out.iterdir()):
        if d.is_dir() and re.fullmatch(r"\d{2}", d.name):
            for p in list(d.iterdir()):
                if p.is_file() and p.name.startswith("slide-") and p.suffix == ".jpg" and f"{d.name}/{p.name}" not in files:
                    p.unlink()
            if not any(d.iterdir()):
                d.rmdir()
    for name, body in files.items():
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
    manifest = {"tool": TOOL_VERSION, "pillow": PIL.__version__, "piece": ed["piece"], "version": ed["version"],
                "pages": ed["pages"], "stanzas": [len(s) for s in ed["stanzas"]],
                "lines": sum(len(s) for s in ed["stanzas"]), "chosen": None, "recommended": None,
                "options": options, "fonts": font_records()}
    files["index.html"] = sheet(manifest).encode("utf-8")
    (out / "index.html").write_bytes(files["index.html"])
    manifest["files"] = {n: sha256(b) for n, b in sorted(files.items())}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--piece", required=True, help="piece id, e.g. p001")
    ap.add_argument("--out", type=Path, help="output folder (default release/typeset-options/<piece>/)")
    args = ap.parse_args(argv)
    try:
        m = build(args.piece, args.out)
    except be.Disagree as e:
        print(f"refused: the inputs disagree: {e}", file=sys.stderr)
        return 2
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return e.code
    for o in m["options"]:
        print(f"{o['key']}  {o['parameters']['typeface']} {o['parameters']['size_px']}/{o['parameters']['leading_px']}  "
              f"slides {len(o['slides'])}  lines {o['lines']}  turnovers {o['turnovers']}  missing glyphs {o['missing_glyphs']}")
    out = args.out if args.out is not None else IGNORED_OUT / args.piece
    print(f"{m['piece']} {m['version']}: {m['lines']} lines; none chosen; {out / 'index.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
