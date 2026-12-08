#!/usr/bin/env python3
"""Lane backdrop colour systems: OPTION samples for one page (journal-handwritten-web #718; #207).

The author decided that each lane gets its own colour and backdrop (grey for notebook C, colour on
a yellow backdrop for the yellow notebook, translation and derived work marked cleanly) and chose
no colour system (docs/chats/2026-12-05-yellow-notebook-intake.md; docs/decisions.md requires
concrete options before a visual format is chosen). This tool renders the candidates side by side.
It chooses nothing, posts nothing and changes nothing in tools/facsimile_post.py's output.

    python3 tools/lane_backdrop_options.py PAGE_ID --out DIR

The six samples (the order is not a ranking):
    notebook-c         lane backdrop grey: the notebook C post as decided today (POST_GREY)
    yellow-notebook    the yellow notebook: its scan in colour on a yellow backdrop
    camera-roll        a camera-roll photo witness: a backdrop of its own
    notes              the Notes lane: a backdrop of its own
    derived-own-lane   derived work (translation) in its own lane colour, no mark
    derived-frame      derived work on its source's backdrop with a frame mark around the slide

Each sample is the page's scan (site/img/p/PAGE_ID.jpg) as facsimile_post.post_slide() draws it:
centred, never enlarged above true size (contain_no_enlarge; the scan-size invariant), on the
lane's backdrop over the same soft shadow, POST_W x POST_H. The colour values are sample values for
comparison, not a palette; none is chosen.

DIR must be outside the repository (rendered media is never committed). It receives:
    index.html       the contact sheet's samples with their labels and values
    sheet.png        the six samples as one labelled sheet
    <key>.png        each sample at POST_W x POST_H
    manifest.json    each sample's colours, scan and drawn size, sha256 of every file; "chosen": null

Deterministic: the same scan and Pillow version give the same bytes. Labels hold keys and values
only: no line of the poem and no interpretive text is written to any text file.
Exit codes: 0 written, 64 refused (usage, --out inside the repository, unknown page).
"""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import sys
from pathlib import Path

import PIL
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402

TOOL_VERSION = "lane-backdrop-options/1"
FRAME_PX = 18                        # width of the derived-work frame mark, px
THUMB_W, THUMB_H = 360, 450          # sheet thumbnail (POST_W x POST_H scaled by one third)
LABEL_H = 56
GAP = 12
SHEET_BG, SHEET_INK = (255, 255, 255), (17, 17, 17)

# key, label, backdrop rgb, frame mark rgb or None. Sample values for comparison only.
SYSTEMS = (
    {"key": "notebook-c", "label": "notebook C: grey backdrop", "backdrop": list(fp.POST_GREY), "frame": None},
    {"key": "yellow-notebook", "label": "yellow notebook: yellow backdrop, scan in colour",
     "backdrop": [236, 201, 64], "frame": None},
    {"key": "camera-roll", "label": "camera-roll photo witness: own backdrop",
     "backdrop": [150, 168, 152], "frame": None},
    {"key": "notes", "label": "Notes lane: own backdrop", "backdrop": [196, 176, 150], "frame": None},
    {"key": "derived-own-lane", "label": "derived work: own lane colour, no mark",
     "backdrop": [122, 146, 178], "frame": None},
    {"key": "derived-frame", "label": "derived work: source backdrop (grey) with frame mark",
     "backdrop": list(fp.POST_GREY), "frame": [122, 146, 178]},
)


class Refused(Exception):
    pass


def rgb_text(c) -> str:
    return "rgb(%d,%d,%d)" % tuple(c)


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def render_slide(img: Image.Image, backdrop, frame=None, geometry: list | None = None) -> Image.Image:
    """fp.post_slide's layout on `backdrop`: the scan never enlarged, centred, over the soft shadow.
    With `frame`, a FRAME_PX band of that colour is drawn inside the slide's edge."""
    fg = fp.contain_no_enlarge(img, (fp.POST_W - 2 * fp.POST_MARGIN, fp.POST_H - 2 * fp.POST_MARGIN))
    if geometry is not None:
        geometry.append({"scan": [img.width, img.height], "drawn": [fg.width, fg.height]})
    x, y = (fp.POST_W - fg.width) // 2, (fp.POST_H - fg.height) // 2
    alpha = Image.new("L", (fp.POST_W, fp.POST_H), 0)
    ImageDraw.Draw(alpha).rectangle(
        (x + fp.SHADOW_OFFSET[0], y + fp.SHADOW_OFFSET[1],
         x + fp.SHADOW_OFFSET[0] + fg.width - 1, y + fp.SHADOW_OFFSET[1] + fg.height - 1),
        fill=round(255 * fp.SHADOW_OPACITY))
    alpha = alpha.filter(ImageFilter.GaussianBlur(fp.SHADOW_BLUR))
    canvas = Image.new("RGB", (fp.POST_W, fp.POST_H), tuple(backdrop))
    canvas.paste(Image.new("RGB", (fp.POST_W, fp.POST_H), (0, 0, 0)), (0, 0), alpha)
    canvas.paste(fg, (x, y))
    if frame is not None:
        d = ImageDraw.Draw(canvas)
        for i in range(FRAME_PX):
            d.rectangle((i, i, fp.POST_W - 1 - i, fp.POST_H - 1 - i), outline=tuple(frame))
    return canvas


def _png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "PNG", optimize=False, compress_level=6)
    return buf.getvalue()


def caption(s: dict) -> str:
    c = f"{s['label']} · backdrop {rgb_text(s['backdrop'])}"
    return c + (f" · frame {rgb_text(s['frame'])}" if s["frame"] else "")


def sheet(slides: list[Image.Image]) -> Image.Image:
    font = fp._font().font_variant(size=16)
    cols = 3
    rows = (len(SYSTEMS) + cols - 1) // cols
    cell_h = LABEL_H + THUMB_H + GAP
    im = Image.new("RGB", (GAP + cols * (THUMB_W + GAP), GAP + rows * cell_h), SHEET_BG)
    d = ImageDraw.Draw(im)
    for i, (s, slide) in enumerate(zip(SYSTEMS, slides)):
        x, y = GAP + (i % cols) * (THUMB_W + GAP), GAP + (i // cols) * cell_h
        d.text((x, y), s["key"], font=font, fill=SHEET_INK)
        d.text((x, y + 22), rgb_text(s["backdrop"]) + (" + frame " + rgb_text(s["frame"]) if s["frame"] else ""),
               font=font, fill=SHEET_INK)
        im.paste(slide.resize((THUMB_W, THUMB_H), Image.LANCZOS), (x, y + LABEL_H))
    return im


def sheet_html(page_id: str) -> str:
    e = html.escape
    out = [
        "<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(page_id)} lane backdrops</title>",
        "<style>:root{--bg:#fff;--fg:#111;--line:#ccc}"
        "@media (prefers-color-scheme:dark){:root{--bg:#111;--fg:#eee;--line:#444}}"
        "body{font:14px/1.45 ui-monospace,Menlo,monospace;margin:16px;overflow-wrap:anywhere;"
        "background:var(--bg);color:var(--fg)}"
        ".g{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}"
        "figure{margin:0;border:1px solid var(--line);padding:6px}img{display:block;width:100%;height:auto}"
        "</style></head><body>",
        f"<h1>{e(page_id)} · lane backdrop options</h1>",
        f"<p>Each sample is one option; none is chosen. Rendered by tools/lane_backdrop_options.py ({TOOL_VERSION}).</p>",
        '<div class="g">',
    ]
    for s in SYSTEMS:
        out.append(f'<figure><a href="{e(s["key"])}.png"><img src="{e(s["key"])}.png" '
                   f'alt="{e(caption(s))}" width="{fp.POST_W}" height="{fp.POST_H}"></a>'
                   f"<figcaption>{e(caption(s))}</figcaption></figure>")
    out.append("</div></body></html>\n")
    return "\n".join(out)


def build(img: Image.Image, page_id: str, out_dir: Path) -> dict:
    """Render the six samples of `img` into out_dir; return the manifest."""
    img = img.convert("RGB")
    files: dict[str, bytes] = {}
    slides, samples = [], []
    for s in SYSTEMS:
        geo: list = []
        slide = render_slide(img, s["backdrop"], s["frame"], geo)
        slides.append(slide)
        files[f"{s['key']}.png"] = _png(slide)
        samples.append({"key": s["key"], "label": s["label"], "backdrop": s["backdrop"], "frame": s["frame"],
                        "scan": geo[0]["scan"], "drawn": geo[0]["drawn"], "file": f"{s['key']}.png"})
    files["sheet.png"] = _png(sheet(slides))
    files["index.html"] = sheet_html(page_id).encode()
    manifest = {"tool": TOOL_VERSION, "pillow": PIL.__version__, "page": page_id, "chosen": None,
                "slide": [fp.POST_W, fp.POST_H], "samples": samples,
                "files": {k: sha256(v) for k, v in sorted(files.items())}}
    files["manifest.json"] = (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode()
    for rel, data in sorted(files.items()):
        p = out_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return manifest


def check_out(out: Path) -> Path:
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise Refused("--out must be outside the repository (rendered media is never committed)")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("page")
    ap.add_argument("--out", required=True, type=Path)
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        out = check_out(a.out)
        scan = fp.Inputs(ROOT).scan_path(a.page)
        if not scan.is_file():
            raise Refused(f"no page scan for {a.page}")
        with Image.open(scan) as im:
            m = build(im.convert("RGB"), a.page, out)
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 64
    for s in m["samples"]:
        print("%-18s backdrop %-18s %s" % (s["key"], rgb_text(s["backdrop"]),
                                            "frame " + rgb_text(s["frame"]) if s["frame"] else ""))
    print(out / "index.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
