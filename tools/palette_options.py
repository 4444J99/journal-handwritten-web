#!/usr/bin/env python3
"""Render the card set's open colour choices as labelled samples for one page (journal-handwritten-web #249).

The grey value of the card-set background and cyan as the card-set colour are the author's open
choices (docs/decisions.md, "Left open" 4; #207). This tool does not choose. It renders the page's
card slides once with the palette defaults, then once per alternative in
release/facsimile/palette.json `card_set.options`: each background alternative with the default
card-set colour, and each card-set colour alternative with the default background. Every sample
is labelled with its value; the default is labelled "default" and nothing is marked chosen.

    python3 tools/palette_options.py diary1 --out OUTSIDE_REPO/palette/vf-0001

Output (outside the repository; rendered media is never committed):
    index.html                       the labelled samples side by side, one row per option
    sheet.jpg                        the same as one labelled contact sheet
    <axis>/<label>/vf-NNNN_card-N.jpg  the card slides (1080 x 1080, as the package would post them)
    manifest.json                    each sample's colours and sha256, the inputs' sha256

Deterministic: the same inputs and Pillow version give the same bytes. The labels and sheet carry
values and the axis names only. Card slides hold no line of the poem; the tool refuses to write
any text file that would. Exit 64: refused.
"""
from __future__ import annotations

import argparse
import html
import io
import json
import re
import sys
from pathlib import Path

import PIL
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402

TOOL_VERSION = "palette-options/1"
DATE = "2026-11-30"                  # a fixed date for the card's entered / rev.date: no clock
THUMB = 270                          # sheet thumbnail edge, px
LABEL_H = 44
GAP = 12
SHEET_BG, SHEET_INK = (255, 255, 255), (17, 17, 17)
AXES = {
    "background": "card-set background (default card-set colour)",
    "frame": "card-set colour (default background)",
}
JPEG = dict(fp.JPEG)


class Refused(Exception):
    pass


def slug(label: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
    if not s:
        raise Refused(f"option label {label!r} gives no file name")
    return s


def rgb_text(c) -> str:
    return "rgb(%d,%d,%d)" % tuple(c)


def option_rows(pal: dict) -> list[dict]:
    """One row per sample: the default first, then each alternative on each axis, in palette order.

    Each row is {axis, label, background, frame, default}. An alternative equal to the default on
    its axis is the default row and is not repeated."""
    card = pal["card"]
    rows = [{"axis": "default", "label": "default", "background": card["background"], "frame": card["frame"],
             "default": True}]
    for axis in AXES:
        for opt in card["options"][axis]:
            if opt["rgb"] == card[axis]:
                continue
            rows.append({"axis": axis, "label": opt["label"],
                         "background": opt["rgb"] if axis == "background" else card["background"],
                         "frame": opt["rgb"] if axis == "frame" else card["frame"], "default": False})
    seen = set()
    for r in rows:
        key = (r["axis"], slug(r["label"]))
        if key in seen:
            raise Refused(f"two {r['axis']} options share the file name {key[1]}")
        seen.add(key)
    return rows


def caption(row: dict, pal: dict) -> str:
    card = pal["card"]
    bg_label = next((o["label"] for o in card["options"]["background"] if o["rgb"] == row["background"]), None)
    fr_label = next((o["label"] for o in card["options"]["frame"] if o["rgb"] == row["frame"]), None)
    bg = f"background {bg_label or ''} {rgb_text(row['background'])}".replace("  ", " ")
    fr = f"card-set colour {fr_label or ''} {rgb_text(row['frame'])}".replace("  ", " ")
    return ("default · " if row["default"] else "") + bg + " · " + fr


def _jpeg(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", **JPEG)
    return buf.getvalue()


def sheet(rows: list[dict], slides: dict, pal: dict) -> Image.Image:
    font = fp._font().font_variant(size=20)
    n = len(fp.DOMAINS)
    w = GAP + n * (THUMB + GAP)
    row_h = LABEL_H + THUMB + GAP
    im = Image.new("RGB", (w, GAP + len(rows) * row_h), SHEET_BG)
    d = ImageDraw.Draw(im)
    for i, r in enumerate(rows):
        y = GAP + i * row_h
        d.text((GAP, y + 10), caption(r, pal), font=font, fill=SHEET_INK)
        for j, s in enumerate(slides[i]):
            im.paste(s.resize((THUMB, THUMB), Image.LANCZOS), (GAP + j * (THUMB + GAP), y + LABEL_H))
    return im


def sheet_html(vf: str, page_id: str, rows: list[dict], paths: list[list[str]], pal: dict) -> str:
    e = html.escape
    out = [
        "<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(vf)} card colours</title>",
        "<style>:root{--bg:#fff;--fg:#111;--line:#ccc}"
        "@media (prefers-color-scheme:dark){:root{--bg:#111;--fg:#eee;--line:#444}}"
        "body{font:14px/1.45 ui-monospace,Menlo,monospace;margin:16px;overflow-wrap:anywhere;"
        "background:var(--bg);color:var(--fg)}table{border-collapse:collapse;margin:8px 0 24px}"
        "td,th{border:1px solid var(--line);padding:6px;vertical-align:top;text-align:left}"
        ".wrap{overflow-x:auto}img{display:block;width:200px;height:auto}"
        ".sw{display:inline-block;width:14px;height:14px;border:1px solid var(--line);vertical-align:middle}</style>",
        "</head><body>",
        f"<h1>{e(vf)} · card-set colour options</h1>",
        f"<p>Page {e(page_id)}. The grey value and the card-set colour are open choices "
        "(docs/decisions.md, Left open 4). Each row is one option; none is chosen. "
        f"Rendered by tools/palette_options.py ({TOOL_VERSION}) from release/facsimile/palette.json.</p>",
        '<div class="wrap"><table><tr><th>option</th>'
        + "".join(f"<th>card {i + 1} · {e(d)}</th>" for i, d in enumerate(fp.DOMAINS)) + "</tr>",
    ]
    for r, ps in zip(rows, paths):
        sw = (f'<span class="sw" style="background:{rgb_text(r["background"])}"></span> '
              f'<span class="sw" style="background:{rgb_text(r["frame"])}"></span>')
        out.append(f"<tr><td>{sw}<br>{e(caption(r, pal))}</td>")
        for i, p in enumerate(ps):
            out.append(f'<td><a href="{e(p)}"><img src="{e(p)}" alt="{e(caption(r, pal))}, card {i + 1}" '
                       f'width="{fp.W}" height="{fp.H}"></a></td>')
        out.append("</tr>")
    out.append("</table></div></body></html>\n")
    return "\n".join(out)


def no_poem_text(inp: fp.Inputs, page_id: str, texts: dict) -> None:
    """Refuse when any emitted text file carries a line of the poem (eight characters or more)."""
    lines = [fp.line_text(inp, ln)[0] for ls in fp.page_blocks(inp, page_id) for ln in ls]
    for name, body in texts.items():
        low = body.lower()
        for line in lines:
            t = " ".join(line.lower().split())
            if len(t) >= 8 and t in low:
                raise Refused(f"{name} would carry a line of the poem; nothing written")


def build(inp: fp.Inputs, page_id: str, out_dir: Path) -> dict:
    if page_id not in inp.pages:
        raise Refused(f"unknown page {page_id}")
    scan = inp.scan_path(page_id)
    if not scan.exists():
        raise Refused(f"no page scan for {page_id}")
    scan_bytes = scan.read_bytes()
    with Image.open(scan) as im:
        img = im.convert("RGB")
    card = fp.build_card(inp, page_id, DATE, scan_bytes, img)
    pal = inp.palette
    vf = inp.vf(page_id)
    rows = option_rows(pal)
    files: dict[str, bytes] = {}
    slides, paths, samples = [], [], []
    for r in rows:
        row_slides, row_paths = [], []
        for i, d in enumerate(fp.DOMAINS):
            s = fp.card_slide(fp.slide_rows(d, card[d]), i + 1, pal, background=r["background"], colour=r["frame"])
            p = f"{r['axis']}/{slug(r['label'])}/{vf}_card-{i + 1}.jpg"
            files[p] = _jpeg(s)
            row_slides.append(s)
            row_paths.append(p)
            samples.append({"file": p, "axis": r["axis"], "label": r["label"], "default": r["default"],
                            "card": i + 1, "domain": d, "background": list(r["background"]),
                            "frame": list(r["frame"]), "sliver": list(fp.sliver_for(pal["card"]["subset"], i + 1))})
        slides.append(row_slides)
        paths.append(row_paths)
    files["sheet.jpg"] = _jpeg(sheet(rows, slides, pal))
    page = sheet_html(vf, page_id, rows, paths, pal)
    files["index.html"] = page.encode()
    rel = lambda p: str(Path(p).relative_to(inp.root))  # noqa: E731
    manifest = {
        "tool": TOOL_VERSION, "pillow": PIL.__version__, "page": page_id, "id": vf, "date": DATE,
        "chosen": None,
        # the scan as build_card read it; the palette and canonical data must be readable; the other
        # card inputs are recorded when present (a missing optional one is not an input)
        "inputs": {rel(scan): fp.sha256_bytes(scan_bytes),
                   **{rel(p): fp.sha256_bytes(p.read_bytes()) for p in (inp.palette_path, inp.canon_path)},
                   **{rel(p): fp.sha256_bytes(p.read_bytes()) for p in (
                       inp.review_path, inp.root / "release/facsimile" / fp.SET_FILE.name,
                       inp.weather_path, inp.chronology_path, inp.dates_path,
                       fp.prosody.path_for(inp.root, page_id), fp.FONT) if p.is_file()}},
        "options": [{"axis": r["axis"], "label": r["label"], "default": r["default"],
                     "background": list(r["background"]), "frame": list(r["frame"])} for r in rows],
        "samples": samples,
        "files": {k: fp.sha256_bytes(v) for k, v in sorted(files.items())},
    }
    files["manifest.json"] = (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode()
    no_poem_text(inp, page_id, {"index.html": page, "manifest.json": files["manifest.json"].decode()})
    for relp, data in sorted(files.items()):
        p = out_dir / relp
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("page")
    ap.add_argument("--out", required=True, type=Path)
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        out = a.out.resolve()
        if out == ROOT or ROOT in out.parents:
            raise Refused("--out must be outside the repository (rendered media is never committed)")
        m = build(fp.Inputs(ROOT), a.page, out)
    except (Refused, fp.Refused) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 64
    for o in m["options"]:
        print("%-10s %-14s background %-18s card-set colour %s%s" % (
            o["axis"], o["label"], rgb_text(o["background"]), rgb_text(o["frame"]), "  (default)" if o["default"] else ""))
    print(out / "index.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
