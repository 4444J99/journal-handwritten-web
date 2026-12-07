#!/usr/bin/env python3
"""Audit every image of a public build for metadata the author did not mean to ship (JHW #692).

    python3 tools/image_metadata_audit.py BUILD_DIR      # audit a built site
    python3 tools/image_metadata_audit.py --fixture      # build a fixture release, then audit it

The source scans come from phone photographs, so the site's image tiers, share cards and icons must
not carry location, device or software data by accident. Every .jpg/.jpeg/.webp/.png file under the
build directory is read and fails when it carries:
  - JPEG: an APP1 (Exif/XMP), APP2 (ICC), APP13 (IPTC/Photoshop), other APPn or COM segment
    anywhere in the stream, not only the header (the marker table is tools/facsimile_gate.METADATA_MARKERS, not a copy);
  - WebP: an EXIF, XMP or ICCP chunk (also the matching VP8X flags);
  - PNG: a tEXt, iTXt, zTXt, eXIf or iCCP chunk;
  - a file whose bytes are not the format its extension says, or are cut short.
Deliberate card text (location, device and folder names, docs/decisions.md) lives in the page records,
not in the image files. Exit 0 clean, 1 findings, 2 could not run. Stdlib only; --fixture needs the
build's own dependencies.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from facsimile_gate import METADATA_MARKERS  # noqa: E402

EXTENSIONS = {".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp", ".png": "png"}
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
PNG_CHUNKS = {b"tEXt": "tEXt (text)", b"iTXt": "iTXt (text)", b"zTXt": "zTXt (compressed text)",
              b"eXIf": "eXIf (Exif)", b"iCCP": "iCCP (ICC profile)"}
WEBP_CHUNKS = {b"EXIF": "EXIF chunk", b"XMP ": "XMP chunk", b"ICCP": "ICCP (ICC profile) chunk"}
WEBP_FLAGS = ((0x20, "VP8X ICC flag"), (0x08, "VP8X Exif flag"), (0x04, "VP8X XMP flag"))
FIXTURE_RELEASE = ROOT / "tests" / "fixtures" / "image-audit-release.json"


def png_segments(data: bytes) -> list[str]:
    if data[:8] != PNG_MAGIC:
        raise ValueError("not a PNG (no signature)")
    found, i, n = [], 8, len(data)
    while i < n:
        if i + 8 > n:
            raise ValueError("truncated chunk header")
        length = int.from_bytes(data[i:i + 4], "big")
        kind = data[i + 4:i + 8]
        if i + 12 + length > n:
            raise ValueError("a chunk runs past the end of the file")
        if kind in PNG_CHUNKS:
            found.append(PNG_CHUNKS[kind])
        if kind == b"IEND":
            return found
        i += 12 + length
    raise ValueError("no IEND chunk")


def jpeg_segments(data: bytes) -> list[str]:
    """Metadata segments anywhere in a JPEG: the header, between scans and before EOI. The marker table is
    facsimile_gate.METADATA_MARKERS; unlike facsimile_gate.jpeg_metadata_segments this walks past the first
    start of scan (a progressive or multi-scan file can carry a segment after it)."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG (no SOI marker)")
    found, i, n, scans = [], 2, len(data), 0
    while i < n:
        if data[i] != 0xFF:
            if scans:  # entropy-coded data
                i += 1
                continue
            raise ValueError(f"marker expected at byte {i}")
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        if marker == 0x00 or marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            continue
        if marker == 0xD9:
            if not scans:
                raise ValueError("end of image before the start of scan (no image data)")
            return found
        if i + 2 > n:
            raise ValueError("truncated segment length")
        length = int.from_bytes(data[i:i + 2], "big")
        if length < 2 or i + length > n:
            raise ValueError("a segment runs past the end of the file")
        if marker in METADATA_MARKERS:
            found.append(METADATA_MARKERS[marker])
        if marker == 0xDA:
            scans += 1
        i += length
    raise ValueError("the file ends before EOI (cut short)")


def webp_segments(data: bytes) -> list[str]:
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("not a WebP (no RIFF/WEBP header)")
    end = 8 + int.from_bytes(data[4:8], "little")
    if end > len(data):
        raise ValueError("the file is shorter than its RIFF size (cut short)")
    found, i = [], 12
    while i < end:
        if i + 8 > end:
            raise ValueError("truncated chunk header")
        kind = data[i:i + 4]
        size = int.from_bytes(data[i + 4:i + 8], "little")
        if i + 8 + size > end:
            raise ValueError("a chunk runs past the end of the file")
        if kind in WEBP_CHUNKS:
            found.append(WEBP_CHUNKS[kind])
        if kind == b"VP8X" and size >= 1:
            flags = data[i + 8]
            found.extend(label for bit, label in WEBP_FLAGS if flags & bit)
        i += 8 + size + (size & 1)
    if i > end:
        raise ValueError("missing chunk padding at the end of the file")
    return found


READERS = {"jpeg": jpeg_segments, "png": png_segments, "webp": webp_segments}


def audit_bytes(data: bytes, kind: str) -> list[str]:
    """Names of the metadata segments in one image. Raises ValueError when it is not a clean file of that kind."""
    return READERS[kind](data)


def image_files(build: Path) -> list[Path]:
    return sorted(p for p in Path(build).rglob("*") if p.is_file() and p.suffix.lower() in EXTENSIONS)


def audit_build(build: Path) -> tuple[int, list[str]]:
    """(number of images read, findings) for every image file under build."""
    files = image_files(build)
    problems = []
    for path in files:
        rel = path.relative_to(build).as_posix()
        try:
            segments = audit_bytes(path.read_bytes(), EXTENSIONS[path.suffix.lower()])
        except ValueError as e:
            problems.append(f"{rel}: {e}")
            continue
        if segments:
            problems.append(f"{rel}: carries " + ", ".join(sorted(set(segments))))
    return len(files), problems


def build_fixture(out: Path, release: Path = FIXTURE_RELEASE) -> None:
    proc = subprocess.run([sys.executable, str(ROOT / "tools" / "build_public.py"), str(out),
                           "--release", str(release)], cwd=str(ROOT), capture_output=True, text=True)
    # Exit 3 is the font-rename warning (no font venv on this machine); the font is not an image.
    font_only = proc.returncode == 3 and "the embedded font was not renamed" in proc.stdout
    if proc.returncode and not font_only:
        raise RuntimeError(f"build_public.py exit {proc.returncode}: {(proc.stderr or proc.stdout).strip()[-400:]}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("build", nargs="?", help="a built public site directory")
    ap.add_argument("--fixture", action="store_true", help="build the fixture release list, then audit that build")
    ap.add_argument("--release", default=str(FIXTURE_RELEASE), help="release list for --fixture")
    a = ap.parse_args(argv)
    if bool(a.build) == a.fixture:
        ap.error("give a build directory or --fixture, not both and not neither")
    tmp = None
    try:
        if a.fixture:
            tmp = Path(tempfile.mkdtemp(prefix="jhw-image-audit-"))
            build = tmp / "out"
            build_fixture(build, Path(a.release))
        else:
            build = Path(a.build)
            if not build.is_dir():
                print(f"image-metadata: {build} is not a directory")
                return 2
        count, problems = audit_build(build)
    except RuntimeError as e:
        print(f"image-metadata: could not build: {e}")
        return 2
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    if not count:
        print("image-metadata: FAIL (no images found in the build; the audit would prove nothing)")
        return 1
    for p in problems:
        print(f"IMAGE-METADATA {p}")
    print(f"image-metadata: {count} image(s), {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
