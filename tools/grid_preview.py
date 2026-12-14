#!/usr/bin/env python3
"""Mock up the account's profile grid for the next posts, once per frame option (journal-handwritten-web #47).

The author asked to see cover tiles side by side as a grid (#47, 2026-10-31) to judge whether the
account has one recognizable look. This tool renders that: for each frame option it builds the
first image of every post in the selection, then lays the posts out as the profile grid shows them,
three columns, newest first, each tile the centred 3:4 crop the profile grid has used since early 2025
(a web-sourced fact, not Instagram's own documentation; #253). It does not choose an option: every
grid is labelled with its option's values and the manifest says `"chosen": null`.

    python3 tools/grid_preview.py --out OUTSIDE_REPO/grid [--count 9] [--next N] [--start PAGE] [--pages P1,P2,...]

Options rendered (OPTIONS below):
    grey-4x5      flat mid grey rgb(128,128,128), soft shadow, 1080 x 1350: the look the author
                  approved for page 1, posted 2026-11-30 (#253)
    grey-1x1      the same look on the 1080 x 1080 square
    treatment-9   the full-page slide tools/facsimile_post.py builds today (1080 x 1080)

Selection: with --pages, those pages in the order given. Otherwise --count posts (default 9, three
rows): the newest pages still up on the profile (release/facsimile/posted.json; withdrawn pages are
neither shown nor slated), then the next --next pages in notebook order from --start (default: the
count less up to one row of current posts), passing over recorded pages and holding the flagged ones
the queue holds. When fewer upcoming pages exist, more recent posts fill the grid. The lighter gate is not run here, so the grid can show a
page the queue would still skip for a failed check.

Output (outside the repository; rendered media is never committed):
    index.html                    the grids side by side with a key (position, id, page) and the
                                  crop report
    sheet.jpg                     the same grids as one labelled image
    <option>/grid.jpg             one option's profile grid
    <option>/vf-NNNN.jpg          the full post image the tile is cut from
    manifest.json                 each option's values, each post's crop measurement, sha256 of
                                  every file and input

The crop report measures, per option and page, how many pixels of the drawn page fall outside the
profile tile's 3:4 crop on each side (0 everywhere means the whole page shows in the grid).

Deterministic: the same inputs and Pillow version give the same bytes. Labels carry option names,
values, identifiers and page ids only; the tool refuses to write a text file that would carry a
line of a poem. Exit 64: refused or usage error.
"""
from __future__ import annotations

import argparse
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

TOOL_VERSION = "grid-preview/1"
GREY = (128, 128, 128)
MARGIN = fp.MARGIN                    # the page's margin inside the post, px (as the packages use)
SHADOW = {"offset": [0, 12], "blur": 18, "opacity": 0.45}   # soft, natural: a dark blur below the page
TILE_RATIO = (3, 4)                   # the profile grid's tile, width : height
COLS = 3
TILE_W, TILE_H = 300, 400             # tile size on the mock-up, px
GUTTER = 3                            # gap between tiles, px (the profile grid's thin white rule)
LABEL_H, PAD = 64, 16
SHEET_BG, SHEET_INK = (255, 255, 255), (17, 17, 17)
JPEG = dict(fp.JPEG)

OPTIONS = {
    "grey-4x5": {"size": [1080, 1350], "style": "grey",
                 "label": "mid grey rgb(128,128,128), soft shadow, 1080 x 1350",
                 "note": "as page 1 was posted on 2026-11-30 (#253)"},
    "grey-1x1": {"size": [1080, 1080], "style": "grey",
                 "label": "mid grey rgb(128,128,128), soft shadow, 1080 x 1080",
                 "note": "the same look on the square"},
    "treatment-9": {"size": [1080, 1080], "style": "treatment-9",
                    "label": "treatment 9 full page, 1080 x 1080",
                    "note": "the first slide tools/facsimile_post.py builds today"},
}


class Refused(Exception):
    pass


def profile_crop(size) -> tuple[int, int, int, int]:
    """The centred 3:4 box (left, top, right, bottom) the profile grid shows of a post of `size`."""
    w, h = size
    tw, th = TILE_RATIO
    if w * th > h * tw:                       # wider than 3:4: the sides are cut
        cw = round(h * tw / th)
        x = (w - cw) // 2
        return x, 0, x + cw, h
    ch = round(w * th / tw)                   # taller than 3:4: top and bottom are cut
    y = (h - ch) // 2
    return 0, y, w, y + ch


def page_box(size, drawn) -> tuple[int, int, int, int]:
    """Where a drawn page of size `drawn` sits, centred in a post of `size`."""
    x, y = (size[0] - drawn[0]) // 2, (size[1] - drawn[1]) // 2
    return x, y, x + drawn[0], y + drawn[1]


def outside(box, crop) -> dict:
    """Pixels of `box` beyond each side of `crop`."""
    return {"left": max(0, crop[0] - box[0]), "top": max(0, crop[1] - box[1]),
            "right": max(0, box[2] - crop[2]), "bottom": max(0, box[3] - crop[3])}


def grey_post(img: Image.Image, size) -> tuple[Image.Image, tuple[int, int]]:
    """The page on flat mid grey with a soft shadow; never above its true size."""
    W, H = size
    fg = fp.contain_no_enlarge(img, (W - 2 * MARGIN, H - 2 * MARGIN))
    x0, y0, x1, y1 = page_box(size, fg.size)
    dx, dy = SHADOW["offset"]
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rectangle((x0 + dx, y0 + dy, x1 + dx - 1, y1 + dy - 1),
                                   fill=round(255 * SHADOW["opacity"]))
    mask = mask.filter(ImageFilter.GaussianBlur(SHADOW["blur"]))
    canvas = Image.new("RGB", (W, H), GREY)
    canvas = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), canvas, mask)
    canvas.paste(fg, (x0, y0))
    return canvas, fg.size


def treatment9_post(img: Image.Image, size) -> tuple[Image.Image, tuple[int, int]]:
    """The package's first slide, as tools/facsimile_post.py builds it."""
    if tuple(size) != (fp.W, fp.H):
        raise Refused("treatment 9 is built on the 1080 x 1080 square only")
    geometry: list = []
    slide = fp.page_slides(img, None, geometry=geometry)[0]
    return slide, tuple(geometry[0]["drawn"])


def post_image(img: Image.Image, option: dict) -> tuple[Image.Image, tuple[int, int]]:
    if option["style"] == "grey":
        return grey_post(img, option["size"])
    return treatment9_post(img, option["size"])


def tile(post: Image.Image) -> Image.Image:
    return post.crop(profile_crop(post.size)).resize((TILE_W, TILE_H), Image.LANCZOS)


def grid(tiles_newest_first: list[Image.Image]) -> Image.Image:
    rows = max(1, -(-len(tiles_newest_first) // COLS))
    im = Image.new("RGB", (COLS * TILE_W + (COLS - 1) * GUTTER, rows * TILE_H + (rows - 1) * GUTTER), SHEET_BG)
    for i, t in enumerate(tiles_newest_first):
        r, c = divmod(i, COLS)
        im.paste(t, (c * (TILE_W + GUTTER), r * (TILE_H + GUTTER)))
    return im


def visible_posts(posted: dict, order: list[str]) -> list[str]:
    """The pages up on the profile now, oldest posting first (by posting day, then notebook order).

    `posted` is facsimile_post.posted_pages(): a withdrawn page's value is "withdrawn D"; it is not on
    the profile, and it is not slated again either (tools/release_list.py)."""
    rank = {p: i for i, p in enumerate(order)}
    up = [p for p, d in posted.items() if not str(d).startswith("withdrawn")]
    return sorted(up, key=lambda p: (str(posted[p]), rank.get(p, len(rank))))


def select_pages(inp: fp.Inputs, count: int, start: str | None = None, pages: list[str] | None = None,
                 posted: dict | None = None, upcoming: int | None = None) -> dict:
    """{"pages": [...] oldest first, "posted": [...], "held": [{page, reason}]}.

    Without `pages`: the next `upcoming` pages (default count minus up to one row of current posts) in
    notebook order from `start`, flagged and already-recorded pages passed over, after the newest posts
    still on the profile, `count` in all. When fewer upcoming pages exist, more recent posts fill in."""
    posted = posted or {}
    up = visible_posts(posted, inp.order)
    if pages:
        unknown = [p for p in pages if p not in inp.pages]
        if unknown:
            raise Refused("unknown page(s): " + ", ".join(unknown))
        if len(set(pages)) != len(pages):
            raise Refused("a page is named twice")
        return {"pages": list(pages), "posted": [p for p in pages if p in up], "held": []}
    if count < 1:
        raise Refused("--count must be at least 1")
    if upcoming is None:
        upcoming = count - min(len(up), COLS, count)
    if not 0 <= upcoming <= count:
        raise Refused("--next must be between 0 and --count")
    if start is not None and start not in inp.pages:
        raise Refused(f"unknown page {start}")
    nxt, held = [], []
    started = start is None
    for pid in inp.order:
        if len(nxt) >= upcoming:
            break
        started = started or pid == start
        if not started or pid in posted:
            continue
        if pid in inp.flagged and not fp.gate.check_people(pid, inp.flagged, inp.db.get("decisions", {}))[0]:
            held.append({"page": pid, "reason": "flagged page, held until the author rules on it"})
            continue
        nxt.append(pid)
    shown = up[max(0, len(up) - (count - len(nxt))):] if count > len(nxt) else []
    return {"pages": shown + nxt, "posted": shown, "held": held}


def _jpeg(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", **JPEG)
    return buf.getvalue()


def sheet(grids: dict) -> Image.Image:
    font = fp._font().font_variant(size=18)
    gw = max(g.width for g in grids.values())
    gh = max(g.height for g in grids.values())
    im = Image.new("RGB", (PAD + len(grids) * (gw + PAD), PAD + LABEL_H + gh + PAD), SHEET_BG)
    d = ImageDraw.Draw(im)
    for i, (name, g) in enumerate(grids.items()):
        x = PAD + i * (gw + PAD)
        d.text((x, PAD), name, font=font, fill=SHEET_INK)
        d.text((x, PAD + 24), OPTIONS[name]["label"], font=font.font_variant(size=13), fill=SHEET_INK)
        im.paste(g, (x, PAD + LABEL_H))
    return im


def page_html(sel: dict, ids: dict, report: dict) -> str:
    e = html.escape
    order = sel["pages"]
    newest = list(reversed(order))
    out = [
        "<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Profile grid preview</title>",
        "<style>:root{--bg:#fff;--fg:#111;--line:#ccc}"
        "@media (prefers-color-scheme:dark){:root{--bg:#111;--fg:#eee;--line:#444}}"
        "body{font:14px/1.45 ui-monospace,Menlo,monospace;margin:16px;overflow-wrap:anywhere;"
        "background:var(--bg);color:var(--fg)}.opts{display:flex;flex-wrap:wrap;gap:24px}"
        ".opt{flex:1 1 300px;max-width:460px}.opt img{display:block;width:100%;height:auto}"
        "table{border-collapse:collapse;margin:8px 0 24px}.wrap{overflow-x:auto}"
        "td,th{border:1px solid var(--line);padding:4px 6px;text-align:left}</style>",
        "</head><body>",
        "<h1>Profile grid preview</h1>",
        f"<p>{len(order)} posts, newest first, three columns; each tile is the centred 3:4 crop the profile "
        f"grid shows. One grid per option; none is chosen. Rendered by tools/grid_preview.py ({TOOL_VERSION}).</p>",
        '<div class="opts">',
    ]
    for name, o in OPTIONS.items():
        out.append(f'<div class="opt"><h2>{e(name)}</h2><p>{e(o["label"])}<br>{e(o["note"])}</p>'
                   f'<a href="{e(name)}/grid.jpg"><img src="{e(name)}/grid.jpg" '
                   f'alt="profile grid preview, option {e(name)}, {len(order)} posts"></a></div>')
    out.append("</div><h2>Key</h2><div class=\"wrap\"><table><tr><th>grid position</th><th>id</th>"
               "<th>page</th><th>state</th></tr>")
    for i, pid in enumerate(newest):
        r, c = divmod(i, COLS)
        state = "posted" if pid in sel["posted"] else "next"
        out.append(f"<tr><td>row {r + 1}, column {c + 1}</td><td>{e(ids[pid])}</td><td>{e(pid)}</td>"
                   f"<td>{state}</td></tr>")
    out.append("</table></div>")
    if sel["held"]:
        out.append("<p>Held (flagged): " + ", ".join(e(h["page"]) for h in sel["held"]) + "</p>")
    out.append("<h2>Page outside the tile, px (left, top, right, bottom)</h2><div class=\"wrap\"><table><tr><th>id</th>"
               + "".join(f"<th>{e(n)}</th>" for n in OPTIONS) + "</tr>")
    for pid in order:
        cells = []
        for n in OPTIONS:
            o = report[n][pid]["outside"]
            cells.append("<td>%d, %d, %d, %d</td>" % (o["left"], o["top"], o["right"], o["bottom"]))
        out.append(f"<tr><td>{e(ids[pid])}</td>{''.join(cells)}</tr>")
    out.append("</table></div></body></html>\n")
    return "\n".join(out)


def no_poem_text(inp: fp.Inputs, pages: list[str], texts: dict) -> None:
    """Refuse when any emitted text file carries a line of a poem (eight characters or more)."""
    lines = [fp.line_text(inp, ln)[0] for pid in pages for ls in fp.page_blocks(inp, pid) for ln in ls]
    for name, body in texts.items():
        low = body.lower()
        for line in lines:
            t = " ".join(line.lower().split())
            if len(t) >= 8 and t in low:
                raise Refused(f"{name} would carry a line of a poem; nothing written")


def build(inp: fp.Inputs, sel: dict, out_dir: Path) -> dict:
    pages = sel["pages"]
    if not pages:
        raise Refused("no pages to show")
    files: dict[str, bytes] = {}
    inputs, ids, report, grids = {}, {}, {}, {}
    scans = {}
    for pid in pages:
        scan = inp.scan_path(pid)
        if not scan.exists():
            raise Refused(f"no page scan for {pid}")
        data = scan.read_bytes()
        inputs[str(scan.relative_to(inp.root))] = fp.sha256_bytes(data)
        with Image.open(io.BytesIO(data)) as im:
            scans[pid] = im.convert("RGB")
        ids[pid] = inp.vf(pid)
    for name, opt in OPTIONS.items():
        report[name], tiles = {}, {}
        for pid in pages:
            post, drawn = post_image(scans[pid], opt)
            crop = profile_crop(post.size)
            box = page_box(post.size, drawn)
            report[name][pid] = {"id": ids[pid], "size": list(post.size), "drawn": list(drawn),
                                 "page_box": list(box), "crop": list(crop), "outside": outside(box, crop)}
            files[f"{name}/{ids[pid]}.jpg"] = _jpeg(post)
            tiles[pid] = tile(post)
        grids[name] = grid([tiles[p] for p in reversed(pages)])
        files[f"{name}/grid.jpg"] = _jpeg(grids[name])
    files["sheet.jpg"] = _jpeg(sheet(grids))
    page = page_html(sel, ids, report)
    files["index.html"] = page.encode()
    rel = lambda p: str(Path(p).relative_to(inp.root))  # noqa: E731
    inputs[rel(inp.canon_path)] = fp.sha256_bytes(inp.canon_path.read_bytes())
    # treatment 9's colours come from the palette file (facsimile_post.page_slides -> default_palette)
    inputs[rel(fp.PALETTE_FILE)] = fp.sha256_bytes(fp.PALETTE_FILE.read_bytes())
    manifest = {
        "tool": TOOL_VERSION, "pillow": PIL.__version__, "chosen": None,
        "pages": pages, "posted": sel["posted"], "held": sel["held"],
        "grid": {"columns": COLS, "order": "newest first", "tile_ratio": list(TILE_RATIO),
                 "tile_px": [TILE_W, TILE_H]},
        "options": {n: dict(o, shadow=SHADOW if o["style"] == "grey" else None,
                            background=list(GREY) if o["style"] == "grey" else None, margin=MARGIN,
                            palette=str(fp.PALETTE_FILE.relative_to(ROOT)) if o["style"] == "treatment-9" else None)
                    for n, o in OPTIONS.items()},
        "report": report, "inputs": inputs,
        "files": {k: fp.sha256_bytes(v) for k, v in sorted(files.items())},
    }
    files["manifest.json"] = (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode()
    no_poem_text(inp, pages, {"index.html": page, "manifest.json": files["manifest.json"].decode()})
    for relp, data in sorted(files.items()):
        p = out_dir / relp
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--count", type=int, default=9)
    ap.add_argument("--next", type=int, dest="upcoming")
    ap.add_argument("--start")
    ap.add_argument("--pages", help="comma-separated page ids, in posting order")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        out = a.out.resolve()
        if out == ROOT or ROOT in out.parents:
            raise Refused("--out must be outside the repository (rendered media is never committed)")
        inp = fp.Inputs(ROOT)
        pages = [p.strip() for p in a.pages.split(",") if p.strip()] if a.pages else None
        sel = select_pages(inp, a.count, a.start, pages, fp.posted_pages(ROOT), a.upcoming)
        m = build(inp, sel, out)
    except (Refused, fp.Refused) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 64
    for name in OPTIONS:
        cut = [r["id"] for r in m["report"][name].values() if any(r["outside"].values())]
        print("%-12s %d posts, page cut by the tile on %d: %s" % (name, len(m["pages"]), len(cut), " ".join(cut) or "-"))
    for h in m["held"]:
        print(f"held        {h['page']}: {h['reason']}")
    print(out / "index.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
