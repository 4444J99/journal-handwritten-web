#!/usr/bin/env python3
"""WebP scan tier with content-hashed names for a built reader site (journal-handwritten-web #29).

The 2026-10-27 build record lists the load-time build step: a separate cached font, WebP scans,
content-hashed names and an offline service worker. The font file and the worker landed in #181;
this tool is the WebP and content-hashed half. It works on a BUILT site directory (the output of
tools/build_public.py, which runs it), never on site/ in the repository:

    python3 tools/scan_tier.py build OUT_DIR [--quality 82]   # write OUT_DIR/img/w/*.webp + OUT_DIR/data/scans.json
    python3 tools/scan_tier.py verify OUT_DIR                 # check the map against the files on disk

For every JPEG under OUT_DIR/img/ (pages p/, i/, m/, atlases a/, spreads s/, plates h/, covers crop/)
the build writes one WebP, named by the first 16 hex digits of the SHA-256 of the WebP bytes:

    img/w/<sha16>.webp

and records the pairing in data/scans.json:

    {"format": "jhw-scan-tier", "version": 1, "type": "image/webp",
     "files": {"img/p/diary1.jpg": {"src": "img/w/3f0c...webp", "bytes": 81234, "jpg_bytes": 245678}, ...}}

A WebP is kept only when it is smaller than its JPEG, and a file Pillow cannot decode is left alone;
in both cases the JPEG stays the only copy, the map does not name it, and the summary lists it as skipped.
The JPEGs are never modified or removed: they remain the fallback for a browser that cannot decode WebP, for a host that serves no map, and for every tool that reads img/**.jpg.

Pixels are preserved as decoded: the image is converted to RGB (or L for greyscale) with no resize, no
sharpening and no colour change, and no metadata (EXIF, XMP, ICC) is written. Because a name is the hash
of the bytes, a changed scan gets a new name, so img/w/* can be served with an immutable cache header
(build_public.py adds it to _headers) and a stale copy can never be served under a live name.

The reader (site/index.html, scanURL) loads data/scans.json at boot when it exists and swaps each
mapped img/... URL for its WebP. Requires Pillow built with WebP support (requirements.txt).
"""
import argparse
import hashlib
import io
import json
import os
import sys
from pathlib import Path

FORMAT = "jhw-scan-tier"
VERSION = 1
MAP_PATH = "data/scans.json"
TIER_DIR = "img/w"
DEFAULT_QUALITY = 82
HASH_LEN = 16


class TierUnavailable(RuntimeError):
    """Pillow is missing or was built without WebP support."""


def webp_available():
    try:
        from PIL import features
    except Exception:  # noqa: BLE001 - any import failure means no encoder
        return False
    try:
        return bool(features.check("webp"))
    except Exception:  # noqa: BLE001
        return False


def encode(jpg_path, quality=DEFAULT_QUALITY):
    """Return the WebP bytes for one JPEG (deterministic for a given Pillow/libwebp build)."""
    from PIL import Image
    with Image.open(jpg_path) as im:
        im.load()
        mode = "L" if im.mode in ("L", "1") else "RGB"
        im = im.convert(mode)
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=quality, method=6)
    return buf.getvalue()


def sources(out):
    """Every JPEG under out/img, as posix paths relative to out, sorted; the tier's own dir is excluded."""
    img = Path(out) / "img"
    if not img.is_dir():
        return []
    found = []
    for p in sorted(img.rglob("*")):
        rel = p.relative_to(out).as_posix()
        if rel.startswith(TIER_DIR + "/"):
            continue
        if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg"):
            found.append(rel)
    return found


def build(out, quality=DEFAULT_QUALITY):
    """Write the WebP tier and data/scans.json into a built site. Returns a summary dict.

    Replaces any earlier tier in out (img/w/ and data/scans.json) so a rebuild never leaves an
    orphaned hashed file behind."""
    if not webp_available():
        raise TierUnavailable("Pillow with WebP support is not available")
    out = Path(out)
    tier = out / TIER_DIR
    if tier.exists():
        for f in tier.iterdir():
            if f.is_file() and f.suffix == ".webp":
                f.unlink()
    files, jpg_total, kept_total, skipped = {}, 0, 0, []
    for rel in sources(out):
        jpg = out / rel
        jpg_bytes = jpg.stat().st_size
        try:
            data = encode(jpg, quality)
        except (OSError, SyntaxError, ValueError):
            # Pillow cannot decode it (a placeholder or a damaged file): it stays JPEG-only, and is
            # listed in "skipped" so the build output says so.
            skipped.append(rel)
            continue
        if len(data) >= jpg_bytes:
            skipped.append(rel)
            continue
        name = hashlib.sha256(data).hexdigest()[:HASH_LEN] + ".webp"
        tier.mkdir(parents=True, exist_ok=True)
        (tier / name).write_bytes(data)
        files[rel] = {"src": f"{TIER_DIR}/{name}", "bytes": len(data), "jpg_bytes": jpg_bytes}
        jpg_total += jpg_bytes
        kept_total += len(data)
    write_map(out, files, quality)
    return {"mapped": len(files), "skipped": skipped, "jpg_bytes": jpg_total, "webp_bytes": kept_total, "files": files}


def write_map(out, files=None, quality=None):
    """Write data/scans.json. With no files it is the empty map: the reader then loads every JPEG,
    and a build that has no WebP tier still answers data/scans.json instead of a 404."""
    doc = {"format": FORMAT, "version": VERSION, "type": "image/webp", "quality": quality, "files": files or {}}
    out = Path(out)
    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / MAP_PATH).write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def verify(out):
    """Check data/scans.json against the files in out. Returns a list of problems (empty = sound)."""
    out = Path(out)
    path = out / MAP_PATH
    if not path.is_file():
        return [f"{MAP_PATH} is missing"]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        return [f"{MAP_PATH} is not JSON: {e}"]
    problems = []
    if doc.get("format") != FORMAT or doc.get("version") != VERSION:
        problems.append(f"{MAP_PATH}: format/version is not {FORMAT} {VERSION}")
    files = doc.get("files")
    if not isinstance(files, dict):
        return problems + [f"{MAP_PATH}: files is not an object"]
    named = set()
    for rel, entry in sorted(files.items()):
        if not (isinstance(entry, dict) and isinstance(entry.get("src"), str)):
            problems.append(f"{rel}: entry has no src")
            continue
        src = entry["src"]
        named.add(src)
        if not (out / rel).is_file():
            problems.append(f"{rel}: the JPEG it replaces is not in the build")
        target = out / src
        if not src.startswith(TIER_DIR + "/") or not target.is_file():
            problems.append(f"{rel}: {src} is not in the build")
            continue
        data = target.read_bytes()
        if src != f"{TIER_DIR}/{hashlib.sha256(data).hexdigest()[:HASH_LEN]}.webp":
            problems.append(f"{src}: name is not the hash of its bytes")
        if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
            problems.append(f"{src}: not a WebP file")
        if entry.get("bytes") != len(data):
            problems.append(f"{src}: recorded size {entry.get('bytes')} != {len(data)}")
    tier = out / TIER_DIR
    if tier.is_dir():
        for f in sorted(tier.iterdir()):
            if f"{TIER_DIR}/{f.name}" not in named:
                problems.append(f"{TIER_DIR}/{f.name}: not named in {MAP_PATH}")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="write the WebP tier into a built site")
    b.add_argument("out")
    b.add_argument("--quality", type=int, default=DEFAULT_QUALITY)
    v = sub.add_parser("verify", help="check a built site's scans.json against its files")
    v.add_argument("out")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.out):
        print(f"not a directory: {a.out}", file=sys.stderr)
        return 2
    if a.cmd == "build":
        try:
            res = build(a.out, a.quality)
        except TierUnavailable as e:
            print(f"scan tier not built: {e}", file=sys.stderr)
            return 1
        saved = res["jpg_bytes"] - res["webp_bytes"]
        print(f"scan tier: {res['mapped']} WebP files, {res['jpg_bytes']} -> {res['webp_bytes']} bytes "
              f"({saved} saved); {len(res['skipped'])} kept as JPEG only")
        return 0
    problems = verify(a.out)
    for p in problems:
        print("FAIL", p)
    print("scan tier OK" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
