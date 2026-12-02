#!/usr/bin/env python3
"""Font fill-in sheet: read photographs of the filled-in sheet into a separate test font (#15).

The fill-in sheet (`claude/fillin_sheet.pdf`, Letter) asks for the handwriting font's weak
characters again: page 1 has X Q Z V K G J, the digits and twelve punctuation marks four times
each; page 2 has x z j q and fifteen capitals three times each. Every cell has a grey label, a
dotted x-height line and a solid baseline, and each page has four registration marks. This tool
replaces the absent `ingest_fillin.py` of the first build sessions.

    python3 tools/fillin_font.py layout [--sheet PDF]                  # the cell layout read from the PDF, as JSON
    python3 tools/fillin_font.py blank OUT.png [--page 1] [--dpi 150]  # a blank page raster (print check, tests)
    python3 tools/fillin_font.py ingest --photo P1.jpg --photo P2.jpg --out DIR
            [--sheet PDF] [--base FONT] [--pick X=2 ...] [--family NAME] [--dpi 300] [--ink 0.6]

`ingest` finds the four registration marks in each photograph, straightens the page onto the
sheet's own geometry (read from the PDF, nothing hard-coded), decides which page it is, cuts every
cell, keeps the dark ink and drops the grey guides and label, traces the ink into outlines and
builds a TrueType font. The cell's baseline becomes the font baseline and its dotted line the
x-height (the base font's x-height when `--base` is given, else 400 units of 1000).

With `--base` (for example `site/fonts/handwriting.woff2`) every glyph of that font is carried over
and the sheet's characters replace the base glyphs for the same characters; its GSUB is kept. The
result is always a separate test font with its own family name ("Fill-in Test" unless --family):
the base font file is only read. Without `--base` the font holds the sheet's characters only.

Which sample of a character becomes the glyph is the author's choice: `--pick X=2` takes the second
X. Without a pick the first filled sample is used, and the manifest says so for every glyph
("first-filled", not an author choice). Every sample is in the proof sheet to choose from.

DIR must not exist and must not lie under site/, studio/, release/, releases/, dist/ or public/:
the outputs are private trial material, never published. DIR receives

    <family>.ttf      the test font
    manifest.json     sheet and photo hashes, the marks found, every cell (filled or empty), every glyph
    proof.png         per character: each sample's crop (the used one framed) and the new glyph

The manifest names files by hash, not by local path. Photographs must be upright (registration
marks in the four corners, page number at the bottom) and in a format Pillow reads (JPEG, PNG;
export HEIC as JPEG first). Pillow, numpy and fontTools are required (requirements.txt).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import re
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SHEET = ROOT / "claude" / "fillin_sheet.pdf"
FORBIDDEN_OUTPUT_PARTS = {"site", "studio", "release", "releases", "dist", "public"}
DEFAULT_FAMILY = "Fill-in Test"
DEFAULT_XHEIGHT_UNITS = 400
UPM = 1000
SIDE_BEARING = 50
MAX_PIXELS = 60_000_000
TOOL_VERSION = 1


class FillinError(ValueError):
    """The sheet, a photograph or an option cannot be used; nothing was written."""


# --------------------------------------------------------------------------- sheet layout (PDF)

_OBJ_RE = re.compile(rb"(\d+)\s+0\s+obj(.*?)endobj", re.S)
_TOKEN_RE = re.compile(
    r"\((?:\\.|[^\\)])*\)"          # string
    r"|\[|\]"                         # array brackets
    r"|/[^\s/\[\]()<>]+"              # name
    r"|[-+]?(?:\d+\.?\d*|\.\d+)"      # number
    r"|[A-Za-z*'\"]+",               # operator
    re.S,
)


def _decode_stream(obj: bytes) -> bytes:
    m = re.search(rb"stream\r?\n(.*?)\r?\n?endstream", obj, re.S)
    if not m:
        raise FillinError("page contents object has no stream")
    data = m.group(1)
    filters = re.findall(rb"/(ASCII85Decode|FlateDecode|A85|Fl)\b", obj[: m.start()])
    for f in filters:
        if f in (b"ASCII85Decode", b"A85"):
            data = data.strip()
            if data.startswith(b"<~"):
                data = data[2:]
            end = data.find(b"~>")
            data = base64.a85decode(data[:end] if end >= 0 else data, adobe=False)
        else:
            data = zlib.decompress(data)
    return data


def _unescape(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            out.append({"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f"}.get(n, n))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _parse_page(content: str):
    """Filled rectangles, stroked rectangles, stroked lines (with dash state) and text labels."""
    filled, stroked, lines, texts = [], [], [], []
    stack, path, dashed, array = [], [], False, None
    fill_gray = 0.0
    for tok in _TOKEN_RE.findall(content):
        if tok == "[":
            array = []
            continue
        if tok == "]":
            stack.append(array or [])
            array = None
            continue
        if array is not None:
            array.append(tok)
            continue
        if tok.startswith("(") or tok.startswith("/") or re.fullmatch(r"[-+]?(?:\d+\.?\d*|\.\d+)", tok):
            stack.append(tok)
            continue
        op, args = tok, stack
        stack = []
        if op == "cm":
            nums = [float(a) for a in args[-6:]]
            if nums != [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]:
                raise FillinError("sheet uses a transformed coordinate system; only the plain layout is read")
        elif op == "g":
            fill_gray = float(args[-1])
        elif op == "d":
            dashed = bool(args and isinstance(args[0], list) and args[0])
        elif op == "re":
            x, y, w, h = (float(a) for a in args[-4:])
            path.append(("re", x, y, w, h))
        elif op == "m":
            path.append(("m", float(args[-2]), float(args[-1])))
        elif op == "l":
            path.append(("l", float(args[-2]), float(args[-1])))
        elif op in ("f", "f*", "F", "B", "B*"):
            for p in path:
                if p[0] == "re":
                    filled.append({"x": p[1], "y": p[2], "w": p[3], "h": p[4], "gray": fill_gray})
            path = []
        elif op == "S":
            last = None
            for p in path:
                if p[0] == "re":
                    stroked.append({"x": p[1], "y": p[2], "w": p[3], "h": p[4]})
                elif p[0] == "m":
                    last = (p[1], p[2])
                elif p[0] == "l" and last is not None:
                    lines.append({"x0": last[0], "y0": last[1], "x1": p[1], "y1": p[2], "dashed": dashed})
                    last = (p[1], p[2])
            path = []
        elif op == "n":
            path = []
        elif op == "Tm":
            texts.append({"x": float(args[-2]), "y": float(args[-1]), "text": None})
        elif op == "Tj" and args and args[-1].startswith("("):
            if texts and texts[-1]["text"] is None:
                texts[-1]["text"] = _unescape(args[-1][1:-1])
    return filled, stroked, lines, [t for t in texts if t["text"] is not None]


def read_layout(sheet: Path = DEFAULT_SHEET) -> dict:
    """Read the cells, guides, labels and registration marks of every page of the sheet PDF."""
    data = Path(sheet).read_bytes()
    objs = {int(m.group(1)): m.group(2) for m in _OBJ_RE.finditer(data)}
    pages_obj = next((o for o in objs.values() if re.search(rb"/Type\s*/Pages\b", o)), None)
    if pages_obj is None:
        raise FillinError("not a sheet PDF: no page tree")
    kids = [int(k) for k in re.findall(rb"(\d+)\s+0\s+R", re.search(rb"/Kids\s*\[(.*?)\]", pages_obj, re.S).group(1))]
    pages, samples = [], {}
    for index, kid in enumerate(kids, 1):
        page = objs[kid]
        box = [float(v) for v in re.search(rb"/MediaBox\s*\[(.*?)\]", page, re.S).group(1).split()]
        contents = int(re.search(rb"/Contents\s+(\d+)\s+0\s+R", page).group(1))
        filled, stroked, lines, texts = _parse_page(_decode_stream(objs[contents]).decode("latin-1"))
        marks = [f for f in filled if f["gray"] == 0.0 and abs(f["w"] - f["h"]) < 0.01 and f["w"] > 15]
        if len(marks) != 4:
            raise FillinError(f"page {index}: expected 4 registration marks, found {len(marks)}")
        cells = []
        for r in sorted(stroked, key=lambda r: (-round(r["y"] + r["h"], 1), r["x"])):
            inside = lambda x, y: r["x"] <= x <= r["x"] + r["w"] and r["y"] <= y <= r["y"] + r["h"]
            guides = [ln for ln in lines if inside(ln["x0"], ln["y0"]) and inside(ln["x1"], ln["y1"])]
            base = [ln["y0"] for ln in guides if not ln["dashed"]]
            xh = [ln["y0"] for ln in guides if ln["dashed"]]
            label = [t for t in texts if inside(t["x"], t["y"])]
            if len(base) != 1 or len(xh) != 1 or len(label) != 1:
                continue  # not a writing cell
            char = label[0]["text"]
            samples[char] = samples.get(char, 0) + 1
            cells.append({
                "char": char, "sample": samples[char],
                "x": r["x"], "y": r["y"], "w": r["w"], "h": r["h"],
                "baseline": base[0], "xheight": xh[0], "label_y": label[0]["y"],
            })
        if not cells:
            raise FillinError(f"page {index}: no writing cells found")
        pages.append({
            "page": index, "width": box[2] - box[0], "height": box[3] - box[1],
            "marks": [{"x": m["x"] + m["w"] / 2, "y": m["y"] + m["h"] / 2, "size": m["w"]} for m in marks],
            "cells": cells,
        })
    return {"sheet_sha256": hashlib.sha256(data).hexdigest(), "pages": pages,
            "characters": list(samples), "samples": samples}


def _corner_marks(page: dict) -> list[tuple[float, float]]:
    """Mark centres in page points ordered top-left, top-right, bottom-right, bottom-left (y up)."""
    cx = sum(m["x"] for m in page["marks"]) / 4
    cy = sum(m["y"] for m in page["marks"]) / 4
    pick = lambda fx, fy: next(m for m in page["marks"] if fx(m["x"], cx) and fy(m["y"], cy))
    lt, gt = (lambda a, b: a < b), (lambda a, b: a > b)
    return [(m["x"], m["y"]) for m in (pick(lt, gt), pick(gt, gt), pick(gt, lt), pick(lt, lt))]


def render_blank(page: dict, dpi: float = 150):
    """Rasterise one page of the layout: marks, cell frames, guides and labels (grey levels as printed)."""
    from PIL import Image, ImageDraw, ImageFont
    k = dpi / 72.0
    W, H = round(page["width"] * k), round(page["height"] * k)
    im = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(im)
    X = lambda x: x * k
    Y = lambda y: (page["height"] - y) * k
    for m in page["marks"]:
        for frac, val in ((1.0, 0), (16.19798 / 22.67717, 255), (9.718785 / 22.67717, 0)):
            s = m["size"] * frac / 2
            d.rectangle([X(m["x"] - s), Y(m["y"] + s), X(m["x"] + s), Y(m["y"] - s)], fill=val)
    try:
        font = ImageFont.truetype(str(ROOT / "tools" / "fonts" / "DejaVuSansMono.ttf"), max(6, round(5.5 * k)))
    except OSError:
        font = ImageFont.load_default()
    lw = max(1, round(0.35 * k))
    for c in page["cells"]:
        d.rectangle([X(c["x"]), Y(c["y"] + c["h"]), X(c["x"] + c["w"]), Y(c["y"])], outline=204, width=lw)
        x0, x1 = X(c["x"] + 2.27), X(c["x"] + c["w"] - 2.27)
        step = max(2, round(1.2 * k))
        xx = x0
        while xx < x1:
            d.line([xx, Y(c["xheight"]), min(xx + step, x1), Y(c["xheight"])], fill=209, width=lw)
            xx += 2 * step
        d.line([x0, Y(c["baseline"]), x1, Y(c["baseline"])], fill=184, width=lw)
        d.text((X(c["x"] + 2.55), Y(c["label_y"]) - round(5.5 * k)), c["char"], fill=115, font=font)
    return im


# --------------------------------------------------------------------------- photograph geometry

def _otsu(values) -> float:
    import numpy as np
    hist = np.bincount(values.astype(np.uint8).ravel(), minlength=256).astype(float)
    total = hist.sum()
    w0 = np.cumsum(hist)
    m0 = np.cumsum(hist * np.arange(256))
    mt = m0[-1]
    w1 = total - w0
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mt * w0 / total - m0) ** 2 / (w0 * w1)
    between[~np.isfinite(between)] = 0
    return float(np.argmax(between))


def _components(mask):
    """Connected components (8-neighbour) of a boolean array: list of (count, x0, y0, x1, y1)."""
    import numpy as np
    h, w = mask.shape
    labels = np.zeros((h, w), dtype=np.int32)
    out, current = [], 0
    ys, xs = np.nonzero(mask)
    for sy, sx in zip(ys.tolist(), xs.tolist()):
        if labels[sy, sx]:
            continue
        current += 1
        labels[sy, sx] = current
        stack = [(sy, sx)]
        n, x0, y0, x1, y1 = 0, sx, sy, sx, sy
        while stack:
            y, x = stack.pop()
            n += 1
            x0, x1, y0, y1 = min(x0, x), max(x1, x), min(y0, y), max(y1, y)
            for dy in (-1, 0, 1):
                ny = y + dy
                if ny < 0 or ny >= h:
                    continue
                for dx in (-1, 0, 1):
                    nx = x + dx
                    if 0 <= nx < w and mask[ny, nx] and not labels[ny, nx]:
                        labels[ny, nx] = current
                        stack.append((ny, nx))
        out.append((n, x0, y0, x1, y1))
    return out


def find_marks(gray) -> list[tuple[float, float]]:
    """The four registration marks of an upright photograph, as photo pixel centres TL, TR, BR, BL."""
    import numpy as np
    W, H = gray.size
    scale = min(1.0, 1000.0 / max(W, H))
    small = gray.resize((max(1, round(W * scale)), max(1, round(H * scale)))) if scale < 1 else gray
    arr = np.asarray(small, dtype=np.uint8)
    t = _otsu(arr)
    # Otsu's dark class is the values at or below the threshold (its histogram split includes bin t):
    # a two-level sheet thresholds at 0, and a strict comparison would leave no dark pixels at all.
    dark = arr <= t
    sh, sw = dark.shape
    found = []
    corners = [(0, 0), (sw, 0), (sw, sh), (0, sh)]
    for ci, (cx, cy) in enumerate(corners):
        rx0, rx1 = (0, int(sw * 0.4)) if cx == 0 else (int(sw * 0.6), sw)
        ry0, ry1 = (0, int(sh * 0.4)) if cy == 0 else (int(sh * 0.6), sh)
        region = dark[ry0:ry1, rx0:rx1]
        best = None
        for n, x0, y0, x1, y1 in _components(region):
            bw, bh = x1 - x0 + 1, y1 - y0 + 1
            if bw < 7 or bh < 7 or not (0.7 <= bw / bh <= 1.43):
                continue
            if not (0.3 <= n / (bw * bh) <= 0.75):
                continue
            box = region[y0:y1 + 1, x0:x1 + 1]
            c0, c1 = int(bh * 0.4), int(bh * 0.6) + 1
            d0, d1 = int(bw * 0.4), int(bw * 0.6) + 1
            if box[c0:c1, d0:d1].mean() < 0.8:
                continue  # the inner square must be dark
            ring = [box[int(bh * 0.21), d0:d1].mean(), box[int(bh * 0.79), d0:d1].mean(),
                    box[c0:c1, int(bw * 0.21)].mean(), box[c0:c1, int(bw * 0.79)].mean()]
            if max(ring) > 0.4:
                continue  # the white ring between the two squares must be light
            mx, my = rx0 + (x0 + x1 + 1) / 2, ry0 + (y0 + y1 + 1) / 2
            dist = math.hypot(mx - cx, my - cy)
            if best is None or dist < best[0]:
                best = (dist, rx0 + x0, ry0 + y0, rx0 + x1 + 1, ry0 + y1 + 1)
        if best is None:
            raise FillinError(
                "registration mark not found in the %s corner; photograph the whole page, upright and flat"
                % ("top-left", "top-right", "bottom-right", "bottom-left")[ci])
        found.append(best[1:])
    full = np.asarray(gray, dtype=np.uint8)
    centres = []
    for x0, y0, x1, y1 in found:
        # refine at full resolution: the bounding box of the dark pixels in a window around the mark
        pad = (x1 - x0) * 0.3
        X0, Y0 = max(0, int((x0 - pad) / scale)), max(0, int((y0 - pad) / scale))
        X1, Y1 = min(W, int(math.ceil((x1 + pad) / scale))), min(H, int(math.ceil((y1 + pad) / scale)))
        win = full[Y0:Y1, X0:X1] <= t
        ys, xs = np.nonzero(win)
        if len(xs) == 0:
            centres.append(((x0 + x1) / 2 / scale, (y0 + y1) / 2 / scale))
        else:
            centres.append((X0 + (xs.min() + xs.max() + 1) / 2, Y0 + (ys.min() + ys.max() + 1) / 2))
    return centres


def perspective_coeffs(dst, src):
    """PIL PERSPECTIVE coefficients mapping output points `dst` onto input points `src` (4 each)."""
    import numpy as np
    A, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    return [float(c) for c in np.linalg.solve(np.array(A, float), np.array(b, float))]


def straighten(gray, page: dict, dpi: float):
    """Warp a photograph onto the page raster at `dpi` using its registration marks."""
    from PIL import Image
    k = dpi / 72.0
    src = find_marks(gray)
    dst = [(x * k, (page["height"] - y) * k) for x, y in _corner_marks(page)]
    size = (round(page["width"] * k), round(page["height"] * k))
    warped = gray.transform(size, Image.PERSPECTIVE, perspective_coeffs(dst, src), Image.BICUBIC, fillcolor=255)
    return warped, src


def _cell_box_px(cell, page, k):
    return (cell["x"] * k, (page["height"] - cell["y"] - cell["h"]) * k,
            (cell["x"] + cell["w"]) * k, (page["height"] - cell["y"]) * k)


def _frame_presence(arr, page, k) -> list[bool]:
    """Whether each cell's printed frame is visible in a straightened page."""
    import numpy as np
    paper = float(np.percentile(arr, 75))
    res = []
    for c in page["cells"]:
        x0, y0, x1, y1 = (int(round(v)) for v in _cell_box_px(c, page, k))
        r = max(2, round(1.5 * k))
        edges = []
        for band in (arr[max(0, y0 - r):y0 + r + 1, x0 + r:x1 - r], arr[max(0, y1 - r):y1 + r + 1, x0 + r:x1 - r]):
            if band.size:
                edges.append(band.min(axis=0).mean())
        for band in (arr[y0 + r:y1 - r, max(0, x0 - r):x0 + r + 1], arr[y0 + r:y1 - r, max(0, x1 - r):x1 + r + 1]):
            if band.size:
                edges.append(band.min(axis=1).mean())
        res.append(bool(edges) and paper - float(np.mean(edges)) > max(8.0, 0.08 * paper))
    return res


def detect_page(arr, layout: dict, dpi: float) -> int:
    """Which page of the layout a straightened photograph shows (by which cell frames are printed)."""
    k = dpi / 72.0
    scores = []
    for page in layout["pages"]:
        pres = _frame_presence(arr, page, k)
        scores.append((sum(pres) / len(pres), len(pres), page["page"]))
    top = max(s[0] for s in scores)
    if top < 0.5:
        raise FillinError("the sheet's cell frames are not visible in the photograph (blurred, dark or not the sheet)")
    close = [s for s in scores if s[0] >= top - 0.03]
    return max(close, key=lambda s: (s[1], s[0]))[2]


# --------------------------------------------------------------------------- ink and outlines

def cell_ink(arr, cell, page, dpi, ink=0.6, min_area=None):
    """The cell's ink as a boolean array plus its placement (pixel origin and baseline row)."""
    import numpy as np
    k = dpi / 72.0
    inset = 1.4
    x0 = int(math.ceil((cell["x"] + inset) * k))
    x1 = int((cell["x"] + cell["w"] - inset) * k)
    y_top = int(math.ceil((page["height"] - (cell["label_y"] - 2.0)) * k))
    y_bot = int((page["height"] - (cell["y"] + inset)) * k)
    crop = arr[y_top:y_bot, x0:x1].astype(float)
    paper = float(np.percentile(crop, 90))
    if paper < 60:
        raise FillinError("the photograph is too dark to separate ink from paper")
    mask = crop < paper * ink
    return mask, x0, y_top, (page["height"] - cell["baseline"]) * k


def trace(mask) -> list[list[tuple[int, int]]]:
    """Pixel-edge outlines of a boolean array: closed loops of corner points (x right, y down).

    Outer boundaries run clockwise on screen, holes anticlockwise. Diagonally touching ink pixels
    are joined into one outline (at a saddle the walk turns left)."""
    import numpy as np
    m = np.pad(np.asarray(mask, bool), 1)
    h, w = m.shape
    out = {}
    def add(sx, sy, ex, ey):
        out.setdefault((sx, sy), []).append((ex, ey))
    ink = m[1:-1, 1:-1]
    for (dy, dx), edge in (((-1, 0), lambda c, r: (c, r, c + 1, r)),
                           ((0, 1), lambda c, r: (c + 1, r, c + 1, r + 1)),
                           ((1, 0), lambda c, r: (c + 1, r + 1, c, r + 1)),
                           ((0, -1), lambda c, r: (c, r + 1, c, r))):
        nb = m[1 + dy:h - 1 + dy, 1 + dx:w - 1 + dx]
        rs, cs = np.nonzero(ink & ~nb)
        for r, c in zip(rs.tolist(), cs.tolist()):
            add(*edge(c, r))
    loops = []
    while out:
        start = next(iter(out))
        loop, cur, heading = [], start, None
        while True:
            loop.append(cur)
            nexts = out[cur]
            nxt = nexts[0]
            if len(nexts) > 1 and heading is not None:
                left = (heading[1], -heading[0])
                nxt = next((p for p in nexts if (p[0] - cur[0], p[1] - cur[1]) == left), nexts[0])
            nexts.remove(nxt)
            if not nexts:
                del out[cur]
            heading = (nxt[0] - cur[0], nxt[1] - cur[1])
            cur = nxt
            if cur == start:
                break
        loops.append(_corners(loop))
    return loops


def _corners(loop):
    n = len(loop)
    keep = []
    for i in range(n):
        a, b, c = loop[i - 1], loop[i], loop[(i + 1) % n]
        if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]):
            keep.append(b)
    return keep or loop


def loop_area(loop) -> float:
    """Shoelace area in the loop's own axes (positive = anticlockwise with y up)."""
    s = 0.0
    for i in range(len(loop)):
        x0, y0 = loop[i - 1]
        x1, y1 = loop[i]
        s += x0 * y1 - x1 * y0
    return s / 2


def _rdp(points, eps):
    if len(points) < 3:
        return points
    (x0, y0), (x1, y1) = points[0], points[-1]
    dx, dy = x1 - x0, y1 - y0
    norm = math.hypot(dx, dy) or 1e-9
    best, idx = -1.0, 0
    for i in range(1, len(points) - 1):
        px, py = points[i]
        d = abs(dy * px - dx * py + x1 * y0 - y1 * x0) / norm if (dx or dy) else math.hypot(px - x0, py - y0)
        if d > best:
            best, idx = d, i
    if best <= eps:
        return [points[0], points[-1]]
    return _rdp(points[: idx + 1], eps)[:-1] + _rdp(points[idx:], eps)


def simplify(loop, eps=0.9):
    """Douglas-Peucker on a closed loop, split at its two most distant points."""
    if len(loop) <= 4:
        return list(loop)
    far = max(range(len(loop)), key=lambda i: (loop[i][0] - loop[0][0]) ** 2 + (loop[i][1] - loop[0][1]) ** 2)
    a = _rdp(loop[: far + 1], eps)
    b = _rdp(loop[far:] + [loop[0]], eps)
    pts = a[:-1] + b[:-1]
    return pts if len(pts) >= 3 else list(loop)


def _smooth_contour(points, sharp_deg=55.0):
    """(x, y, on_curve) points: sharp corners stay on the curve, the rest become quadratic controls."""
    n = len(points)
    res = []
    for i in range(n):
        a, b, c = points[i - 1], points[i], points[(i + 1) % n]
        v1 = (b[0] - a[0], b[1] - a[1])
        v2 = (c[0] - b[0], c[1] - b[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        if not l1 or not l2:
            continue
        cos = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))
        turn = math.degrees(math.acos(cos))
        res.append((b[0], b[1], turn >= sharp_deg))
    return res


def glyph_from_mask(mask, baseline_row, units_per_px, *, min_area_px, eps_px=0.9):
    """Trace a cell mask into a TrueType glyph. Returns (glyph, advance, info) or None when empty."""
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    loops = [lp for lp in trace(mask) if abs(loop_area(lp)) >= min_area_px]
    if not loops:
        return None
    xs = [p[0] for lp in loops for p in lp]
    left, right = min(xs), max(xs)
    ink_px = sum(loop_area(lp) for lp in loops)  # outlines positive, holes negative (y down)
    pen = TTGlyphPen(None)
    for lp in loops:
        pts = simplify(lp, eps_px)
        # to font units: x from the ink's left edge plus a side bearing, y up from the baseline.
        # Flipping y turns the trace's positive (y-down) outlines into negative-area loops, which is
        # TrueType's direction (outer contours clockwise), so the point order is kept.
        fpts = [(round((x - left) * units_per_px) + SIDE_BEARING, round((baseline_row - y) * units_per_px)) for x, y in pts]
        dedup = [p for i, p in enumerate(fpts) if p != fpts[i - 1]]
        if len(dedup) < 3:
            continue
        contour = _smooth_contour(dedup)
        if len(contour) < 3:
            continue
        ons = [i for i, p in enumerate(contour) if p[2]]
        if not ons:
            pen.qCurveTo(*[(p[0], p[1]) for p in contour], None)
            pen.closePath()
            continue
        start = ons[0]
        seq = contour[start:] + contour[:start]
        pen.moveTo(seq[0][:2])
        offs = []
        for p in seq[1:] + [seq[0]]:
            if p[2]:
                if offs:
                    pen.qCurveTo(*offs, p[:2])
                else:
                    pen.lineTo(p[:2])
                offs = []
            else:
                offs.append(p[:2])
        pen.closePath()
    glyph = pen.glyph()
    advance = round((right - left) * units_per_px) + 2 * SIDE_BEARING
    return glyph, advance, {"ink_px": int(abs(ink_px)), "contours": len(loops)}


# --------------------------------------------------------------------------- font

def _glyph_name(char, base_cmap):
    if base_cmap and ord(char) in base_cmap:
        return base_cmap[ord(char)]
    from fontTools import agl
    name = agl.UV2AGL.get(ord(char))
    return name or "uni%04X" % ord(char)


def _load_base(path):
    """Glyph order, cmap, TrueType glyphs, advances, GSUB/GDEF and vertical metrics of a base font."""
    from fontTools.ttLib import TTFont
    from fontTools.pens.cu2quPen import Cu2QuPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    font = TTFont(str(path))
    gs = font.getGlyphSet()
    order = font.getGlyphOrder()
    scale = UPM / font["head"].unitsPerEm
    glyphs, adv = {}, {}
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    for name in order:
        tt = TTGlyphPen(None)
        pen = Cu2QuPen(tt, max_err=1.0, reverse_direction="CFF " in font or "CFF2" in font)
        if scale != 1:
            from fontTools.pens.transformPen import TransformPen
            pen = TransformPen(pen, (scale, 0, 0, scale, 0, 0))
        # Composite glyphs are decomposed into outlines here: a component reference cannot be resolved
        # without the glyph set, and passed through the scale it would be scaled a second time.
        rec = DecomposingRecordingPen(gs)
        gs[name].draw(rec)
        rec.replay(pen)
        glyphs[name] = tt.glyph()
        adv[name] = round(gs[name].width * scale)
    os2 = font["OS/2"] if "OS/2" in font else None
    layout = {}
    # Substitution refers to glyphs by name, and names and order are kept, so GSUB (and the GDEF glyph
    # classes its lookup flags read) carry over at any scale; GDEF's ligature caret coordinates are
    # rescaled with the outlines. GPOS is not kept.
    for tag in ("GDEF", "GSUB"):
        if tag in font:
            font[tag].ensureDecompiled()
            layout[tag] = font[tag]
    if scale != 1 and "GDEF" in layout:
        _rescale_carets(layout["GDEF"].table, scale)
    return {
        "order": order, "cmap": dict(font.getBestCmap() or {}), "glyphs": glyphs, "advances": adv,
        "layout": layout,
        "xheight": round(os2.sxHeight * scale) if os2 is not None and getattr(os2, "sxHeight", 0) else None,
        "ascent": round(font["hhea"].ascent * scale), "descent": round(font["hhea"].descent * scale),
        "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
    }


def _rescale_carets(gdef, scale: float) -> None:
    """Scale GDEF ligature caret coordinates. A format-3 caret loses its device table (pixel-size
    adjustments do not survive a rescale) and becomes format 1, which is a coordinate alone."""
    carets = getattr(gdef, "LigCaretList", None)
    for lig in (carets.LigGlyph if carets else []):
        for cv in lig.CaretValue:
            if getattr(cv, "Coordinate", None) is not None:
                cv.Coordinate = round(cv.Coordinate * scale)
            if cv.Format == 3:
                cv.Format = 1
                if hasattr(cv, "DeviceTable"):
                    del cv.DeviceTable


def build_font(new_glyphs: dict, family: str, base=None, xheight=DEFAULT_XHEIGHT_UNITS):
    """A TrueType font from {char: (glyph, advance)}, over the base font's glyphs when given."""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    order = list(base["order"]) if base else [".notdef", "space"]
    cmap = dict(base["cmap"]) if base else {32: "space"}
    glyphs = dict(base["glyphs"]) if base else {}
    adv = dict(base["advances"]) if base else {}
    if not base:
        pen = TTGlyphPen(None)
        # a box with a counter: outer clockwise, inner anticlockwise (y up)
        for pts in ([(50, 0), (50, 700), (450, 700), (450, 0)], [(100, 50), (400, 50), (400, 650), (100, 650)]):
            pen.moveTo(pts[0])
            for p in pts[1:]:
                pen.lineTo(p)
            pen.closePath()
        glyphs[".notdef"], adv[".notdef"] = pen.glyph(), 500
        glyphs["space"], adv["space"] = TTGlyphPen(None).glyph(), 300
    names = {}
    for char, (glyph, advance) in new_glyphs.items():
        name = _glyph_name(char, base["cmap"] if base else None)
        if name not in glyphs:
            order.append(name)
        glyphs[name], adv[name] = glyph, advance
        cmap[ord(char)] = name
        names[char] = name
    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    glyf = fb.font["glyf"]
    metrics = {}
    for name in order:
        g = glyf[name]
        g.recalcBounds(glyf)
        metrics[name] = (adv[name], getattr(g, "xMin", 0) if g.numberOfContours else 0)
    fb.setupHorizontalMetrics(metrics)
    ymax = max((getattr(glyf[n], "yMax", 0) for n in order if glyf[n].numberOfContours), default=750)
    ymin = min((getattr(glyf[n], "yMin", 0) for n in order if glyf[n].numberOfContours), default=-250)
    ascent = max(base["ascent"] if base else 750, ymax)
    descent = min(base["descent"] if base else -250, ymin)
    fb.setupHorizontalHeader(ascent=ascent, descent=descent)
    ps = re.sub(r"[^A-Za-z0-9-]", "", family) or "FillinTest"
    fb.setupNameTable({"familyName": family, "styleName": "Regular", "psName": ps + "-Regular",
                       "uniqueFontIdentifier": ps + "-Regular;fillin-test", "version": "Version 0.001"})
    fb.setupOS2(sTypoAscender=ascent, sTypoDescender=descent, sTypoLineGap=0, usWinAscent=ascent,
                usWinDescent=-descent, sxHeight=xheight, fsType=0x0002)
    fb.setupPost()
    fb.setupMaxp()
    if base:
        for tag, table in base["layout"].items():
            fb.font[tag] = table
    return fb.font, names


# --------------------------------------------------------------------------- ingest

def _check_out_dir(out: Path):
    out = Path(out)
    if out.exists():
        raise FillinError(f"output directory already exists: {out.name}")
    parts = {p.lower() for p in out.resolve().parts}
    if parts & FORBIDDEN_OUTPUT_PARTS:
        raise FillinError("output directory may not lie under site/, studio/, release/, releases/, dist/ or public/")


def _parse_picks(picks, layout):
    res = {}
    for item in picks or []:
        if "=" not in item:
            raise FillinError(f"--pick takes CHAR=N, got {item!r}")
        char, n = item.rsplit("=", 1)
        if char not in layout["samples"]:
            raise FillinError(f"--pick: {char!r} is not on the sheet")
        if not n.isdigit() or not 1 <= int(n) <= layout["samples"][char]:
            raise FillinError(f"--pick: {char!r} has samples 1 to {layout['samples'][char]}")
        res[char] = int(n)
    return res


def _open_photo(path):
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        im = Image.open(path)
        im.load()
    except Exception as e:  # noqa: BLE001 - Pillow raises several types
        raise FillinError(f"cannot read photograph {Path(path).name}: {e}") from None
    return ImageOps.exif_transpose(im).convert("L")


def ingest(photos, out, *, sheet=DEFAULT_SHEET, base=None, picks=None, family=DEFAULT_FAMILY,
           dpi=300.0, ink=0.6) -> dict:
    """Read photographs of the filled sheet into a test font in `out`. Returns the manifest."""
    import numpy as np
    out = Path(out)
    _check_out_dir(out)
    if not photos:
        raise FillinError("give at least one --photo")
    if not 0.2 <= ink <= 0.95:
        raise FillinError("--ink must lie between 0.2 and 0.95")
    layout = read_layout(sheet)
    picks = _parse_picks(picks, layout)
    base_font = _load_base(base) if base else None
    xheight = (base_font or {}).get("xheight") or DEFAULT_XHEIGHT_UNITS
    k = dpi / 72.0
    pages_by_no = {p["page"]: p for p in layout["pages"]}
    seen_pages, photo_records, cells, crops = {}, [], [], {}
    for photo in photos:
        data = Path(photo).read_bytes()
        gray = _open_photo(photo)
        provisional = layout["pages"][0]
        warped, marks = straighten(gray, provisional, dpi)
        arr = np.asarray(warped, dtype=np.uint8)
        page_no = detect_page(arr, layout, dpi)
        page = pages_by_no[page_no]
        if page is not provisional and (page["width"], page["height"], _corner_marks(page)) != (
                provisional["width"], provisional["height"], _corner_marks(provisional)):
            warped, marks = straighten(gray, page, dpi)
            arr = np.asarray(warped, dtype=np.uint8)
        sha = hashlib.sha256(data).hexdigest()
        if page_no in seen_pages:
            raise FillinError(f"two photographs show page {page_no}; give one photograph per page")
        seen_pages[page_no] = sha
        photo_records.append({"sha256": sha, "page": page_no, "size": list(gray.size),
                              "marks_px": [[round(x, 1), round(y, 1)] for x, y in marks]})
        xh_px = (page["cells"][0]["xheight"] - page["cells"][0]["baseline"]) * k
        units_per_px = xheight / xh_px
        min_area = max(6.0, (0.004 * xh_px * xh_px))
        for cell in page["cells"]:
            mask, x0, y0, baseline_abs = cell_ink(arr, cell, page, dpi, ink)
            made = glyph_from_mask(mask, baseline_abs - y0, units_per_px, min_area_px=min_area)
            touches = bool(mask[0, :].any() or mask[-1, :].any() or mask[:, 0].any() or mask[:, -1].any())
            rec = {"char": cell["char"], "sample": cell["sample"], "page": page_no,
                   "status": "filled" if made else "empty"}
            if made:
                rec.update(made[2])
                rec["touches_edge"] = touches
                crops[(cell["char"], cell["sample"])] = (warped.crop((x0, y0, x0 + mask.shape[1], y0 + mask.shape[0])), made)
            cells.append(rec)
    chosen, glyph_recs = {}, []
    for char in layout["characters"]:
        avail = sorted(s for (c, s) in crops if c == char)
        if char in picks:
            if picks[char] not in avail:
                raise FillinError(f"--pick {char}={picks[char]}: that sample is empty or its page was not photographed")
            n, basis = picks[char], "author --pick"
        elif avail:
            n, basis = avail[0], "first-filled (not an author choice)"
        else:
            continue
        glyph, advance, _info = crops[(char, n)][1]
        chosen[char] = (glyph, advance)
        glyph_recs.append({"char": char, "sample": n, "basis": basis, "advance": advance,
                           "replaces_base": bool(base_font and ord(char) in base_font["cmap"])})
    if not chosen:
        raise FillinError("no filled cell was found in the photographs")
    font, names = build_font(chosen, family, base_font, xheight)
    out.mkdir(parents=True)
    ps = font["name"].getDebugName(6) or "FillinTest-Regular"
    font_path = out / f"{ps}.ttf"
    font.save(str(font_path))
    for rec in glyph_recs:
        g = font["glyf"][names[rec["char"]]]
        rec["glyph"] = names[rec["char"]]
        rec["bbox"] = [g.xMin, g.yMin, g.xMax, g.yMax] if g.numberOfContours else None
    missing = [c for c in layout["characters"] if c not in chosen]
    manifest = {
        "tool": "tools/fillin_font.py", "tool_version": TOOL_VERSION, "issue": 15,
        "status": "test font, private; not an author-approved font and not for publication",
        "sheet": {"sha256": layout["sheet_sha256"], "pages": len(layout["pages"])},
        "base": {"sha256": base_font["sha256"], "glyphs": len(base_font["order"]),
                 "kept_tables": sorted(base_font["layout"])} if base_font else None,
        "family": family, "font_file": font_path.name,
        "font_sha256": hashlib.sha256(font_path.read_bytes()).hexdigest(),
        "units_per_em": UPM, "xheight_units": xheight, "dpi": dpi, "ink_threshold": ink,
        "photos": photo_records, "pages_missing": sorted(set(pages_by_no) - set(seen_pages)),
        "glyphs": glyph_recs, "characters_without_sample": missing, "cells": cells,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    _proof(out / "proof.png", layout, crops, chosen, font_path, glyph_recs)
    return manifest


def _proof(path, layout, crops, chosen, font_path, glyph_recs):
    """One row per character: every filled sample (the used one framed), then the new glyph."""
    from PIL import Image, ImageDraw, ImageFont
    used = {r["char"]: r["sample"] for r in glyph_recs}
    chars = [c for c in layout["characters"] if any(cc == c for cc, _ in crops)]
    cw, ch, pad = 120, 170, 10
    cols = max(layout["samples"].values()) + 1
    im = Image.new("L", (pad + cols * (cw + pad), pad + max(1, len(chars)) * (ch + pad)), 255)
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(str(font_path), 110)
    for row, char in enumerate(chars):
        y = pad + row * (ch + pad)
        for s in range(1, layout["samples"][char] + 1):
            x = pad + (s - 1) * (cw + pad)
            d.rectangle([x, y, x + cw, y + ch], outline=200)
            if (char, s) in crops:
                crop = crops[(char, s)][0].copy()
                crop.thumbnail((cw - 6, ch - 6))
                im.paste(crop, (x + 3, y + 3))
                if used.get(char) == s:
                    d.rectangle([x - 2, y - 2, x + cw + 2, y + ch + 2], outline=0, width=3)
        x = pad + (cols - 1) * (cw + pad)
        d.rectangle([x, y, x + cw, y + ch], outline=200)
        if char in chosen:
            d.text((x + 8, y + 20), char, fill=0, font=font)
    im.save(path, optimize=True)


# --------------------------------------------------------------------------- CLI

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("layout", help="print the sheet's cell layout as JSON")
    a.add_argument("--sheet", default=str(DEFAULT_SHEET))
    b = sub.add_parser("blank", help="render one blank page of the sheet to PNG")
    b.add_argument("out")
    b.add_argument("--sheet", default=str(DEFAULT_SHEET))
    b.add_argument("--page", type=int, default=1)
    b.add_argument("--dpi", type=float, default=150)
    i = sub.add_parser("ingest", help="read photographs of the filled sheet into a test font")
    i.add_argument("--photo", action="append", required=True, help="one photograph per sheet page")
    i.add_argument("--out", required=True)
    i.add_argument("--sheet", default=str(DEFAULT_SHEET))
    i.add_argument("--base", help="font whose glyphs are carried over (read only)")
    i.add_argument("--pick", action="append", default=[], metavar="CHAR=N")
    i.add_argument("--family", default=DEFAULT_FAMILY)
    i.add_argument("--dpi", type=float, default=300.0)
    i.add_argument("--ink", type=float, default=0.6, help="ink is darker than this fraction of the paper (default 0.6)")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "layout":
            print(json.dumps(read_layout(Path(args.sheet)), indent=1, ensure_ascii=False))
        elif args.cmd == "blank":
            layout = read_layout(Path(args.sheet))
            pages = {p["page"]: p for p in layout["pages"]}
            if args.page not in pages:
                raise FillinError(f"the sheet has pages {sorted(pages)}")
            render_blank(pages[args.page], args.dpi).save(args.out)
            print(args.out)
        else:
            m = ingest(args.photo, args.out, sheet=Path(args.sheet), base=args.base, picks=args.pick,
                       family=args.family, dpi=args.dpi, ink=args.ink)
            filled = sum(1 for c in m["cells"] if c["status"] == "filled")
            print(f"{m['font_file']}: {len(m['glyphs'])} glyphs from {filled} filled cells "
                  f"(pages {[p['page'] for p in m['photos']]}); characters without a sample: "
                  f"{''.join(m['characters_without_sample']) or 'none'}")
            for g in m["glyphs"]:
                if not g["basis"].startswith("author"):
                    print(f"  {g['char']}: sample {g['sample']} used by default; choose with --pick {g['char']}=N")
                    break
    except FillinError as e:
        print(f"fillin_font: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
