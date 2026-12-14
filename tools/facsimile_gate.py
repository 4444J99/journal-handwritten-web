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
               author's decision vis-<page> is exactly "public"; a
               decision of "private" fails it. His standing ruling
               (release/facsimile/rulings.json) gives "public" where the Studio
               records no choice for the page. It is not a visual check.
  3. metadata  File metadata stripped: every output JPEG is parsed marker by
               marker; APP1 (Exif/XMP), APP2 (ICC), APP13 (IPTC/Photoshop) and
               COM segments fail it. APP0 (JFIF) carries only pixel density.
  4. caption   The caption is the catalogue card: byte-identical to the card
               rendered from the record, with an honest date range for
               "written" (a year range or a year marked "est.", with a basis
               key present), at most five tags, no #versforms, no URL and at
               most 2,200 characters. (Five tags are required, #253: the build derives
               exactly five, facsimile_post.tags_for, and the audit re-derives them.)

Each check returns (ok, detail). report_lines() renders the four-line report.

check_limits() (below, #278) holds the built package to Instagram's limits and the
post format (one 1080 x 1350 image, #253); limits_lines() renders its report (limits.txt).
No check reads or prints poem text.
"""
from __future__ import annotations

import json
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


# The author's standing rulings (release/facsimile/rulings.json): one choice for every page a
# Studio decision could be asked about, so none has to be recorded page by page.
RULINGS_SCHEMA = "versforms.rulings.v1"
# field in the file -> (Studio decision key, the only choice it may state)
RULING_KEYS = {"flagged_all": ("vis-{page}", "public"), "quoted_all": ("quoted-{page}", "post")}


def load_rulings(path: Path) -> dict[str, str]:
    """{field: choice} from the rulings file; {} when there is no file, so every hold stands.

    Raises ValueError on a file that is not this schema, or a ruling without its choice, date and source."""
    path = Path(path)
    if not path.exists():
        return {}
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("schema") != RULINGS_SCHEMA:
        raise ValueError(f"{path.name}: schema is not {RULINGS_SCHEMA}")
    unknown = sorted(set(doc) - set(RULING_KEYS) - {"schema", "_doc"})
    if unknown:
        raise ValueError(f"{path.name}: unknown field(s) {', '.join(unknown)}")
    out = {}
    for field, (_, choice) in RULING_KEYS.items():
        if field not in doc:
            continue
        entry = doc[field]
        if not isinstance(entry, dict) or entry.get("choice") != choice or not entry.get("date") or not entry.get("source"):
            raise ValueError(f'{path.name}: {field} needs choice "{choice}", a date and a source')
        out[field] = choice
    return out


def _choice(doc) -> str | None:
    choice = doc.get("choice") if isinstance(doc, dict) else None
    return choice if isinstance(choice, str) and choice else None


def _undecided(doc) -> bool:
    """No document, or one with no choice (a note alone). A malformed record is not this: it keeps the hold."""
    return doc is None or (isinstance(doc, dict) and doc.get("choice") in (None, ""))


def with_rulings(decisions: dict, rulings: dict[str, str], pages: dict[str, list[str]], flags=()) -> dict:
    """The Studio decisions plus what the standing rulings say for each page in pages[field].

    A choice the Studio records for a page wins, under vis-<page> or under the key of any card flags
    names for it (review.json: a spread's card is vis-<page>-spread), so the ruling never overrides a
    "private" or "later" recorded there. A note alone decides nothing, so the ruling applies and the
    note is kept. What a ruling adds is marked by "ruling"."""
    out = dict(decisions) if isinstance(decisions, dict) else {}
    cards: dict[str, list[str]] = {}
    for f in flags:
        cards.setdefault(f.get("page"), []).append(f.get("key"))
    for field, choice in rulings.items():
        key = RULING_KEYS[field][0]
        for page in pages.get(field, ()):
            main = key.format(page=page)
            if not _undecided(out.get(main)):
                continue
            others = [out.get(k) for k in cards.get(page, ()) if k != main] if field == "flagged_all" else []
            if any(not _undecided(d) and _choice(d) != choice for d in others):
                continue
            out[main] = {**(out.get(main) or {}), "choice": choice, "by": "ruling"}
    return out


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


# ------------------------------------------------------------------ platform limits (#278)
#
# A package must post in a minute, so before the author opens it every slide and text is held
# to Instagram's limits and to the tool's own post format (one 1080 x 1350 image, #253). These checks are separate
# from the four-check lighter gate above (the author's gate, #207): the gate says whether a page
# may go out; the limits say whether the package as built can be posted as it is. The report is
# written to limits.txt, one line per check, in the same `N name PASS|FAIL  detail` form.
#
#   size      every slide is the size the tooling targets (SLIDE_SIZE), a readable JPEG and at most
#             SLIDE_BYTES_MAX bytes (Meta's IG User Media reference: "File size: 8 MB maximum", #453)
#   scale     no slide shows the scan above its true size: the page art (and a backdrop made
#             from it, where a slide has one) is never enlarged (from the slide geometry the build records)
#   caption   at most CAPTION_MAX characters
#   tags      at most PLATFORM_TAGS_MAX hashtags, counted in tags.txt and in the caption (five on
#             posts and reels since December 2025, from web sources; #253 findings)
#   slides    1 to SLIDES_MAX slides
#   alt       alt.txt has exactly one non-empty `Slide N: ...` line for each slide, in order, each
#             text at most ALT_MAX characters (about 100 in the composer; #253 findings)
#   metadata  no slide carries Exif/XMP, ICC, IPTC, another APPn or a comment segment

SLIDE_SIZE = (1080, 1350)
SLIDES_MAX = 10
# 8 MB read as 8,000,000 bytes, the stricter reading of "8 MB maximum" (docs/facsimile.md, "Platform limits": sources).
SLIDE_BYTES_MAX = 8_000_000
PLATFORM_TAGS_MAX = 5
ALT_MAX = 100
LIMIT_NAMES = ("size", "scale", "caption", "tags", "slides", "alt", "metadata")
HASHTAG_RE = re.compile(r"(?<![\w#&])#\w+")
ALT_LINE_RE = re.compile(r"^Slide (\d+): (.*)$")


def _jpeg_size(data: bytes) -> tuple[int, int]:
    """(width, height) from a JPEG's SOFn segment. Raises ValueError when there is none."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG (no SOI marker)")
    i, n = 2, len(data)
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
        if marker in (0xD9, 0xDA):
            break
        if i + 2 > n:
            raise ValueError("truncated segment length")
        length = int.from_bytes(data[i:i + 2], "big")
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            if i + 7 > n:
                raise ValueError("truncated frame header")
            return int.from_bytes(data[i + 5:i + 7], "big"), int.from_bytes(data[i + 3:i + 5], "big")
        i += length
    raise ValueError("no frame header (SOFn)")


def _dims(x) -> tuple[int, int] | None:
    if isinstance(x, (list, tuple)) and len(x) == 2 and all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in x):
        return int(x[0]), int(x[1])
    return None


def check_slide_size(paths: list[Path], size: tuple[int, int] = SLIDE_SIZE) -> tuple[bool, str]:
    problems = []
    too_big = []
    for p in paths:
        try:
            data = Path(p).read_bytes()
            got = _jpeg_size(data)
            # SOF is only a declaration.  Require the decoder to consume the
            # image so a header-only/truncated file cannot pass as a slide.
            from PIL import Image
            import io
            with Image.open(io.BytesIO(data)) as image:
                image.load()
        except (OSError, ValueError) as e:
            problems.append(f"{Path(p).name}: {e}")
            continue
        if got != tuple(size):
            problems.append(f"{Path(p).name}: {got[0]} x {got[1]}")
        if len(data) > SLIDE_BYTES_MAX:
            too_big.append(f"{Path(p).name}: {len(data)} bytes")
    if problems or too_big:
        parts = ([f"not {size[0]} x {size[1]}: " + "; ".join(problems)] if problems else []) + (
            [f"over {SLIDE_BYTES_MAX} bytes: " + "; ".join(too_big)] if too_big else [])
        return False, "; ".join(parts)
    return True, f"{len(paths)} slide(s), each {size[0]} x {size[1]}"


def check_scale(slide_names: list[str], geometry) -> tuple[bool, str]:
    """geometry: one entry per slide that shows the scan, {"slide", "scan": [w, h] (the scan's true
    size), "source": [w, h] (the part of the scan drawn), "drawn": [w, h] (its size on the slide),
    "backdrop": [w, h] (the scan's size in the backdrop; absent when the slide has none)}. Any size
    above the scan's fails."""
    if not isinstance(geometry, list) or not geometry:
        return False, "no slide geometry recorded, so the scale cannot be checked"
    problems, seen = [], set()
    names = set(slide_names)
    for g in geometry:
        name = g.get("slide") if isinstance(g, dict) else None
        if not isinstance(name, str):
            problems.append("a geometry entry names no slide")
            continue
        if name not in names:
            problems.append(f"{name}: in the geometry but not a slide")
        if name in seen:
            problems.append(f"{name}: listed twice")
        seen.add(name)
        scan, src, drawn = (_dims(g.get(k)) for k in ("scan", "source", "drawn"))
        back = _dims(g.get("backdrop")) if "backdrop" in g else scan
        if None in (scan, src, drawn, back):
            problems.append(f"{name}: geometry incomplete")
            continue
        if src[0] > scan[0] or src[1] > scan[1]:
            problems.append(f"{name}: source {src[0]} x {src[1]} exceeds the scan {scan[0]} x {scan[1]}")
        if drawn[0] > src[0] or drawn[1] > src[1]:
            problems.append(f"{name}: page enlarged {src[0]} x {src[1]} -> {drawn[0]} x {drawn[1]}")
        if back[0] > scan[0] or back[1] > scan[1]:
            problems.append(f"{name}: backdrop enlarged {scan[0]} x {scan[1]} -> {back[0]} x {back[1]}")
    # A standard ten-slide package begins with the full page and its two
    # halves; all three show scan pixels and therefore require geometry.
    required = sorted(slide_names)[:3] if len(slide_names) == SLIDES_MAX else sorted(slide_names)[:1]
    for name in required:
        if name not in seen:
            problems.append(f"{name}: the page slide has no geometry")
    if problems:
        return False, "; ".join(problems)
    return True, f"{len(seen)} page slide(s), none above the scan's true size"


def check_caption_length(caption: str) -> tuple[bool, str]:
    if len(caption) > CAPTION_MAX:
        return False, f"{len(caption)} characters (at most {CAPTION_MAX})"
    return True, f"{len(caption)} characters (at most {CAPTION_MAX})"


def check_tag_count(tags: list[str], caption: str) -> tuple[bool, str]:
    n = max(len(tags), len(HASHTAG_RE.findall(caption)))
    if n > PLATFORM_TAGS_MAX:
        return False, f"{n} hashtags (at most {PLATFORM_TAGS_MAX})"
    return True, f"{n} hashtags (at most {PLATFORM_TAGS_MAX})"


def check_slide_count(n: int) -> tuple[bool, str]:
    if n < 1:
        return False, "no slides"
    if n > SLIDES_MAX:
        return False, f"{n} slides (at most {SLIDES_MAX})"
    return True, f"{n} slides (at most {SLIDES_MAX})"


def check_alt(alt: list[str], n_slides: int) -> tuple[bool, str]:
    problems, order = [], []
    have = {}
    for ln in alt:
        m = ALT_LINE_RE.match(ln)
        if not m:
            problems.append(f"line not of the form 'Slide N: text': {ln[:40]!r}")
            continue
        k = int(m.group(1))
        order.append(k)
        if k in have:
            problems.append(f"slide {k} has two lines")
        have[k] = m.group(2).strip()
        if len(have[k]) > ALT_MAX:
            problems.append(f"slide {k}: alt text of {len(have[k])} characters (at most {ALT_MAX})")
    missing = [k for k in range(1, n_slides + 1) if not have.get(k)]
    if missing:
        problems.append("no alt text for slide " + ", ".join(str(k) for k in missing))
    extra = sorted(k for k in have if not 1 <= k <= n_slides)
    if extra:
        problems.append("alt text for a slide that does not exist: " + ", ".join(str(k) for k in extra))
    if not problems and order != sorted(order):
        problems.append("alt lines out of slide order")
    if problems:
        return False, "; ".join(problems)
    return True, f"{n_slides} alt line(s), one per slide"


def check_limits(slides: list[Path], caption: str, tags: list[str], alt: list[str], geometry) -> dict[str, tuple[bool, str]]:
    """Every platform limit for one package. slides in carousel order."""
    names = [Path(p).name for p in slides]
    return {
        "size": check_slide_size(slides),
        "scale": check_scale(names, geometry),
        "caption": check_caption_length(caption),
        "tags": check_tag_count(tags, caption),
        "slides": check_slide_count(len(slides)),
        "alt": check_alt(alt, len(slides)),
        "metadata": check_metadata(slides) if slides else (False, "no slides"),
    }


def limits_lines(results: dict[str, tuple[bool, str]]) -> list[str]:
    return [f"{i + 1} {name:<9} {'PASS' if results[name][0] else 'FAIL'}  {results[name][1]}"
            for i, name in enumerate(LIMIT_NAMES)]


def limits_passed(results: dict[str, tuple[bool, str]]) -> bool:
    return all(results[n][0] for n in LIMIT_NAMES)


def limits_failures(results: dict[str, tuple[bool, str]]) -> list[str]:
    """`name: detail` for each failing limit, in report order (what the package command prints)."""
    return [f"{n}: {results[n][1]}" for n in LIMIT_NAMES if not results[n][0]]
