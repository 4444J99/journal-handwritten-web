#!/usr/bin/env python3
"""Avatar candidates side by side, with the review set (journal-handwritten-web #70, D13).

The author asked for the words removed from the avatar and the arms extended to match the legs'
angle in a different direction (#70). Which arm treatment he meant is his decision (D13 in
docs/audience/avatar-handoff.md), and he has asked to be shown options before anything is chosen
(#207). The candidate images live outside the repository (nontext originals are never committed),
so this tool takes them as local files and writes, for each one, the review set the handoff names:
the 1080 x 1080 square and circle previews at 540 and 110 px, with measurements, on one sheet that
marks none of them as chosen. It never edits a candidate, never posts and never changes an account.

    python3 tools/avatar_options.py A.jpg B.jpg [...] --out DIR [--label A=own-angle --label B=mirrored]

DIR must be outside the repository or under release/avatar/ (git-ignored). It receives:
    index.html            the sheet: every candidate's square and both circles, its measurements
    <key>/square.png      1080 x 1080 (the candidate scaled to 1080 only when it is larger;
                          a smaller one is centred on its own border colour, never enlarged)
    <key>/circle-540.png  540 px, outside the circle transparent (what a round avatar shows)
    <key>/circle-110.png  110 px, the same
    manifest.json         each candidate's sha256, size, format, metadata found, measurements;
                          sha256 of every file written; tool and Pillow versions

Measurements (numbers only, from the pixels; no judgement of the drawing):
    paper           median colour of the border ring (the outer 2% of the square)
    ink             pixels darker than the paper by more than INK_DELTA in luminance
    ink_bbox        the ink's bounding box on the 1080 square
    clipped_ink     ink pixels outside the inscribed circle (they are cut off in a round avatar)
    edge_clearance  the smallest gap from any ink pixel to the circle's edge, in px at 1080 and as a
                    share of the radius (negative when ink is clipped)
    ink_share_110   the share of the 110 px circle's pixels that read as ink, against the same share
                    at 1080: a fine line that vanishes at small size shows as a large drop
    metadata        whether the candidate carries EXIF, ICC or text chunks (the previews carry none)

Deterministic: the same files and labels give the same bytes. Exit codes: 0 written, 64 refused.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import math
import os
import re
import sys
from pathlib import Path

import PIL
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parent.parent
TOOL_VERSION = "avatar-options/1"
SQUARE = 1080
CIRCLES = (540, 110)
INK_DELTA = 60          # luminance below the paper's by more than this reads as ink
BORDER_SHARE = 0.02     # the outer ring the paper colour is sampled from
IGNORED_OUT = ROOT / "release" / "avatar"


class Refused(Exception):
    pass


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=False, compress_level=9)
    return buf.getvalue()


def metadata_found(img: Image.Image) -> list[str]:
    found = []
    if img.getexif():
        found.append("exif")
    if img.info.get("icc_profile"):
        found.append("icc")
    if any(k in img.info for k in ("xmp", "XML:com.adobe.xmp")):
        found.append("xmp")
    if img.format == "PNG" and any(isinstance(v, str) for k, v in img.info.items() if k not in ("xmp",)):
        found.append("text")
    if img.info.get("comment"):
        found.append("comment")
    return found


def luminance(img: Image.Image) -> Image.Image:
    return img.convert("L")


def border_colour(img: Image.Image) -> tuple[int, int, int]:
    """Median of each channel over the outer ring of the image."""
    w, h = img.size
    ring = max(1, round(min(w, h) * BORDER_SHARE))
    rgb = img.convert("RGB")
    px = []
    for box in ((0, 0, w, ring), (0, h - ring, w, h), (0, ring, ring, h - ring), (w - ring, ring, w, h - ring)):
        if box[2] > box[0] and box[3] > box[1]:
            b = rgb.crop(box).tobytes()
            px.extend(zip(b[0::3], b[1::3], b[2::3]))
    chans = list(zip(*px))
    return tuple(sorted(c)[len(c) // 2] for c in chans)


def to_square(img: Image.Image) -> tuple[Image.Image, list[str]]:
    """-> (1080 square, notes). Never enlarges: a smaller or non-square image is centred on its border colour."""
    notes = []
    rgb = img.convert("RGB")
    w, h = rgb.size
    if w != h:
        notes.append(f"not square ({w} x {h}): centred on its border colour, not cropped")
    scale = min(1.0, SQUARE / max(w, h))
    if scale < 1.0:
        rgb = rgb.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    elif max(w, h) < SQUARE:
        notes.append(f"smaller than {SQUARE} px ({w} x {h}): shown at true size, not enlarged")
    canvas = Image.new("RGB", (SQUARE, SQUARE), border_colour(img))
    canvas.paste(rgb, ((SQUARE - rgb.width) // 2, (SQUARE - rgb.height) // 2))
    return canvas, notes


def circle(square: Image.Image, size: int) -> Image.Image:
    small = square.resize((size, size), Image.LANCZOS) if size != square.width else square.copy()
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)
    out = small.convert("RGBA")
    out.putalpha(mask)
    return out


def ink_mask(img: Image.Image, paper_lum: float) -> list[bool]:
    return [v < paper_lum - INK_DELTA for v in luminance(img).tobytes()]


def measure(square: Image.Image, circle110: Image.Image) -> dict:
    paper = border_colour(square)
    paper_lum = 0.299 * paper[0] + 0.587 * paper[1] + 0.114 * paper[2]
    ink = ink_mask(square, paper_lum)
    n = SQUARE
    c = (n - 1) / 2
    r = n / 2
    xs, ys = [], []
    clipped = 0
    inside_ink = inside = 0
    clearance = r
    for i, is_ink in enumerate(ink):
        x, y = i % n, i // n
        d = math.hypot(x - c, y - c)
        if d <= r:
            inside += 1
        if not is_ink:
            continue
        xs.append(x)
        ys.append(y)
        clearance = min(clearance, r - d)
        if d > r:
            clipped += 1
        else:
            inside_ink += 1
    small = circle110.convert("RGBA")
    rgb = Image.new("RGB", small.size, paper)
    rgb.paste(small, mask=small.split()[3])
    alpha = list(small.split()[3].tobytes())
    ink110 = ink_mask(rgb, paper_lum)
    inside110 = sum(1 for a in alpha if a >= 128)
    ink_in110 = sum(1 for a, k in zip(alpha, ink110) if a >= 128 and k)
    share1080 = inside_ink / inside if inside else 0.0
    share110 = ink_in110 / inside110 if inside110 else 0.0
    return {
        "paper": list(paper),
        "ink_pixels": len(xs),
        "ink_bbox": [min(xs), min(ys), max(xs) + 1, max(ys) + 1] if xs else None,
        "clipped_ink": clipped,
        "edge_clearance_px": round(clearance, 1) if xs else None,
        "edge_clearance_share": round(clearance / r, 4) if xs else None,
        "ink_share_1080": round(share1080, 5),
        "ink_share_110": round(share110, 5),
        "ink_share_ratio_110": round(share110 / share1080, 3) if share1080 else None,
    }


def key_for(i: int, path: Path) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", path.stem).strip("-") or "candidate"
    return f"{i + 1:02d}-{stem}"


def _inside(p: Path, parent: Path) -> bool:
    try:
        p.relative_to(parent)
        return True
    except ValueError:
        return False


def check_out(out: Path) -> None:
    out = out.resolve()
    if _inside(out, ROOT.resolve()) and not _inside(out, IGNORED_OUT.resolve()):
        raise Refused(f"--out is inside the repository: use a folder outside it, or under release/avatar/ (git-ignored)")


def transparent(img: Image.Image) -> bool:
    """Whether any pixel is less than fully opaque (an alpha channel or a transparency key in use)."""
    if img.mode in ("RGBA", "LA", "PA", "RGBa", "La") or (img.mode == "P" and "transparency" in img.info):
        return img.convert("RGBA").getchannel("A").getextrema()[0] < 255
    key = img.info.get("transparency")
    if key is None:
        return False
    # A colour key (L, I;16, RGB): transparent only where a pixel has exactly that value in the image's own
    # samples. Converting first would map 16-bit samples to 8 bits and match the key where it is unused.
    import numpy as np
    arr = np.asarray(img)
    if img.mode in ("RGB", "RGBX") and isinstance(key, tuple):
        return bool((arr[..., :3] == np.array(key[:3])).all(axis=-1).any())
    if isinstance(key, int) and arr.ndim == 2:
        return bool((arr == key).any())
    return False


def check_collisions(paths: list[Path], out: Path, names: list[str]) -> None:
    """Refuse, before anything is written, an output that would land on a candidate (also through a symlink
    or a hard link): the tool never edits a candidate."""
    cands = [Path(p).resolve() for p in paths]
    for name in names:
        dest = (out / name).resolve()
        if dest in cands or (dest.exists() and any(c.exists() and os.path.samefile(dest, c) for c in cands)):
            raise Refused(f"--out would overwrite the candidate {dest.name} ({name}): choose another folder")


def sheet(entries: list[dict]) -> str:
    rows = []
    for e in entries:
        m = e["measurements"]
        facts = [("file", e["file"]), ("sha256", e["sha256"][:16]), ("size", f"{e['size'][0]} x {e['size'][1]}"),
                 ("format", e["format"]), ("metadata", ", ".join(e["metadata"]) or "none"),
                 ("ink bbox", " ".join(map(str, m["ink_bbox"])) if m["ink_bbox"] else "none"),
                 ("clipped ink", str(m["clipped_ink"])),
                 ("edge clearance", f"{m['edge_clearance_px']} px ({m['edge_clearance_share']})"),
                 ("ink share 1080 / 110", f"{m['ink_share_1080']} / {m['ink_share_110']} (x{m['ink_share_ratio_110']})")]
        facts += [("note", n) for n in e["notes"]]
        dl = "".join(f"<dt>{html.escape(k)}</dt><dd>{html.escape(str(v))}</dd>" for k, v in facts)
        k = html.escape(e["key"])
        rows.append(
            f'<section><h2>{html.escape(e["label"])}</h2>'
            f'<div class="imgs"><img src="{k}/square.png" width="360" height="360" alt="">'
            f'<img class="c" src="{k}/circle-540.png" width="270" height="270" alt="">'
            f'<img class="c" src="{k}/circle-110.png" width="110" height="110" alt=""></div><dl>{dl}</dl></section>')
    return ("<!doctype html><meta charset=utf-8><meta name=robots content=noindex>"
            "<meta name=viewport content='width=device-width,initial-scale=1'><title>avatar options</title>"
            "<style>body{font:14px/1.4 ui-monospace,monospace;background:#777;color:#fff;margin:16px}"
            "section{margin:0 0 32px}.imgs{display:flex;gap:16px;align-items:center;flex-wrap:wrap}"
            "img{max-width:100%;height:auto}dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 12px}"
            "dt{opacity:.7}dd{margin:0}</style>"
            "<p>Options only: none is chosen (D13, docs/audience/avatar-handoff.md).</p>" + "".join(rows))


def build(paths: list[Path], out: Path, labels: dict[str, str]) -> dict:
    if not paths:
        raise Refused("give at least one candidate image")
    check_out(out)
    entries, files = [], {}
    for i, p in enumerate(paths):
        try:
            raw = Path(p).read_bytes()
            img = Image.open(io.BytesIO(raw))
            img.load()
        except (OSError, ValueError):
            raise Refused(f"{Path(p).name}: not a readable image")
        if transparent(img):
            # Converting to RGB drops alpha, and transparent pixels often hold black: the previews and the
            # paper and ink measurements would describe a picture nobody sees. Which background an avatar
            # sits on is a decision, so the tool does not pick one.
            raise Refused(f"{Path(p).name}: has transparent pixels; flatten it onto the background it should "
                          f"have and give that file")
        img = ImageOps.exif_transpose(img)
        square, notes = to_square(img)
        circles = {s: circle(square, s) for s in CIRCLES}
        key = key_for(i, Path(p))
        written = {f"{key}/square.png": png_bytes(square),
                   **{f"{key}/circle-{s}.png": png_bytes(c) for s, c in circles.items()}}
        files.update(written)
        reopened = Image.open(io.BytesIO(raw))
        entries.append({"key": key, "label": labels.get(Path(p).stem) or labels.get(Path(p).name) or Path(p).name,
                        "file": Path(p).name, "sha256": sha256(raw), "size": list(reopened.size),
                        "format": reopened.format, "metadata": metadata_found(reopened), "notes": notes,
                        "measurements": measure(square, circles[110])})
    files["index.html"] = sheet(entries).encode()
    check_collisions(paths, out, [*files, "manifest.json"])
    out.mkdir(parents=True, exist_ok=True)
    for name, body in files.items():
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
    manifest = {"tool": TOOL_VERSION, "pillow": PIL.__version__, "chosen": None, "candidates": entries,
                "files": {n: sha256(b) for n, b in sorted(files.items())}}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


def parse_labels(items: list[str]) -> dict[str, str]:
    out = {}
    for it in items or []:
        if "=" not in it:
            raise Refused(f"--label {it!r}: write NAME=label")
        k, v = it.split("=", 1)
        out[k] = v
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("candidates", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--label", action="append", default=[], help="NAME=label, NAME the file's name or stem")
    args = ap.parse_args(argv)
    try:
        res = build(args.candidates, args.out, parse_labels(args.label))
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    for c in res["candidates"]:
        m = c["measurements"]
        print(f"{c['key']}  clipped {m['clipped_ink']}  clearance {m['edge_clearance_px']} px  "
              f"ink 1080/110 x{m['ink_share_ratio_110']}")
    print(args.out / "index.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
