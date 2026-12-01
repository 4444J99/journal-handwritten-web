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
  5. limits    The package fits Instagram's carousel limits (issue #278): every
               slide is the square the tooling targets (1080 x 1080), no scan
               image on a slide was enlarged past the scan's true size, the
               caption is at most 2,200 characters with at most 30 hashtags,
               there are 1 to 10 slides, and alt.txt has a line for every
               slide. Metadata is check 3 and is not repeated here.

Each check returns (ok, detail). report_lines() renders the five-line report; a
failing check's detail names each part that failed (`size:`, `enlarged:`,
`slides:`, `caption:`, `hashtags:`, `alt:`).
No check reads or prints poem text.
"""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image

CAPTION_MAX = 2200
TAGS_MAX = 5
FORBIDDEN_TAGS = {"#versforms"}
# Instagram's carousel limits (issue #278).
SLIDES_MAX = 10
HASHTAGS_MAX = 30
SLIDE_SIZE = (1080, 1080)
HASHTAG_RE = re.compile(r"(?<![\w#])#\w+")
ALT_RE = re.compile(r"^Slide (\d+): (.*)$")
BAD_POOLS = {"reserve", "archive", "unknown"}

# JPEG markers that can carry metadata about the file, the device or the place.
METADATA_MARKERS = {0xE1: "APP1 (Exif/XMP)", 0xE2: "APP2 (ICC profile)", 0xED: "APP13 (IPTC/Photoshop)",
                    0xFE: "COM (comment)"}
for _m in range(0xE3, 0xF0):
    if _m != 0xED:
        METADATA_MARKERS.setdefault(_m, f"APP{_m - 0xE0}")

WRITTEN_RE = re.compile(r"^(\d{4}(/\d{4})? est\.|\d{4}(-\d{2}(-\d{2})?)?/\d{4}(-\d{2}(-\d{2})?)?)$")


def jpeg_metadata_segments(data: bytes) -> list[str]:
    """Names of metadata segments in a JPEG's header. Raises ValueError when it is not a JPEG."""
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
            break
        if i + 2 > n:
            raise ValueError("truncated segment length")
        length = int.from_bytes(data[i:i + 2], "big")
        if marker in METADATA_MARKERS:
            found.append(METADATA_MARKERS[marker])
        if marker == 0xDA:  # start of scan: the header is over
            break
        i += length
    return found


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


def check_limits(slides: list[Path], placements: dict, caption: str, alt: list[str],
                 scan_slides: int, size: tuple[int, int] = SLIDE_SIZE) -> tuple[bool, str]:
    """slides: the slide JPEGs in carousel order. placements: slide file name -> list of
    {"what", "source": [w, h], "placed": [w, h]}, one per scan image drawn on that slide (the page or
    its half, and the blurred backdrop), as the builder recorded them. caption: caption.txt. alt: the
    lines of alt.txt. scan_slides: how many leading slides show the scan; each must have a placement
    record for its page image and for its backdrop, or the check cannot vouch for it and fails.
    Each slide is decoded in full, so a damaged file fails. Each problem is prefixed with the part of
    the check that failed."""
    problems = []
    n = len(slides)
    if not 1 <= n <= SLIDES_MAX:
        problems.append(f"slides: {n} slides (1 to {SLIDES_MAX})")
    for p in slides:
        try:
            with Image.open(p) as im:
                got = im.size
                im.load()
        except (OSError, ValueError) as e:
            problems.append(f"size: {Path(p).name} unreadable ({e.__class__.__name__})")
            continue
        if tuple(got) != tuple(size):
            problems.append(f"size: {Path(p).name} is {got[0]} x {got[1]} (not {size[0]} x {size[1]})")
    names = [Path(p).name for p in slides]
    for name in names[:max(0, scan_slides)]:
        entries = placements.get(name)
        whats = [e.get("what") for e in entries if isinstance(e, dict)] if isinstance(entries, list) else []
        if "backdrop" not in whats or not any(w != "backdrop" for w in whats):
            problems.append(f"enlarged: {name} has no placement record for its scan image and backdrop")
    for name in sorted(placements):
        if name not in names:
            problems.append(f"enlarged: placement recorded for {name}, which is not a slide")
            continue
        for pl in placements[name]:
            try:
                (sw, sh), (pw, ph) = pl["source"], pl["placed"]
            except (KeyError, TypeError, ValueError):
                problems.append(f"enlarged: {name} has an unreadable placement record")
                continue
            if pw > sw or ph > sh:
                problems.append(f"enlarged: {name} {pl.get('what', 'image')} drawn at {pw} x {ph} "
                                f"from {sw} x {sh} (past the scan's true size)")
    if len(caption) > CAPTION_MAX:
        problems.append(f"caption: {len(caption)} characters (at most {CAPTION_MAX})")
    tags = HASHTAG_RE.findall(caption)
    if len(tags) > HASHTAGS_MAX:
        problems.append(f"hashtags: {len(tags)} (at most {HASHTAGS_MAX})")
    texts = {}
    for ln in alt:
        m = ALT_RE.match(ln)
        if m and m.group(2).strip():
            texts.setdefault(int(m.group(1)), m.group(2))
    missing = [names[i] for i in range(n) if (i + 1) not in texts]
    if missing:
        problems.append("alt: no alt text for " + ", ".join(missing))
    extra = sorted(k for k in texts if not 1 <= k <= n)
    if extra:
        problems.append("alt: alt text for slides that do not exist: " + ", ".join(str(k) for k in extra))
    if problems:
        return False, "; ".join(problems)
    placed = sum(len(v) for v in placements.values())
    return True, (f"{n} slides of {size[0]} x {size[1]}, {placed} scan image(s) none above true size, "
                  f"{len(caption)} characters, {len(tags)} hashtags, alt text for every slide")


NAMES = ("exposure", "people", "metadata", "caption", "limits")


def report_lines(results: dict[str, tuple[bool, str]]) -> list[str]:
    return [f"{i + 1} {name:<9} {'PASS' if results[name][0] else 'FAIL'}  {results[name][1]}"
            for i, name in enumerate(NAMES)]


def passed(results: dict[str, tuple[bool, str]]) -> bool:
    return all(results[n][0] for n in NAMES)
