#!/usr/bin/env python3
"""Installable web app for the public site (JHW #40: "the website should become an app").

The public build (tools/build_public.py) calls write() and link_tags() for a non-empty
release, so the published reader can be added to a phone's home screen and opened
full-screen like an app, with the offline service worker (site/sw.js, #29) beside it:

  - manifest.webmanifest: name and short name "versforms" (the public title), start_url and
    scope "./" (works at any base path), display "standalone", background and theme colours
    taken from the reader's own paper colour.
  - icons/: PNGs drawn from the author's traced crown mark (site/ui/author-crown.svg, the
    mark already used inside the reader's Menu and About; provenance in
    docs/audience/reader-marks-provenance.json). The mark's polygons are filled even-odd
    with the reader's ink colour on its paper colour; nothing is drawn that the trace
    does not contain. A maskable variant keeps the mark inside the 80% safe zone.
  - sw.js copied beside index.html.

No text is added to any page: the manifest name is the public title, and the icon is the
author's mark.

    python3 tools/web_app.py OUT_DIR        # write manifest, icons and sw.js into OUT_DIR
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
NAME = "versforms"
MARK = Path("ui") / "author-crown.svg"
MANIFEST = "manifest.webmanifest"
# The reader's light palette (site/index.html :root): --desk paper and --ink.
PAPER = "#e6e0d2"
INK = "#2b2a27"
# (file, pixel size, purpose, share of the square the mark may fill)
ICONS = (
    ("icons/icon-192.png", 192, "any", 0.84),
    ("icons/icon-512.png", 512, "any", 0.84),
    ("icons/icon-maskable-512.png", 512, "maskable", 0.64),
    ("icons/apple-touch-icon.png", 180, None, 0.76),
)
SUPERSAMPLE = 4

_NUM = r"-?\d+(?:\.\d+)?"


def _rgb(hex_colour):
    h = hex_colour.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def read_mark(svg_text):
    """(viewBox width, height, [polygon, ...]) from a straight-line traced SVG path.

    Only M/L/Z commands with absolute coordinates are accepted (the tracer's output);
    anything else raises rather than being approximated."""
    box = re.search(r'viewBox="0 0 (%s) (%s)"' % (_NUM, _NUM), svg_text)
    paths = re.findall(r'<path\b[^>]*\sd="([^"]+)"', svg_text)
    if not box or not paths:
        raise ValueError("mark needs a 0-origin viewBox and at least one path")
    polygons = []
    for d in paths:
        if re.search(r"[^MLZ0-9.,\s-]", d):
            raise ValueError("mark path uses commands other than absolute M, L and Z")
        for sub in re.findall(r"M[^MZ]*Z?", d):
            pts = [(float(x), float(y)) for x, y in re.findall(r"(%s),(%s)" % (_NUM, _NUM), sub)]
            if len(pts) >= 3:
                polygons.append(pts)
    if not polygons:
        raise ValueError("mark path has no polygons")
    return float(box.group(1)), float(box.group(2)), polygons


def render_icon(mark, size, share, paper=PAPER, ink=INK):
    """Square RGB icon: the mark centred, scaled to `share` of the side, filled even-odd."""
    width, height, polygons = mark
    big = size * SUPERSAMPLE
    scale = big * share / max(width, height)
    ox, oy = (big - width * scale) / 2, (big - height * scale) / 2
    coverage = Image.new("1", (big, big), 0)
    for poly in polygons:
        layer = Image.new("1", (big, big), 0)
        ImageDraw.Draw(layer).polygon([(ox + x * scale, oy + y * scale) for x, y in poly], fill=1)
        coverage = ImageChops.logical_xor(coverage, layer)
    alpha = coverage.convert("L").resize((size, size), Image.LANCZOS)
    icon = Image.new("RGB", (size, size), _rgb(paper))
    icon.paste(Image.new("RGB", (size, size), _rgb(ink)), (0, 0), alpha)
    return icon


def manifest(icons=True):
    doc = {
        "name": NAME,
        "short_name": NAME,
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "background_color": PAPER,
        "theme_color": PAPER,
    }
    if icons:
        doc["icons"] = [{"src": f, "sizes": f"{s}x{s}", "type": "image/png", "purpose": p}
                        for f, s, p, _ in ICONS if p]
    return doc


def write(out, site=SITE):
    """Write the manifest, icons and service worker into `out`; returns the files written."""
    out, site = Path(out), Path(site)
    written = []
    mark_path = site / MARK
    icons = mark_path.is_file()
    if icons:
        mark = read_mark(mark_path.read_text(encoding="utf-8"))
        (out / "icons").mkdir(parents=True, exist_ok=True)
        for name, size, _purpose, share in ICONS:
            render_icon(mark, size, share).save(out / name, "PNG", optimize=True)
            written.append(name)
    (out / MANIFEST).write_text(json.dumps(manifest(icons), indent=2) + "\n", encoding="utf-8")
    written.append(MANIFEST)
    if (site / "sw.js").is_file():
        shutil.copy2(site / "sw.js", out / "sw.js")
        written.append("sw.js")
    return written


def link_tags(html, icons=True):
    """index.html with the manifest link, theme colour and home-screen icon in <head>.

    Idempotent; inserted right after the viewport meta (or after <head>)."""
    if re.search(r'<link\s+rel=["\']?manifest', html, re.I):
        return html
    tags = f'<link rel="manifest" href="{MANIFEST}"><meta name="theme-color" content="{PAPER}">'
    if icons:
        tags += '<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">'
    viewport = re.search(r"<meta\s+name=[\"']?viewport[\"']?[^>]*>", html, re.I)
    if viewport:
        return html[:viewport.end()] + tags + html[viewport.end():]
    head = re.search(r"<head[^>]*>", html, re.I)
    if not head:
        raise ValueError("index.html has no <head>")
    return html[:head.end()] + tags + html[head.end():]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__.strip().splitlines()[-1].strip(), file=sys.stderr)
        return 2
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    for name in write(out):
        print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
