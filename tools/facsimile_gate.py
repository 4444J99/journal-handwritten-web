#!/usr/bin/env python3
"""The lighter gate for a facsimile post (journal-handwritten-web #207).

The author decided on 2026-11-29 that the facsimile (the scanned page posted as a
carousel with its catalogue card) goes out on a lighter gate than the typeset
Edition. Line-by-line verification and copyright filing gate the Edition
(tools/post_poem.py, docs/posting.md); they do not hold a facsimile. The four
checks, each computed from data in this repository and the Studio export:

  1. exposure  No other piece is exposed: the slide image is this page's own
               crop (not a whole two-page spread, not byte-identical to another
               page's scan), and no piece written on the page is sorted into
               Reserve or Archive (or an unreadable pool) in the Studio export.
  2. people    No named people visible. Pixels cannot be searched for names, so
               this check rests on the record: the page is not one of the
               visibility-flagged pages in studio/data/review.json, unless the
               author's Studio decision vis-<page> is exactly "public"; a
               decision of "private" fails it. It is not a visual check.
  3. metadata  File metadata stripped: every output JPEG is parsed marker by
               marker; APP1 (Exif/XMP), APP2 (ICC), APP13 (IPTC/Photoshop) and
               COM segments fail it. APP0 (JFIF) carries only pixel density.
  4. caption   The caption is the catalogue card: byte-identical to the card
               rendered from the record, with an honest date range for
               "written" (a year range or a year marked "est.", with a basis
               key present), at most five tags, no #versforms, no URL and at
               most 2,200 characters.

Each check returns (ok, detail). report_lines() renders the four-line report.
No check reads or prints poem text.
"""
from __future__ import annotations

import re
from pathlib import Path

CAPTION_MAX = 2200
TAGS_MAX = 5
FORBIDDEN_TAGS = {"#versforms"}
BAD_POOLS = {"reserve", "archive", "unknown"}

# JPEG markers that can carry metadata about the file, the device or the place.
METADATA_MARKERS = {0xE1: "APP1 (Exif/XMP)", 0xE2: "APP2 (ICC profile)", 0xED: "APP13 (IPTC/Photoshop)",
                    0xFE: "COM (comment)"}
for _m in range(0xE3, 0xF0):
    if _m != 0xED:
        METADATA_MARKERS.setdefault(_m, f"APP{_m - 0xE0}")

WRITTEN_RE = re.compile(r"^(\d{4}(/\d{4})? est\.|\d{4}(-\d{2}(-\d{2})?)?/\d{4}(-\d{2}(-\d{2})?)?)$")


def jpeg_metadata_segments(data: bytes) -> list[str]:
    """Names of metadata segments in a JPEG's header. Raises ValueError when it is not a JPEG, or when
    the header ends (end of file, EOI, a segment running past the end) before the start of scan: a
    file with no image data is not a clean slide."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG (no SOI marker)")
    found, i, n = [], 2, len(data)
    while i < n:
        if data[i] != 0xFF:
            raise ValueError(f"marker expected at byte {i}")
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            continue
        if marker == 0xD9:
            raise ValueError("end of image before the start of scan (no image data)")
        if i + 2 > n:
            raise ValueError("truncated segment length")
        length = int.from_bytes(data[i:i + 2], "big")
        if marker in METADATA_MARKERS:
            found.append(METADATA_MARKERS[marker])
        if marker == 0xDA:  # start of scan: the header is over
            return found
        i += length
    raise ValueError("the header ends before the start of scan (no image data)")


def check_exposure(page: dict, page_ids_on_scan: list[str], pools: dict[str, str]) -> tuple[bool, str]:
    """page: the canonical page record. page_ids_on_scan: other pages whose scan file is byte-identical
    to this page's. pools: piece id -> pool for every piece written on the page (from the export)."""
    sp = (page.get("reader") or {}).get("sp") or {}
    if sp.get("s") == "whole spread" or not sp.get("cb"):
        return False, "the page's scan is a whole two-page spread, so the facing page would show"
    if page_ids_on_scan:
        return False, "the page's scan file is identical to another page's scan: " + ", ".join(sorted(page_ids_on_scan))
    bad = sorted(f"{pid} ({pool})" for pid, pool in pools.items() if pool in BAD_POOLS)
    if bad:
        return False, "a piece on the page is withheld in the Studio sort: " + ", ".join(bad)
    return True, "page crop only; no piece on it is in Reserve or Archive"


def check_people(page_id: str, flagged: set[str], decisions: dict) -> tuple[bool, str]:
    doc = decisions.get(f"vis-{page_id}") or {}
    choice = doc.get("choice") if isinstance(doc, dict) else None
    if choice == "private":
        return False, "the author marked this page private"
    if page_id in flagged and choice != "public":
        return False, "a visibility-flagged page with no 'public' decision from the author (record check, not a visual one)"
    if page_id in flagged:
        return True, "flagged page the author marked public"
    return True, "not a visibility-flagged page (record check, not a visual one)"


def check_metadata(paths: list[Path]) -> tuple[bool, str]:
    problems = []
    for p in paths:
        try:
            segs = jpeg_metadata_segments(Path(p).read_bytes())
        except ValueError as e:
            problems.append(f"{Path(p).name}: {e}")
            continue
        if segs:
            problems.append(f"{Path(p).name}: " + ", ".join(segs))
    if problems:
        return False, "; ".join(problems)
    return True, f"{len(paths)} JPEG(s), no Exif, XMP, ICC, IPTC or comment segments"


def check_caption(caption: str, expected: str, card: dict, tags: list[str]) -> tuple[bool, str]:
    problems = []
    if caption != expected:
        problems.append("caption is not the card text")
    written = (card.get("time") or {}).get("written")
    if written is None or not WRITTEN_RE.match(str(written)):
        problems.append("'written' is not a year range or an estimate")
    if "written.basis" not in (card.get("time") or {}):
        problems.append("'written.basis' is missing")
    if len(tags) > TAGS_MAX:
        problems.append(f"{len(tags)} tags (at most {TAGS_MAX})")
    if FORBIDDEN_TAGS & {t.lower() for t in tags}:
        problems.append("#versforms is not used yet")
    if re.search(r"https?://|www\.", caption):
        problems.append("caption carries a URL")
    if len(caption) > CAPTION_MAX:
        problems.append(f"{len(caption)} characters (at most {CAPTION_MAX})")
    if problems:
        return False, "; ".join(problems)
    return True, f"card text, written {written}, {len(tags)} tags, {len(caption)} characters"


NAMES = ("exposure", "people", "metadata", "caption")


def report_lines(results: dict[str, tuple[bool, str]]) -> list[str]:
    return [f"{i + 1} {name:<9} {'PASS' if results[name][0] else 'FAIL'}  {results[name][1]}"
            for i, name in enumerate(NAMES)]


def passed(results: dict[str, tuple[bool, str]]) -> bool:
    return all(results[n][0] for n in NAMES)
