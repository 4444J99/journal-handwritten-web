#!/usr/bin/env python3
"""Sharpness OPTION samples for one notebook page (journal-handwritten-web #226, #207 open decision 10).

The author's open decision 10 (#207): "Sharpness approach: never above true size, trace ink to
outlines, or enlarge only for deliberately blurred backdrops", and "High quality, no pixelation".
The author wants options shown before anything is fixed. This tool renders the three approaches
side by side, for the same subjects, at Instagram's square size and at reader size, and writes one
page (index.html) that shows them with their pixel dimensions. Nothing is marked chosen; the page
carries measurements only.

    python3 tools/sharpness_options.py diary1 --out OUTSIDE_REPO/sharpness/vf-0001 [--source SCAN]

Approaches (every sample is the treatment-9 frame: the subject's own inverted, dimmed, blurred
backdrop, the subject on top with the red offset shadow):
    a  true    the subject and its backdrop are each scaled to fit their box but never above 1.0
               (the page's true size: 1390 px wide for diary1)
    b  traced  the ink is traced to vector outlines (method below); the outline is drawn at the
               scale that fits the box, with no upper bound, on the page's measured paper colour;
               the backdrop is the same drawing, scaled to cover the frame
    c  backdrop the subject is at most true size (as a); only the blurred backdrop is enlarged,
               to whatever scale covers the frame

Frames:
    square  1080 x 1080, subject box 900 x 900 (the facsimile slide: tools/facsimile_post.py)
    reader  1135 x 1600, subject box 1135 x 1600 (the reader's full page tier, site/img/p)
Subjects: the page; stanza 1 and line 1, cut from the page's recorded line geometry with padding.

Tracing method (deterministic; Pillow and NumPy only):
    1. luminance below the whole page's Otsu threshold is ink (175 on diary1; the facsimile
       tools' fixed 120 leaves the centres of pale strokes open);
    2. marching squares on that mask at the 0.5 level, pixel centres as samples; in the two
       saddle cases ink is joined across the diagonal (8-connected ink);
    3. the closed contours are simplified with Douglas-Peucker at 0.5 px; contours enclosing
       less than 3 square pixels are dropped (specks and pinholes);
    4. each contour becomes a closed quadratic B-spline: its simplified points are the control
       points and the curve passes through the midpoints of its edges;
    5. the SVG is one path filled even-odd, in source-pixel coordinates; the PNG samples flatten
       every curve to segments of at most 1 px at the drawn scale, fill each contour into a
       4x supersampled mask, combine them even-odd (XOR) and average down 4x4;
    6. paper and ink colours are the per-channel medians of the non-ink and ink pixels.

Output (outside the repository; rendered media is never committed):
    index.html                   the comparison sheet with pixel dimensions
    <a|b|c>/<frame>-<subject>.png  every sample, PNG (lossless, so compression adds nothing)
    trace/<subject>.svg          the vector outline of each subject
    manifest.json                every sample's measurements; sha256 of every file and input

Deterministic: the same inputs give byte-identical files. Exit codes: 0 written, 64 refused.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import sys
from pathlib import Path

import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402

TOOL_VERSION = "sharpness-options/1"
APPROACHES = {
    "a": "true size: subject and backdrop never above 1.0",
    "b": "traced: ink as vector outlines, drawn at the fitting scale",
    "c": "backdrop only: subject at most 1.0, blurred backdrop enlarged to cover",
}
FRAMES = {
    # name: (frame width, frame height, subject box width, subject box height)
    "square": (fp.W, fp.H, fp.W - 2 * fp.MARGIN, fp.H - 2 * fp.MARGIN),
    "reader": (1135, 1600, 1135, 1600),
}
LINE_PAD = (0.030, 0.020)       # the kit's render_line padding (docs/verification/jhw39)
STANZA_PAD = (0.025, 0.018)     # the kit's render_detail padding
SIMPLIFY = 0.5                  # Douglas-Peucker tolerance, source px
MIN_AREA = 3.0                  # contours enclosing less are dropped, square source px
SUPERSAMPLE = 4
FLATTEN_PX = 1.0                # longest flattened segment at the drawn scale
PNG = dict(optimize=False, compress_level=6)


class Refused(Exception):
    pass


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ sources and subjects

def default_source(page_id: str, root: Path = ROOT) -> Path:
    """The preserved full-resolution page crop when one exists, else the reader's full tier."""
    kept = root / "production" / "assets" / f"{page_id}.jpg"
    return kept if kept.exists() else root / "site" / "img" / "p" / f"{page_id}.jpg"


def load_source(inp: fp.Inputs, page_id: str, source: Path) -> Image.Image:
    """The scan the samples are cut from. The line geometry is in page fractions measured on the
    reader's tier, so a different file must show the same framing (same aspect within 0.5%)."""
    if page_id not in inp.pages:
        raise Refused(f"unknown page {page_id}")
    if not source.exists():
        raise Refused(f"no scan at {source.name}")
    with Image.open(source) as im:
        img = im.convert("RGB")
    tier = inp.scan_path(page_id)
    if tier.exists():
        with Image.open(tier) as t:
            a, b = img.width / img.height, t.width / t.height
        if abs(a - b) / b > 0.005:
            raise Refused(f"{source.name} is not framed like the reader's scan; line geometry would not apply")
    return img


def subject_boxes(inp: fp.Inputs, page_id: str, size: tuple[int, int]) -> dict:
    """{name: pixel box} for the page, stanza 1 and line 1 (labels are positions, never text)."""
    w, h = size
    out = {"page": (0, 0, w, h)}
    blocks = fp.page_blocks(inp, page_id)
    boxes = [[(ln.get("geometry") or {}).get("studioBox") for ln in ls] for ls in blocks]
    boxes = [[b for b in bs if b] for bs in boxes]
    boxes = [bs for bs in boxes if bs]
    if not boxes:
        return out

    def px(b, pad):
        x1, y1, x2, y2 = b
        return (max(0, int(math.floor((x1 - pad[0]) * w))), max(0, int(math.floor((y1 - pad[1]) * h))),
                min(w, int(math.ceil((x2 + pad[0]) * w))), min(h, int(math.ceil((y2 + pad[1]) * h))))

    s = boxes[0]
    union = (min(b[0] for b in s), min(b[1] for b in s), max(b[2] for b in s), max(b[3] for b in s))
    out["stanza1"] = px(union, STANZA_PAD)
    out["line1"] = px(s[0], LINE_PAD)
    return out


# ------------------------------------------------------------------ size rules

def fit_scale(size: tuple[int, int], box: tuple[int, int]) -> float:
    return min(box[0] / size[0], box[1] / size[1])


def cover_scale(size: tuple[int, int], frame: tuple[int, int]) -> float:
    return max(frame[0] / size[0], frame[1] / size[1])


def scaled(size: tuple[int, int], s: float) -> tuple[int, int]:
    return (max(1, round(size[0] * s)), max(1, round(size[1] * s)))


def resize(img: Image.Image, s: float) -> Image.Image:
    return img.copy() if s == 1.0 else img.resize(scaled(img.size, s), Image.LANCZOS)


def blurred_backdrop(art: Image.Image, frame: tuple[int, int], cap: bool) -> tuple[Image.Image, float]:
    """Treatment 9's backdrop (inverted, dimmed, blurred), scaled to cover the frame; with cap the
    scale never exceeds 1.0 and a smaller result sits centred on black (as fp.backdrop)."""
    s = cover_scale(art.size, frame)
    if cap:
        s = min(1.0, s)
    im = resize(art, s)
    x, y = max(0, (im.width - frame[0]) // 2), max(0, (im.height - frame[1]) // 2)
    im = im.crop((x, y, x + min(frame[0], im.width), y + min(frame[1], im.height)))
    canvas = Image.new("RGB", frame, (255, 255, 255))
    canvas.paste(im, ((frame[0] - im.width) // 2, (frame[1] - im.height) // 2))
    dark = ImageEnhance.Brightness(ImageOps.invert(canvas)).enhance(fp.BACKDROP_DIM)
    return dark.filter(ImageFilter.GaussianBlur(fp.BACKDROP_BLUR)), s


# ------------------------------------------------------------------ tracing

def otsu(img: Image.Image) -> int:
    """Otsu's threshold of the luminance histogram: luminance below it is ink."""
    h = np.bincount(np.asarray(img.convert("L")).ravel(), minlength=256).astype(np.float64)
    p = h / h.sum()
    w = np.cumsum(p)
    mu = np.cumsum(p * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mu[-1] * w - mu) ** 2 / (w * (1.0 - w))
    between = np.nan_to_num(between, nan=0.0, posinf=0.0)
    return int(np.argmax(between)) + 1


def ink_mask(img: Image.Image, threshold: int) -> np.ndarray:
    return np.asarray(img.convert("L")) < threshold


def marching_squares(mask: np.ndarray) -> list[np.ndarray]:
    """Closed contours of a boolean mask at the 0.5 level, in pixel coordinates (pixel centres at
    +0.5). Saddles join ink diagonally. Each contour is an (n, 2) float array of x, y."""
    m = np.pad(mask.astype(np.uint8), 1)
    tl, tr, bl, br = m[:-1, :-1], m[:-1, 1:], m[1:, :-1], m[1:, 1:]
    ci, cj = np.nonzero((tl != tr) | (tr != br) | (bl != br) | (tl != bl))
    TL, TR, BL, BR = tl[ci, cj], tr[ci, cj], bl[ci, cj], br[ci, cj]
    stride = 2 * m.shape[1] + 4

    # edge midpoints in doubled coordinates (+2 so every key is non-negative); see module docstring
    def key(x2, y2):
        return (y2 + 2) * stride + (x2 + 2)

    T = key(2 * cj, 2 * ci - 1)
    B = key(2 * cj, 2 * ci + 1)
    L = key(2 * cj - 1, 2 * ci)
    R = key(2 * cj + 1, 2 * ci)
    saddle_a = (TL == BR) & (TR == BL) & (TL != TR)
    pairs = []
    # saddles: join the two ink corners, so each non-ink corner is cut off alone
    tl_ink = saddle_a & (TL == 1)        # ink on tl and br: cut off tr (T-R) and bl (B-L)
    tr_ink = saddle_a & (TR == 1)        # ink on tr and bl: cut off tl (T-L) and br (R-B)
    pairs += [(T[tl_ink], R[tl_ink]), (B[tl_ink], L[tl_ink]), (T[tr_ink], L[tr_ink]), (R[tr_ink], B[tr_ink])]
    plain = ~saddle_a
    cross = np.stack([TL != TR, TR != BR, BL != BR, TL != BL])[:, plain]
    keys = np.stack([T[plain], R[plain], B[plain], L[plain]])
    first = np.argmax(cross, axis=0)
    second = 3 - np.argmax(cross[::-1], axis=0)
    idx = np.arange(cross.shape[1])
    pairs.append((keys[first, idx], keys[second, idx]))
    a = np.concatenate([p[0] for p in pairs])
    b = np.concatenate([p[1] for p in pairs])
    order = np.lexsort((b, a))
    a, b = a[order], b[order]

    nbr: dict[int, list] = {}
    for u, v in zip(a.tolist(), b.tolist()):
        nbr.setdefault(u, []).append(v)
        nbr.setdefault(v, []).append(u)
    seen = set()
    loops = []
    for start in sorted(nbr):
        if start in seen:
            continue
        loop = [start]
        seen.add(start)
        prev, cur = start, nbr[start][0]
        while cur != start:
            loop.append(cur)
            seen.add(cur)
            n0, n1 = nbr[cur]
            prev, cur = cur, (n1 if n0 == prev else n0)
        k = np.array(loop, dtype=np.int64)
        x2, y2 = k % stride - 2, k // stride - 2
        # doubled coordinates of the padded grid -> source pixels (pixel centres at +0.5)
        loops.append(np.stack([x2 / 2.0, y2 / 2.0], axis=1))
    return loops


def area(poly: np.ndarray) -> float:
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def _dp(pts: np.ndarray, tol: float) -> np.ndarray:
    keep = np.zeros(len(pts), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        p, q = pts[i], pts[j]
        seg = pts[i + 1:j] - p
        d = q - p
        n = math.hypot(d[0], d[1])
        dist = np.abs(seg[:, 0] * d[1] - seg[:, 1] * d[0]) / n if n else np.hypot(seg[:, 0], seg[:, 1])
        k = int(np.argmax(dist))
        if dist[k] > tol:
            keep[i + 1 + k] = True
            stack += [(i, i + 1 + k), (i + 1 + k, j)]
    return pts[keep]


def simplify(poly: np.ndarray, tol: float = SIMPLIFY) -> np.ndarray:
    """Douglas-Peucker on a closed contour: split at the point farthest from the first."""
    if len(poly) < 5:
        return poly
    far = int(np.argmax(np.hypot(*(poly - poly[0]).T)))
    a = _dp(np.vstack([poly[:far + 1]]), tol)
    b = _dp(np.vstack([poly[far:], poly[:1]]), tol)
    out = np.vstack([a, b[1:-1]])
    return out if len(out) >= 3 else poly


def trace(img: Image.Image, threshold: int) -> dict:
    mask = ink_mask(img, threshold)
    raw = marching_squares(mask)
    contours = [simplify(c) for c in raw if abs(area(c)) >= MIN_AREA]
    g = np.asarray(img)
    ink_px, paper_px = g[mask], g[~mask]
    ink = tuple(int(v) for v in np.median(ink_px, axis=0)) if len(ink_px) else (0, 0, 0)
    paper = tuple(int(v) for v in np.median(paper_px, axis=0)) if len(paper_px) else (255, 255, 255)
    return {"size": img.size, "contours": contours, "raw_contours": len(raw), "ink": ink, "paper": paper,
            "mask": mask, "threshold": threshold}


def _mid(a, b):
    return (a + b) / 2.0


def svg(tr: dict) -> str:
    w, h = tr["size"]
    parts = []
    for c in tr["contours"]:
        n = len(c)
        m0 = _mid(c[-1], c[0])
        seg = ["M%.2f %.2f" % (m0[0], m0[1])]
        for i in range(n):
            p, m = c[i], _mid(c[i], c[(i + 1) % n])
            seg.append("Q%.2f %.2f %.2f %.2f" % (p[0], p[1], m[0], m[1]))
        parts.append("".join(seg) + "Z")
    ink = "#%02x%02x%02x" % tr["ink"]
    paper = "#%02x%02x%02x" % tr["paper"]
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d">'
            '<rect width="100%%" height="100%%" fill="%s"/>'
            '<path fill="%s" fill-rule="evenodd" d="%s"/></svg>\n' % (w, h, w, h, paper, ink, "".join(parts)))


def flatten(c: np.ndarray, s: float) -> list[tuple[float, float]]:
    """The closed quadratic B-spline of control points c, as a polygon at scale s."""
    n = len(c)
    out = []
    for i in range(n):
        p0, p1, p2 = _mid(c[i - 1], c[i]), c[i], _mid(c[i], c[(i + 1) % n])
        length = (math.hypot(*(p1 - p0)) + math.hypot(*(p2 - p1))) * s
        k = max(1, int(math.ceil(length / FLATTEN_PX)))
        t = np.arange(k) / k
        pts = ((1 - t) ** 2)[:, None] * p0 + (2 * (1 - t) * t)[:, None] * p1 + (t ** 2)[:, None] * p2
        out.extend(map(tuple, (pts * s).tolist()))
    return out


def raster(tr: dict, s: float) -> Image.Image:
    """The traced outline drawn at scale s: paper colour, ink filled even-odd, 4x4 supersampled."""
    size = scaled(tr["size"], s)
    ss = SUPERSAMPLE
    acc = np.zeros((size[1] * ss, size[0] * ss), dtype=bool)
    for c in tr["contours"]:
        pts = np.array(flatten(c, s * ss))
        x0, y0 = np.floor(pts.min(axis=0)).astype(int)
        x1, y1 = np.ceil(pts.max(axis=0)).astype(int) + 1
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(acc.shape[1], x1), min(acc.shape[0], y1)
        if x1 <= x0 or y1 <= y0:
            continue
        m = Image.new("1", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(m).polygon([(px - x0, py - y0) for px, py in pts.tolist()], fill=1)
        acc[y0:y1, x0:x1] ^= np.asarray(m, dtype=bool)
    cover = acc.reshape(size[1], ss, size[0], ss).mean(axis=(1, 3))[..., None]
    ink, paper = np.array(tr["ink"], float), np.array(tr["paper"], float)
    rgb = paper * (1 - cover) + ink * cover
    return Image.fromarray(np.rint(rgb).astype(np.uint8), "RGB")


def agreement(tr: dict) -> float:
    """Ink overlap (intersection over union) of the outline drawn at 1.0 with the source mask."""
    drawn = np.asarray(raster(tr, 1.0).convert("L")) < (int(np.mean(tr["ink"])) + int(np.mean(tr["paper"]))) / 2
    m = tr["mask"]
    union = int((drawn | m).sum())
    return round(int((drawn & m).sum()) / union, 4) if union else 1.0


# ------------------------------------------------------------------ samples

def compose(frame: tuple[int, int], bg: Image.Image, fg: Image.Image) -> Image.Image:
    """fg centred on bg with treatment 9's red offset shadow (fp.framed)."""
    return fp.framed(bg.copy(), fg, fp.RED)


def sample(approach: str, art: Image.Image, tr: dict, frame_name: str) -> tuple[Image.Image, dict]:
    fw, fh, bw, bh = FRAMES[frame_name]
    fit = fit_scale(art.size, (bw, bh))
    if approach == "a":
        s = min(1.0, fit)
        fg = resize(art, s)
        bg, bs = blurred_backdrop(art, (fw, fh), cap=True)
    elif approach == "b":
        s = fit
        fg = raster(tr, s)
        # the backdrop is the same outline drawn at the covering scale (the blur hides nothing extra)
        bs = cover_scale(art.size, (fw, fh))
        bg, _ = blurred_backdrop(raster(tr, bs), (fw, fh), cap=True)
    elif approach == "c":
        s = min(1.0, fit)
        fg = resize(art, s)
        bg, bs = blurred_backdrop(art, (fw, fh), cap=False)
    else:
        raise Refused(f"unknown approach {approach}")
    out = compose((fw, fh), bg, fg)
    return out, {
        "frame": [fw, fh], "box": [bw, bh], "source": list(art.size), "fit_scale": round(fit, 4),
        "subject": list(fg.size), "subject_scale": round(s, 4), "backdrop_scale": round(bs, 4),
        "vector": approach == "b",
        "subject_raster_enlarged": s > 1.0 and approach != "b",
        "backdrop_raster_enlarged": bs > 1.0 and approach != "b",
    }


def no_poem_text(inp: fp.Inputs, page_id: str, texts: dict) -> None:
    """Refuse when any emitted text file carries a line of the poem (eight characters or more)."""
    lines = [fp.line_text(inp, ln)[0] for ls in fp.page_blocks(inp, page_id) for ln in ls]
    for name, body in texts.items():
        low = body.lower()
        for line in lines:
            t = " ".join(line.lower().split())
            if len(t) >= 8 and t in low:
                raise Refused(f"{name} would carry a line of the poem; nothing written")


def sheet_html(vf: str, page_id: str, source: dict, rows: list, traces: dict) -> str:
    e = html.escape
    out = [
        "<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(vf)} sharpness</title>",
        "<style>:root{--bg:#fff;--fg:#111;--line:#ccc}"
        "@media (prefers-color-scheme:dark){:root{--bg:#111;--fg:#eee;--line:#444}}"
        "body{font:14px/1.45 ui-monospace,Menlo,monospace;margin:16px;overflow-wrap:anywhere;background:var(--bg);color:var(--fg)}"
        "table{border-collapse:collapse;margin:8px 0 24px}td,th{border:1px solid var(--line);padding:6px;"
        "vertical-align:top;text-align:left}.wrap{overflow-x:auto}img{display:block;width:300px;height:auto}"
        "p{max-width:100%}.px{width:300px;height:220px;background-repeat:no-repeat;background-position:center;"
        "image-rendering:pixelated;margin-top:6px}</style>",
        "</head><body>",
        f"<h1>{e(vf)} · sharpness</h1>",
        f"<p>Page {e(page_id)}. Source {e(source['file'])}, {source['size'][0]} x {source['size'][1]} px. "
        f"Trace: luminance below {source['threshold']} is ink. "
        f"Rendered by tools/sharpness_options.py ({TOOL_VERSION}).</p>",
        '<div class="wrap"><table><tr><th>approach</th><th>rule</th></tr>',
    ]
    for k, v in APPROACHES.items():
        out.append(f"<tr><td>{k}</td><td>{e(v)}</td></tr>")
    out.append("</table></div>")
    out.append('<div class="wrap"><table><tr><th>trace</th><th>source px</th><th>contours</th><th>points</th>'
               "<th>dropped</th><th>ink agreement at 1.0</th><th>svg bytes</th></tr>")
    for name, t in traces.items():
        out.append(f"<tr><td><a href=\"trace/{name}.svg\">{name}</a></td><td>{t['source'][0]} x {t['source'][1]}</td>"
                   f"<td>{t['contours']}</td><td>{t['points']}</td><td>{t['dropped']}</td>"
                   f"<td>{t['agreement']}</td><td>{t['svg_bytes']}</td></tr>")
    out.append("</table></div>")
    out.append("<p>Each cell: the sample scaled to 300 px wide (open it for full size), then its centre at "
               "one image pixel per CSS pixel.</p>")
    out.append('<div class="wrap"><table><tr><th>frame · subject</th>'
               + "".join(f"<th>{k}</th>" for k in APPROACHES) + "</tr>")
    for frame_name, subj, cells in rows:
        out.append(f"<tr><td>{frame_name}<br>{subj}</td>")
        for k in APPROACHES:
            path, m = cells[k]
            dims = (f"frame {m['frame'][0]} x {m['frame'][1]}<br>subject {m['subject'][0]} x {m['subject'][1]} "
                    f"from {m['source'][0]} x {m['source'][1]}<br>subject scale {m['subject_scale']:.4f}"
                    f"{' (vector)' if m['vector'] else ''}<br>backdrop scale {m['backdrop_scale']:.4f}")
            out.append(f'<td><a href="{e(path)}"><img src="{e(path)}" alt="{k} {frame_name} {subj}" '
                       f'width="{m["frame"][0]}" height="{m["frame"][1]}"></a>'
                       f'<div class="px" style="background-image:url({e(path)})"></div>{dims}</td>')
        out.append("</tr>")
    out.append("</table></div></body></html>\n")
    return "\n".join(out)


def build(inp: fp.Inputs, page_id: str, out_dir: Path, source: Path | None = None) -> dict:
    source = Path(source) if source else default_source(page_id, inp.root)
    img = load_source(inp, page_id, source)
    src_bytes = source.read_bytes()
    vf = inp.vf(page_id)
    boxes = subject_boxes(inp, page_id, img.size)
    threshold = otsu(img)
    files: dict[str, bytes] = {}
    samples, traces, rows = [], {}, []
    for subj, box in boxes.items():
        art = img.crop(box)
        tr = trace(art, threshold)
        doc = svg(tr)
        files[f"trace/{subj}.svg"] = doc.encode()
        traces[subj] = {"source": list(art.size), "box": list(box), "contours": len(tr["contours"]),
                        "points": int(sum(len(c) for c in tr["contours"])),
                        "dropped": tr["raw_contours"] - len(tr["contours"]), "agreement": agreement(tr),
                        "svg_bytes": len(doc.encode()), "ink": list(tr["ink"]), "paper": list(tr["paper"])}
        for frame_name in FRAMES:
            cells = {}
            for k in APPROACHES:
                im, m = sample(k, art, tr, frame_name)
                path = f"{k}/{frame_name}-{subj}.png"
                buf = _png(im)
                files[path] = buf
                cells[k] = (path, m)
                samples.append({"file": path, "approach": k, "frame": frame_name, "subject": subj, **m})
            rows.append((frame_name, subj, cells))
    src = {"file": str(source.relative_to(inp.root)) if source.is_relative_to(inp.root) else source.name,
           "size": list(img.size), "sha256": sha256_bytes(src_bytes), "threshold": threshold}
    sheet = sheet_html(vf, page_id, src, rows, traces)
    manifest = {
        "tool": TOOL_VERSION, "page": page_id, "vf": vf, "source": src,
        "geometry": {"canonical_sha256": sha256_bytes(inp.canon_path.read_bytes())},
        "settings": {"trace_threshold": threshold, "simplify_px": SIMPLIFY, "min_area_px2": MIN_AREA,
                     "supersample": SUPERSAMPLE, "flatten_px": FLATTEN_PX, "line_pad": list(LINE_PAD),
                     "stanza_pad": list(STANZA_PAD), "backdrop_blur": fp.BACKDROP_BLUR,
                     "backdrop_dim": fp.BACKDROP_DIM},
        "frames": {k: {"frame": list(v[:2]), "box": list(v[2:])} for k, v in FRAMES.items()},
        "approaches": APPROACHES, "traces": traces, "samples": samples,
        "versions": {"pillow": PIL.__version__, "numpy": np.__version__},
    }
    texts = {"index.html": sheet, **{k: v.decode() for k, v in files.items() if k.endswith(".svg")}}
    files["index.html"] = sheet.encode()
    manifest["files"] = {k: sha256_bytes(v) for k, v in sorted(files.items())}
    files["manifest.json"] = (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode()
    texts["manifest.json"] = files["manifest.json"].decode()
    no_poem_text(inp, page_id, texts)
    for rel, data in sorted(files.items()):
        p = out_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return manifest


def _png(im: Image.Image) -> bytes:
    import io
    buf = io.BytesIO()
    im.save(buf, "PNG", **PNG)
    return buf.getvalue()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("page")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--source", type=Path, help="scan to cut from (default: production/assets, else site/img/p)")
    a = ap.parse_args(argv)
    try:
        out = a.out.resolve()
        if out == ROOT or ROOT in out.parents:
            raise Refused("--out must be outside the repository (rendered media is never committed)")
        m = build(fp.Inputs(ROOT), a.page, out, a.source)
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 64
    for s in m["samples"]:
        print("%-28s frame %4d x %-4d subject %4d x %-4d scale %.4f backdrop %.4f" % (
            s["file"], *s["frame"], *s["subject"], s["subject_scale"], s["backdrop_scale"]))
    for k, t in m["traces"].items():
        print(f"trace/{k}.svg contours {t['contours']} points {t['points']} agreement {t['agreement']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
