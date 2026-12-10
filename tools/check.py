#!/usr/bin/env python3
"""Integrity check for the repository.

Verifies that every image the two pages ask for is present, and that every
file still matches the checksum recorded in the manifest, along with the
repository's data, coordinate, map, prosody, pronunciation and doc checks.

    python3 tools/check.py                       # full run (mandatory gate before commit)
    python3 tools/check.py --write               # rewrite the manifest from the current tree
    python3 tools/check.py --list                # list checks and their declared inputs
    python3 tools/check.py --only NAME[,NAME]    # run only the named check(s)
    python3 tools/check.py --timings             # print elapsed seconds per check, slowest first
    python3 tools/check.py --changed             # run checks whose inputs changed since merge base

The manifest is sharded: one file per content file, at manifest/<path>.sha256,
holding the single `sha256sum` line for that path (JHW #241). A change to one
content file therefore touches exactly one manifest shard, so two pull requests
can only collide in the manifest where they already collide in the content.
The legacy single file MANIFEST.sha256 must not exist; --write removes it.

Selection, per-step timings and the --changed fast path were added for JHW #502.

Exit status is non-zero on any missing file, any content file that is not in
the manifest, any checksum mismatch, or any malformed, misplaced or stale shard.
Exit status 2 is returned for invalid CLI arguments.
"""
import argparse
from dataclasses import dataclass
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_DIR = ROOT / "manifest"
LEGACY_MANIFEST = ROOT / "MANIFEST.sha256"
SHARD_SUFFIX = ".sha256"
DIGEST = re.compile(r"^[0-9a-f]{64}$")
CONTENT_DIRS = ("site", "studio")  # checksummed; docs and tools may change freely
IGNORED_NAMES = {".DS_Store"}  # Finder litter: never content, never checksummed
PROJECT_RECORDS = ("docs/plan.md", "claude/plan.md", "docs/chats/README.md")
MERGE_MARKER = re.compile(r"^(?:<{7}(?:\s|$)|\|{7}(?:\s|$)|>{7}(?:\s|$)|={7}$)")


def record_conflicts(root: Path = ROOT):
    """Catch unresolved normal/diff3 markers in the shared integration records."""
    found = []
    for rel in PROJECT_RECORDS:
        path = root / rel
        if path.is_file():
            for line_no, line in enumerate(path.read_text().splitlines(), 1):
                if MERGE_MARKER.match(line):
                    found.append((rel, line_no))
    return found


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def shard_path(root: Path, rel: str) -> Path:
    """Where the manifest shard for content path `rel` lives."""
    return root / "manifest" / (rel + SHARD_SUFFIX)


def shard_line(digest: str, rel: str) -> str:
    return f"{digest}  {rel}\n"


def read_manifest(root: Path):
    """(recorded, problems): recorded maps content path -> digest from every shard.

    A shard must hold exactly one `<64 hex>  <path>` line whose path is the one its
    own location names; anything else in manifest/ is a problem, because a shard the
    check cannot attribute to a path would let a stale or forged entry hide.
    Returns (None, []) when there is no manifest at all.
    """
    mdir = root / "manifest"
    if not mdir.is_dir():
        return None, []
    recorded, problems = {}, []
    for p in sorted(mdir.rglob("*")):
        if not p.is_file() or p.name in IGNORED_NAMES:
            continue
        shard_rel = p.relative_to(mdir).as_posix()
        if not shard_rel.endswith(SHARD_SUFFIX):
            problems.append(f"STRAY    manifest/{shard_rel}  (not a .sha256 shard)")
            continue
        expected = shard_rel[: -len(SHARD_SUFFIX)]
        text = p.read_text(errors="replace")
        digest, sep, rel = text.rstrip("\n").partition("  ")
        if not sep or "\n" in rel or not DIGEST.match(digest) or text != shard_line(digest, rel):
            problems.append(f"MALFORMED manifest/{shard_rel}")
            continue
        if rel != expected:
            problems.append(f"MISFILED manifest/{shard_rel}  (names {rel})")
            continue
        recorded[rel] = digest
    return recorded, problems


def write_manifest(root: Path, rels) -> int:
    """Write one shard per content path, delete shards for paths no longer content,
    and remove the legacy single-file manifest. Returns the number of shards."""
    mdir = root / "manifest"
    wanted = {}
    for rel in rels:
        rel = rel.as_posix() if isinstance(rel, Path) else rel
        wanted[shard_path(root, rel)] = shard_line(sha256(root / rel), rel)
    for path, line in wanted.items():
        if not path.is_file() or path.read_text(errors="replace") != line:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(line)
    if mdir.is_dir():
        for p in sorted(mdir.rglob("*"), reverse=True):
            if p.is_file() and p not in wanted:
                p.unlink()
            elif p.is_dir() and not any(p.iterdir()):
                p.rmdir()
    legacy = root / "MANIFEST.sha256"
    if legacy.exists():
        legacy.unlink()
    return len(wanted)


def tracked_files(root: Path = ROOT):
    for d in CONTENT_DIRS:
        for p in sorted((root / d).rglob("*")):
            if p.is_file() and p.name not in IGNORED_NAMES:
                yield p.relative_to(root)


def site_references(root: Path = ROOT):
    """Files the merged piece (site/) loads, derived from site/data/j.json."""
    data = json.loads((root / "site/data/j.json").read_text())
    refs = {"site/index.html", "site/data/j.json"}
    # JHW #29: the handwriting font is a separate cached file referenced from
    # @font-face, and the offline service worker is registered by the page.
    # Both are load-bearing, so derive them from the page instead of assuming
    # they exist in every tree that runs this check.
    html = (root / "site/index.html").read_text()
    for block in re.finditer(r"@font-face\s*\{[^}]*\}", html):
        for url in re.findall(r"url\(\s*[\"']?([^\"')]+)[\"']?\s*\)", block.group(0)):
            if url.startswith(("data:", "http:", "https:", "/")):
                continue
            if url.lower().endswith((".woff2", ".woff", ".otf", ".ttf")):
                refs.add("site/" + url)
    for url in re.findall(r"serviceWorker\s*\.\s*register\(\s*[\"']([^\"']+)[\"']", html):
        if not url.startswith(("http:", "https:", "/")):
            refs.add("site/" + url.lstrip("./"))
    # JHW #30: data files the page fetches (the pool map is load-bearing for
    # the Reserve gate, so a missing pools.json must fail the check, not the
    # reader at runtime). j.json itself is added above; this covers the rest.
    for url in re.findall(r"fetch\(\s*[\"'](data/[^\"']+)[\"']", html):
        refs.add("site/" + url)
    for page in data["pages"]:
        pid = page["id"]
        for tier in ("p", "i", "m"):
            refs.add(f"site/img/{tier}/{pid}.jpg")
        # JHW #48: one 4:5 cover per page, derived by tools/image_tiers.py.
        refs.add(f"site/img/crop/{pid}.jpg")
        # JHW #274: the narrower sizes the reader offers by srcset, one per
        # width narrower than the page's scan (page["iw"] is the p/ width).
        for width in SIZE_WIDTHS:
            if width < int(page.get("iw") or 0) and not page.get("derivedRender"):
                refs.add(f"site/img/p{width}/{pid}.jpg")
        spread = page.get("sp") or {}
        if spread.get("f"):
            refs.add(f"site/img/s/{spread['f']}.jpg")
    # Hand<->Font plates: the page list is set in the page code (const HF = [...]).
    m = re.search(r"HF\s*=\s*\[([^\]]*)\]", html)
    for pid in re.findall(r'"([^"]+)"', m.group(1) if m else ""):
        refs.add(f"site/img/h/{pid}.jpg")
    for n in range(len(data.get("atlas", []))):
        refs.add(f"site/img/a/t{n}.jpg")
        refs.add(f"site/img/a/k{n}.jpg")
    return refs


def studio_references(root: Path = ROOT):
    """Files the review studio loads. Full scans and spreads are shared with site/."""
    data = json.loads((root / "studio/data/review.json").read_text())
    refs = {"studio/index.html", "studio/data/review.json"}
    for page in data["pages"]:
        refs.add(studio_source(page["img"]))
        refs.add(studio_source(page["thumb"]))
        if page.get("spread"):
            refs.add(studio_source(page["spread"]["img"]))
    return refs


def studio_source(published_path: str) -> str:
    """Map a path the studio requests (as published) to where it lives in the repo."""
    p = published_path.lstrip("./")
    if p.startswith("img/thumbs/"):
        return "studio/" + p
    if p.startswith("img/spreads/"):
        return "site/img/s/" + p.split("/")[-1]
    if p.startswith("img/"):
        return "site/img/p/" + p.split("/")[-1]
    return "studio/" + p


IMAGES_MANIFEST = "images-manifest.json"
RECIPE_KEYS = ("color_mode", "deskew_deg", "background", "contrast", "denoise",
               "sharpen", "jpeg_quality", "sr", "measurements")


def verify_images_manifest(root: Path) -> list[str]:
    """Verify the image-tier companion manifest (JHW #25).

    Stdlib only, so CI needs no new dependencies. Checks per page: the
    master exists, is checksummed in the manifest, and matches the
    recorded hash; the cleaned file exists and matches its recorded hash;
    the recipe is complete and records no super-resolution model in the
    cleaned tier; a built display tier records its SR model + version.
    Returns a list of problem strings (empty when clean). Absent manifest
    means no trial pages yet, which is not a problem.
    """
    problems: list[str] = []
    path = root / IMAGES_MANIFEST
    if not path.is_file():
        return problems
    try:
        manifest = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError) as e:
        return [f"IMAGES-MANIFEST unreadable: {e}"]
    recorded = read_manifest(root)[0] or {}
    for page_id, entry in sorted((manifest.get("pages") or {}).items()):
        tag = f"images-manifest[{page_id}]"
        master_rel = entry.get("master", "")
        master = root / master_rel
        if not master.is_file():
            problems.append(f"{tag} master missing: {master_rel}")
        elif sha256(master) != entry.get("master_sha256"):
            problems.append(f"{tag} master hash mismatch: {master_rel}")
        elif recorded.get(master_rel) not in (None, entry.get("master_sha256")):
            problems.append(f"{tag} master not the manifest's master: {master_rel}")
        cleaned_rel = entry.get("cleaned", "")
        cleaned = root / cleaned_rel
        if not cleaned.is_file():
            problems.append(f"{tag} cleaned missing: {cleaned_rel}")
        elif sha256(cleaned) != entry.get("cleaned_sha256"):
            problems.append(f"{tag} cleaned hash mismatch: {cleaned_rel}")
        recipe = entry.get("recipe") or {}
        missing_keys = [k for k in RECIPE_KEYS if k not in recipe]
        if missing_keys:
            problems.append(f"{tag} recipe incomplete, missing: {','.join(missing_keys)}")
        if recipe.get("sr") is not None:
            problems.append(f"{tag} super-resolution recorded in the cleaned tier")
        display = entry.get("display") or {}
        if display.get("status") == "built":
            if not display.get("file") or not display.get("sha256"):
                problems.append(f"{tag} built display tier without file/hash")
            sr = display.get("sr") or {}
            if not sr.get("model") or not sr.get("version"):
                problems.append(f"{tag} built display tier without sr model+version")
        elif display.get("status") != "pending":
            problems.append(f"{tag} display status is neither built nor pending")
    return problems


CROPS_MANIFEST = "images-crops.json"
CROP_W, CROP_H = 1080, 1350


def jpeg_size(path: Path):
    """(width, height) of a JPEG from its SOF marker, stdlib only.

    No Pillow in CI: parse the marker stream up to the first start-of-frame
    (which precedes the scan data, so no 0xFF00 escapes are met).
    """
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 1 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):  # SOF0/1/2: precision, height, width
            if i + 9 > len(data):
                return None
            h = int.from_bytes(data[i + 5:i + 7], "big")
            w = int.from_bytes(data[i + 7:i + 9], "big")
            return (w, h)
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if i + 4 > len(data):
            return None
        length = int.from_bytes(data[i + 2:i + 4], "big")
        i += 2 + length
    return None


SIZES_MANIFEST = "images-sizes.json"
SIZE_WIDTHS = (480, 800)  # tools/image_tiers.py SIZE_WIDTHS and site/index.html SIZE_W


def verify_sizes_manifest(root: Path) -> list[str]:
    """Verify the size-tier companion manifest (JHW #274).

    Stdlib only. The reader assumes a width exists for a page exactly when it
    is narrower than the master, so the manifest must hold every such width
    for every j.json page and no other. Per size: the file exists, matches its
    recorded hash, is that width, keeps the master's aspect (height within
    one pixel), and is never wider than the master (a size is a reduction,
    never an enlargement). Absent manifest means no size tier yet.
    """
    problems: list[str] = []
    path = root / SIZES_MANIFEST
    if not path.is_file():
        return problems
    try:
        manifest = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError) as e:
        return [f"SIZES-MANIFEST unreadable: {e}"]
    if tuple(manifest.get("widths") or ()) != SIZE_WIDTHS:
        problems.append(f"images-sizes widths {manifest.get('widths')} are not {list(SIZE_WIDTHS)}")
    pages = manifest.get("pages") or {}
    jpath = root / "site/data/j.json"
    want = [p["id"] for p in json.loads(jpath.read_text())["pages"]] if jpath.is_file() else sorted(pages)
    for page_id in want:
        if page_id not in pages:
            problems.append(f"images-sizes[{page_id}] missing")
    for page_id, entry in sorted(pages.items()):
        tag = f"images-sizes[{page_id}]"
        master_rel = entry.get("master", "")
        master = root / master_rel
        if not master.is_file():
            problems.append(f"{tag} master missing: {master_rel}")
            continue
        if sha256(master) != entry.get("master_sha256"):
            problems.append(f"{tag} master hash mismatch: {master_rel}")
        msize = jpeg_size(master)
        if msize is None:
            problems.append(f"{tag} master is not a readable JPEG: {master_rel}")
            continue
        mw, mh = msize
        sizes = entry.get("sizes") or {}
        expected = {str(w) for w in SIZE_WIDTHS if w < mw}
        if set(sizes) != expected:
            problems.append(f"{tag} widths {sorted(sizes)} are not {sorted(expected)} (every width narrower than {mw}px)")
        for key, rec in sorted(sizes.items()):
            rel = rec.get("file", "")
            f = root / rel
            if rel != f"site/img/p{key}/{page_id}.jpg":
                problems.append(f"{tag} {key}px file is {rel}, not site/img/p{key}/{page_id}.jpg")
            if not f.is_file():
                problems.append(f"{tag} {key}px missing: {rel}")
                continue
            if sha256(f) != rec.get("sha256"):
                problems.append(f"{tag} {key}px hash mismatch: {rel}")
            size = jpeg_size(f)
            if size is None:
                problems.append(f"{tag} {key}px is not a readable JPEG: {rel}")
                continue
            w, h = size
            if not key.isdigit() or w != int(key) or (w, h) != (rec.get("width"), rec.get("height")):
                problems.append(f"{tag} {key}px file is {w}x{h}, recorded {rec.get('width')}x{rec.get('height')}")
            if w >= mw:
                problems.append(f"{tag} {key}px is not narrower than the master ({mw}px)")
            if abs(h - mh * w / mw) > 1:
                problems.append(f"{tag} {key}px height {h} breaks the master's aspect ({mw}x{mh})")
    return problems


def verify_crops_manifest(root: Path) -> list[str]:
    """Verify the crop-tier companion manifest (JHW #48).

    Stdlib only, so CI needs no new dependencies. Checks per page: the
    master exists and matches its recorded hash; the cover file exists,
    matches its recorded hash, and is 1080x1350 (4:5 within tolerance);
    the recorded paper box and cover box are sane normalized boxes, and the
    cover box lies inside the paper box. Absent manifest means no crop tier
    yet, which is not a problem. Returns a list of problem strings.
    """
    problems: list[str] = []
    path = root / CROPS_MANIFEST
    if not path.is_file():
        return problems
    try:
        manifest = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError) as e:
        return [f"CROPS-MANIFEST unreadable: {e}"]
    for page_id, entry in sorted((manifest.get("pages") or {}).items()):
        tag = f"images-crops[{page_id}]"
        master_rel = entry.get("master", "")
        master = root / master_rel
        if not master.is_file():
            problems.append(f"{tag} master missing: {master_rel}")
        elif sha256(master) != entry.get("master_sha256"):
            problems.append(f"{tag} master hash mismatch: {master_rel}")
        cover = entry.get("cover") or {}
        cover_rel = cover.get("file", "")
        cover_path = root / cover_rel
        if not cover_path.is_file():
            problems.append(f"{tag} cover missing: {cover_rel}")
            continue
        if sha256(cover_path) != cover.get("sha256"):
            problems.append(f"{tag} cover hash mismatch: {cover_rel}")
        size = jpeg_size(cover_path)
        if size is None:
            problems.append(f"{tag} cover is not a readable JPEG: {cover_rel}")
        elif size != (CROP_W, CROP_H):
            problems.append(f"{tag} cover is {size[0]}x{size[1]}, not {CROP_W}x{CROP_H}")
        elif abs(size[0] / size[1] - 4 / 5) > 0.005:
            problems.append(f"{tag} cover aspect {size[0]/size[1]:.3f} is not 4:5")
        for key in ("paper_box_norm",):
            box = entry.get(key) or []
            if len(box) != 4 or not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
                problems.append(f"{tag} {key} is not a sane normalized box: {box}")
        cbox = cover.get("cover_box_norm") or []
        pbox = entry.get("paper_box_norm") or []
        if len(cbox) == 4 and len(pbox) == 4:
            if not (cbox[0] >= pbox[0] - 0.001 and cbox[1] >= pbox[1] - 0.001
                    and cbox[2] <= pbox[2] + 0.001 and cbox[3] <= pbox[3] + 0.001):
                problems.append(f"{tag} cover box {cbox} escapes paper box {pbox}")
        if cover.get("source") not in ("opening-block", "whole-paper"):
            problems.append(f"{tag} unknown cover source: {cover.get('source')!r}")
    return problems


def _ensure_tools_path(root: Path) -> None:
    tools_dir = str(root / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)


def verify_variorum_coordinates(root: Path) -> list[str]:
    """Every version in source/canonical.json must yield an AST whose coordinates pass
    tools/validate_coord.py (JHW #198). Built without the optional NLP stack, so a bare
    checkout runs the same gate as a full environment: coordinates depend only on the text."""
    canonical = root / "source" / "canonical.json"
    if not canonical.is_file():
        return []
    _ensure_tools_path(root)
    import variorum_ast
    import validate_coord
    data = json.loads(canonical.read_text())
    problems = []
    for piece in data.get("pieces", []):
        for vid in piece.get("versionIds", []):
            try:
                lines, source = variorum_ast.load_canonical_piece(root, piece["id"], vid)
                ast = variorum_ast.build_piece_ast(
                    piece["id"], lines, enricher=variorum_ast.Enricher(enabled=False), source=source)
            except Exception as e:  # a source the builder cannot read is itself a defect
                problems.append(f"{vid}: cannot build AST: {e}")
                continue
            problems += [f"{vid}: {e}" for e in validate_coord.validate_ast(ast)]
    return problems


def verify_translations(root: Path) -> list[str]:
    """Contributor translation files (source/translations/) are valid and the reader
    sidecar (site/data/translations.json) is generated from exactly them (JHW #227)."""
    if not (root / "tools" / "translations.py").is_file() or not (root / "source" / "canonical.json").is_file():
        return []
    _ensure_tools_path(root)
    import translations
    return translations.check_sidecar(root)


def verify_discourse(root: Path) -> list[str]:
    """The discourse section (site/discourse/) is built from exactly the declared methods and
    valid entries in source/discourse/, and no poem page references it (JHW #269)."""
    if not (root / "tools" / "discourse.py").is_file() or not (root / "source" / "discourse").is_dir():
        return []
    _ensure_tools_path(root)
    import discourse
    return discourse.check(root)


def verify_dates(root: Path) -> list[str]:
    """The one computed date range of every piece (site/data/dates.json) is in step with its
    evidence: the set estimate, source/chronology.json and the confirmed witnesses (JHW #284)."""
    if not (root / "tools" / "date_range.py").is_file():
        return []
    _ensure_tools_path(root)
    import date_range
    return date_range.check(root)


def verify_witnesses(root: Path) -> list[str]:
    """The witness register (source/witnesses.json) is valid and the reader sidecar
    (site/data/witnesses.json) is generated from exactly its confirmed records (JHW #268)."""
    if not (root / "tools" / "witnesses.py").is_file() or not (root / "source" / "witnesses.json").is_file():
        return []
    _ensure_tools_path(root)
    import witnesses
    return witnesses.check(root)


def verify_corrections(root: Path) -> list[str]:
    """The author's corrections log (source/corrections/) is valid and append-only, and the source, reader
    data, card measurements, card index, editions and search index all show its readings (JHW #279)."""
    if not (root / "tools" / "corrections.py").is_file() or not (root / "source" / "canonical.json").is_file():
        return []
    _ensure_tools_path(root)
    import corrections
    return corrections.check(root)


def verify_uncertain_readings(root: Path) -> list[str]:
    """Every uncertain or illegible reading in the transcriptions uses the one marking,
    [[?]] or [[? reading]] (docs/uncertain-readings.md, JHW #280)."""
    if not (root / "tools" / "uncertain_readings.py").is_file():
        return []
    _ensure_tools_path(root)
    import uncertain_readings
    return uncertain_readings.check(root)


def verify_notebook_map(root: Path) -> list[str]:
    """The notebook map (docs/notebooks/) equals a fresh build from the repository's records (JHW #285)."""
    if not (root / "tools" / "notebook_map.py").is_file() or not (root / "docs" / "notebooks").is_dir():
        return []
    _ensure_tools_path(root)
    import notebook_map
    return notebook_map.check(root)


def verify_posting_log(root: Path) -> list[str]:
    """The facsimile posting record (release/facsimile/posted.json) and, where the git-ignored
    package folder release/posts/ exists, no two packages in one slot and no posted package
    rebuilt (JHW #250)."""
    if not (root / "tools" / "posting_log.py").is_file() or not (root / "source" / "canonical.json").is_file():
        return []
    _ensure_tools_path(root)
    import posting_log
    order = json.loads((root / "source" / "canonical.json").read_text(encoding="utf-8"))["order"]["pages"]
    try:
        found = posting_log.check(root, root / "release" / "posts", 2, order)
        # a day after today anywhere in the record: a piece not yet released
        return found + posting_log.future_problems(posting_log.load_posted(root))
    except ValueError as e:
        return [str(e)]


def verify_cadence(root: Path) -> list[str]:
    """The author's posting cadence (release/facsimile/cadence.json, versforms.cadence.v1) is every
    value null or every value present and valid (JHW #411)."""
    if not (root / "tools" / "facsimile_batch.py").is_file() or not (root / "release" / "facsimile").is_dir():
        return []
    _ensure_tools_path(root)
    import facsimile_batch
    return facsimile_batch.check_record(root)


def verify_reader_judgements(root: Path) -> list[str]:
    """Readers' judgements (release/facsimile/reader-judgements.json, #421): the schema, numbering,
    pages, vocabulary and dates, and that the change only appended to origin/main's record."""
    if not (root / "tools" / "reader_judgements.py").is_file():
        return []
    _ensure_tools_path(root)
    import reader_judgements
    return reader_judgements.check(root, report=lambda note: print(f"reader judgements: {note}"))


def run_references(root: Path) -> int:
    refs = site_references(root) | studio_references(root)
    missing = sorted(r for r in refs if not (root / r).is_file())
    for r in missing:
        print(f"MISSING  {r}")
    print(f"references: {len(refs)} checked, {len(missing)} missing")
    return len(missing)


def run_checksums(root: Path) -> int:
    problems = 0
    if (root / "MANIFEST.sha256").exists():
        print("LEGACY   MANIFEST.sha256  (the manifest is sharded under manifest/; run --write)")
        problems += 1
    recorded, shard_problems = read_manifest(root)
    for p in shard_problems:
        print(p)
    problems += len(shard_problems)
    if recorded is not None:
        current = {rel.as_posix() for rel in tracked_files(root)}
        for rel, digest in recorded.items():
            path = root / rel
            if not path.is_file():
                print(f"GONE     {rel}")
                problems += 1
            elif sha256(path) != digest:
                print(f"CHANGED  {rel}")
                problems += 1
        new_files = sorted(current - recorded.keys())
        for rel in new_files:
            print(f"NEW      {rel}  (run --write after review)")
        problems += len(new_files)  # a content file the manifest omits is not covered by the integrity check
        print(f"checksums: {len(recorded)} recorded")
    else:
        print("no manifest/ yet (run --write)")
    return problems


def run_image_tiers(root: Path) -> int:
    image_problems = verify_images_manifest(root)
    for p in image_problems:
        print(f"IMAGES  {p}")
    print(f"image tiers: {len(image_problems)} problem(s)")
    return len(image_problems)


def run_crop_tier(root: Path) -> int:
    crop_problems = verify_crops_manifest(root)
    for p in crop_problems:
        print(f"CROPS   {p}")
    print(f"crop tier: {len(crop_problems)} problem(s)")
    return len(crop_problems)


def run_size_tier(root: Path) -> int:
    size_problems = verify_sizes_manifest(root)
    for p in size_problems:
        print(f"SIZES   {p}")
    print(f"size tier: {len(size_problems)} problem(s)")
    return len(size_problems)


def run_size_budget(root: Path) -> int:
    if not (root / "tools" / "size_budget.py").is_file() or not (root / "tools" / "size-budget.json").is_file():
        print("size budget: tools/size_budget.py or its baseline absent, skipped")  # a synthetic tree (a test fixture)
        return 0
    _ensure_tools_path(root)
    import size_budget  # repository weight against tools/size-budget.json (#643); caps in docs/performance.md
    try:
        base = size_budget.load_baseline(root)
    except size_budget.Stop as e:
        print(f"SIZE  {e}")  # a broken baseline fails the gate; it must not disable enforcement
        return 1
    try:
        sizes = size_budget.tracked_sizes(root)
    except size_budget.Stop as e:
        print(f"note: size budget skipped: {e}")  # not a git checkout: nothing to measure
        return 0
    problems, notes = size_budget.check(sizes, base)
    for note in notes:
        print(f"note: {note}")
    for problem in problems:
        print(f"SIZE  {problem}")
    print(f"size budget: {len(problems)} problem(s)")
    return len(problems)


def run_third_party(root: Path) -> int:
    if not (root / "tools" / "third_party.py").is_file() or not (root / "release" / "third-party.json").is_file():
        print("third party: tools/third_party.py or its registry absent, skipped")  # a synthetic tree (a test fixture)
        return 0
    _ensure_tools_path(root)
    import third_party  # registry rules and the generated docs/third-party.md (#693); the build audit is tests/test_third_party.py
    problems = third_party.run_registry_check(root)
    for p in problems:
        print(p)
    print(f"third party: {len(problems)} problem(s)")
    return len(problems)


def run_lint(root: Path) -> int:
    if not (root / "tools" / "lint.py").is_file():
        print("lint: tools/lint.py absent, skipped")  # a synthetic tree (a test fixture) without the tool
        return 0
    _ensure_tools_path(root)
    import lint  # static lint of the repository's own Python and JavaScript (#641); exceptions in tools/lint_allow.txt
    lines, notes = lint.run(root)
    for note in notes:
        print(f"note: {note}")
    for line in lines:
        print(f"LINT  {line}")
    print(f"lint: {len(lines)} problem(s)")
    return len(lines)


def run_silent_launches(root: Path) -> int:
    _ensure_tools_path(root)
    from silent_launch_lint import scan  # no run may make a sound: every browser launch goes through the helper
    bare = scan(root)
    for item in bare:
        print(f"BARE LAUNCH  {item}  (use tools/silent_browser.cjs: silentLaunch / silentChromeArgs)")
    print(f"silent launches: {len(bare)} bare")
    return len(bare)


def run_variorum_coordinates(root: Path) -> int:
    coord_problems = verify_variorum_coordinates(root)
    for p in coord_problems:
        print(f"COORDS  {p}")
    print(f"variorum coordinates: {len(coord_problems)} problem(s)")
    return len(coord_problems)


def run_translations(root: Path) -> int:
    translation_problems = verify_translations(root)
    for p in translation_problems:
        print(f"TRANSL  {p}")
    print(f"translations: {len(translation_problems)} problem(s)")
    return len(translation_problems)


def run_discourse(root: Path) -> int:
    discourse_problems = verify_discourse(root)
    for p in discourse_problems:
        print(f"DISCOURSE {p}")
    print(f"discourse: {len(discourse_problems)} problem(s)")
    return len(discourse_problems)


def run_witnesses(root: Path) -> int:
    witness_problems = verify_witnesses(root)
    for p in witness_problems:
        print(f"WITNESS {p}")
    print(f"witnesses: {len(witness_problems)} problem(s)")
    return len(witness_problems)


def run_corrections(root: Path) -> int:
    correction_problems = verify_corrections(root)
    for p in correction_problems:
        print(f"CORRECT {p}")
    print(f"corrections: {len(correction_problems)} problem(s)")
    return len(correction_problems)


def run_date_ranges(root: Path) -> int:
    date_problems = verify_dates(root)
    for p in date_problems:
        print(f"DATES   {p}")
    print(f"date ranges: {len(date_problems)} problem(s)")
    return len(date_problems)


def run_uncertain_readings(root: Path) -> int:
    mark_problems = verify_uncertain_readings(root)
    for p in mark_problems:
        print(f"MARK    {p}")
    print(f"uncertain readings: {len(mark_problems)} problem(s)")
    return len(mark_problems)


def run_notebook_map(root: Path) -> int:
    map_problems = verify_notebook_map(root)
    for p in map_problems:
        print(f"NBMAP   {p}")
    print(f"notebook map: {len(map_problems)} problem(s)")
    return len(map_problems)


def run_posting_log(root: Path) -> int:
    log_problems = verify_posting_log(root)
    for p in log_problems:
        print(f"POSTLOG {p}")
    print(f"posting log: {len(log_problems)} problem(s)")
    return len(log_problems)


def run_cadence(root: Path) -> int:
    cadence_problems = verify_cadence(root)
    for p in cadence_problems:
        print(f"CADENCE {p}")
    print(f"cadence: {len(cadence_problems)} problem(s)")
    return len(cadence_problems)


def run_reader_judgements(root: Path) -> int:
    reader_problems = verify_reader_judgements(root)
    for p in reader_problems:
        print(f"READERS {p}")
    print(f"reader judgements: {len(reader_problems)} problem(s)")
    return len(reader_problems)


def run_prosody(root: Path) -> int:
    # the single source of every page's prosody (#256): present, well-formed, current.
    # A checkout without the canonical source (a scratch fixture) has no pages to measure.
    prosody_problems = []
    if (root / "source" / "canonical.json").is_file() and (root / "tools" / "prosody.py").is_file():
        _ensure_tools_path(root)
        import prosody
        prosody_problems = prosody.run_check(root)
    for p in prosody_problems:
        print(f"PROSODY {p}  (python3 tools/prosody.py write)")
    print(f"prosody: {len(prosody_problems)} problem(s)")
    return len(prosody_problems)


def run_pronunciation(root: Path) -> int:
    # the voice-audio pronunciation summary (#35 Phase 3): present, well-formed, current with the
    # transcription and the author's pronunciations.
    pron_problems = []
    if (root / "source" / "canonical.json").is_file() and (root / "tools" / "pronunciation.py").is_file():
        _ensure_tools_path(root)
        import pronunciation
        pron_problems = pronunciation.run_check(root)
    for p in pron_problems:
        print(f"PRONUNCIATION {p}  (python3 tools/pronunciation.py write)")
    print(f"pronunciation: {len(pron_problems)} problem(s)")
    return len(pron_problems)


def run_docs_links(root: Path) -> int:
    # relative links and anchors in the docs, and the chat records' names, rows and sections (#499).
    docs_problems = []
    if (root / "tools" / "docs_links.py").is_file():
        _ensure_tools_path(root)
        import docs_links
        docs_problems = docs_links.run_check(root)
    for p in docs_problems:
        print(f"DOCS    {p}  (python3 tools/docs_links.py)")
    print(f"docs links: {len(docs_problems)} problem(s)")
    return len(docs_problems)


def run_committee(root: Path) -> int:
    # the thesis committee (#203): eleven seats, their prompts, and any dossier's operator profile.
    committee_problems = []
    if (root / "tools" / "committee.py").is_file():
        _ensure_tools_path(root)
        import committee
        committee_problems = committee.run_check(root)
    for p in committee_problems:
        print(f"COMMITTEE {p}  (python3 tools/committee.py check)")
    print(f"committee: {len(committee_problems)} problem(s)")
    return len(committee_problems)


def run_tools_index(root: Path) -> int:
    # the generated tools index (#500): docs/tools.md is fresh and every tool has a header.
    tools_problems = []
    if (root / "tools" / "tools_index.py").is_file():
        _ensure_tools_path(root)
        import tools_index
        tools_problems = tools_index.run_check(root)
    for p in tools_problems:
        print(f"TOOLS {p}")
    print(f"tools index: {len(tools_problems)} problem(s)")
    return len(tools_problems)


def run_asset_graph(root: Path) -> int:
    # Asset graph of the public build (#691): the empty release and a fixture release are built to temporary
    # directories; nothing dangles, nothing ships unasked. Minimal fixtures lack the tool or the builder: skip.
    problems = 0
    if (root / "tools" / "asset_graph_check.py").is_file() and (root / "tools" / "build_public.py").is_file():
        _ensure_tools_path(root)
        import asset_graph_check
        try:
            problems = asset_graph_check.run_fixture()
        except (RuntimeError, OSError) as e:
            print(f"ASSET-GRAPH could not run: {e}  (python3 tools/asset_graph_check.py --fixture)")
            problems = 1
    print(f"asset graph: {problems} problem(s)")
    return problems


def run_html_lint(root: Path) -> int:
    # HTML validity (#679): structure, unique ids, references and document accessibility metadata.
    # Minimal fixtures copy check.py alone; skip only where the tool file is absent.
    problems = []
    pages = 0
    if (root / "tools" / "html_lint.py").is_file():
        _ensure_tools_path(root)
        import html_lint
        problems = html_lint.run_check(root)
        pages = len(html_lint.html_paths(root)) + len(html_lint.generated_pages(root))
    for problem in problems:
        print(f"HTML {problem}")
    print(f"html lint: {pages} page(s), {len(problems)} problem(s)")
    return len(problems)


def run_test_inventory(root: Path) -> int:
    # every tool in tools/ has a test that imports or runs it, or a reasoned entry in the allow list (#680)
    problems = []
    if (root / "tools" / "test_inventory.py").is_file():
        _ensure_tools_path(root)
        import test_inventory
        problems = test_inventory.run_check(root)
    for p in problems:
        print(f"TEST-INVENTORY {p}")
    print(f"test inventory: {len(problems)} problem(s)")
    return len(problems)


def run_origin_audit_allow(root: Path) -> int:
    # The origin audit's allow list (#698): well-formed, every entry reasoned, never above its recorded ceiling.
    problems = []
    if (root / "tools" / "origin_audit.py").is_file():
        _ensure_tools_path(root)
        import origin_audit
        try:
            entries, ceiling = origin_audit.load_allow(root / "tools" / "origin-audit-allow.json")
            problems = origin_audit.allow_problems(entries, ceiling)
        except origin_audit.AuditError as exc:
            problems = [str(exc)]
    for p in problems:
        print(f"ORIGIN-AUDIT {p}")
    print(f"origin audit allow list: {len(problems)} problem(s)")
    return len(problems)


def run_secret_scan(root: Path) -> int:
    # credentials, private keys and custody-separated paths in tracked files (#756); matches are never printed.
    if not (root / "tools" / "secret_scan.py").is_file():
        print("secret scan: tools/secret_scan.py absent, skipped")  # a synthetic tree (a test fixture)
        return 0
    _ensure_tools_path(root)
    import secret_scan
    try:
        lines, total = secret_scan.run_check(root)
    except secret_scan.ConfigError as e:  # a broken allow list is a fault in the gate's own config: fail
        print(f"SECRET-SCAN cannot run: {e}")
        return 1
    except secret_scan.Stop as e:
        print(f"note: secret scan skipped: {e}")  # not a git checkout: no tracked files to read
        return 0
    for line in lines:
        print(f"SECRET-SCAN {line}  (allow-list: tools/secret_scan_allow.json, with a reason)")
    print(f"secret scan: {total} match(es), {len(lines)} problem(s)")
    return len(lines)


def run_launch_status(root: Path) -> int:
    # The generated launch page (#758): docs/launch-status.md is what its evidence generates for its own "As of" day.
    if not (root / "tools" / "launch_status.py").is_file():
        print("launch status: tools/launch_status.py absent, skipped")  # a synthetic tree (a test fixture)
        return 0
    _ensure_tools_path(root)
    import launch_status
    try:
        problems = launch_status.run_check(root)
    except Exception as e:  # a broken input file must fail the gate, with its name
        problems = [f"cannot generate: {e.__class__.__name__}: {e}"]
    for p in problems:
        print(f"LAUNCH-STATUS {p}")
    print(f"launch status: {len(problems)} problem(s)")
    return len(problems)


def run_plan_sync(root: Path) -> int:
    # Project-plan section drift (#556): every one-sided section needs a recorded reason.
    # Minimal manifest fixtures copy check.py alone and carry no plan files; skip only
    # there. Where either plan exists, a missing checker is itself a problem.
    problems = []
    has_plans = (root / "docs" / "plan.md").is_file() or (root / "claude" / "plan.md").is_file()
    if (root / "tools" / "plan_sync.py").is_file():
        _ensure_tools_path(root)
        import plan_sync
        problems = plan_sync.run_check(root)
    elif has_plans:
        problems = ["tools/plan_sync.py is missing"]
    for problem in problems:
        print(f"PLAN-SYNC {problem}")
    print(f"plan sync: {len(problems)} problem(s)")
    return len(problems)


def run_intake_check(root: Path) -> int:
    # Intake tables against the registries (#719). Minimal manifest fixtures carry no intake
    # folder and no checker; skip only there.
    problems = []
    if (root / "tools" / "intake_check.py").is_file():
        _ensure_tools_path(root)
        import intake_check
        problems = intake_check.check(root)["problems"]
    elif (root / "docs" / "intake").is_dir():
        problems = ["tools/intake_check.py is missing"]
    for problem in problems:
        print(f"INTAKE {problem}")
    print(f"intake: {len(problems)} problem(s)")
    return len(problems)


def run_docs_paths(root: Path) -> int:
    # docs-paths (#522): only runs when docs_paths.py is in the checkout
    # (minimal fixtures and scratch copies don't carry it).
    if not (root / "tools" / "docs_paths.py").is_file():
        return 0
    _ensure_tools_path(root)
    import docs_paths
    problems = docs_paths.check(root)
    _, all_paths, commands = docs_paths.scan(root)
    for p in problems:
        print(f"DOCS-PATHS {p}")
    print(f"docs paths: {len(all_paths) + len(commands)} referenced paths and commands checked, "
          f"{len(problems)} problem(s)")
    return len(problems)


def run_profile(root: Path) -> int:
    # the author's profile text (#454): a report of facts; it fails only on an Instagram limit
    # breach, a public-guard finding, or a file that cannot be read. No file: nothing to check.
    profile_problems, profile_notes = [], []
    if (root / "tools" / "profile_check.py").is_file():
        _ensure_tools_path(root)
        import profile_check
        profile_problems, profile_notes = profile_check.run_check(root)
    for p in profile_problems:
        print(f"PROFILE {p}  (python3 tools/profile_check.py)")
    print(f"profile: {len(profile_problems)} problem(s)"
          + (" (no profile text yet)" if profile_notes == ["no profile text yet"] else ""))
    return len(profile_problems)


def run_workflow_audit(root: Path) -> int:
    # Workflow permissions, action pins and secret handling (#755).
    if not (root / "tools" / "workflow_audit.py").is_file():
        return 0
    _ensure_tools_path(root)
    import workflow_audit
    paths = workflow_audit.discover(root / ".github" / "workflows")
    problems = workflow_audit.audit(paths, root / "tools" / "workflow_audit_allow.json")
    for problem in problems:
        print(f"WORKFLOW-AUDIT {problem}")
    print(f"workflow audit: {len(paths)} workflow(s), {len(problems)} problem(s)")
    return len(problems)


@dataclass(frozen=True)
class CheckSpec:
    name: str
    run: object
    inputs: tuple[str, ...]


GLOBAL_INPUTS = ("tools/check.py",)

CHECKS: tuple[CheckSpec, ...] = (
    CheckSpec("references", run_references, ("site/", "studio/")),
    CheckSpec("checksums", run_checksums, ("site/", "studio/", "manifest/", "MANIFEST.sha256")),
    CheckSpec("image-tiers", run_image_tiers, ("images-manifest.json", "images/", "site/img/p/", "manifest/")),
    CheckSpec("crop-tier", run_crop_tier, ("images-crops.json", "site/img/p/", "site/img/crop/")),
    CheckSpec("size-tier", run_size_tier, ("images-sizes.json", "site/data/j.json", "site/img/p/", "site/img/p480/", "site/img/p800/")),
    CheckSpec("silent-launches", run_silent_launches, ("*.py", "*.js", "*.mjs", "*.cjs", "*.ts")),
    CheckSpec("size-budget", run_size_budget, ("*",)),
    CheckSpec("third-party", run_third_party, ("release/third-party.json", "docs/third-party.md", "tools/third_party.py")),
    CheckSpec("lint", run_lint, ("tools/", "tests/", "studio/", "studio-cf/", "site/*.js", "site/*.mjs", "site/*.cjs")),
    CheckSpec("workflow-audit", run_workflow_audit, (".github/workflows/", "tools/workflow_audit.py", "tools/workflow_audit_allow.json")),
    CheckSpec("variorum-coordinates", run_variorum_coordinates, ("source/canonical.json", "tools/variorum_ast.py", "tools/validate_coord.py")),
    CheckSpec("translations", run_translations, ("source/canonical.json", "site/data/j.json", "source/translations/", "site/data/translations.json", "tools/translations.py")),
    CheckSpec("discourse", run_discourse, ("source/canonical.json", "source/discourse/", "site/discourse/", "site/index.html", "site/edition/", "tools/discourse.py")),
    CheckSpec("witnesses", run_witnesses, ("source/witnesses.json", "site/data/witnesses.json", "site/data/j.json", "tools/witnesses.py")),
    CheckSpec(
        "corrections",
        run_corrections,
        (
            "source/corrections/", "source/canonical.json", "source/prosody/", "source/witnesses.json",
            "source/chronology.json", "site/data/", "site/edition/", "site/img/", "studio/data/review.json",
            "release/facsimile/", "release/public.json", "tools/corrections.py", "tools/source_foundation.py",
            "tools/prosody.py", "tools/build_edition.py", "tools/search_index.py", "tools/card_fields.py",
            "tools/date_range.py", "tools/witnesses.py", "tools/release_list.py", "tools/facsimile_gate.py",
            "tools/facsimile_post.py", "tools/posting_log.py", "tools/permanent_ids.py", "tools/tag_set.py",
            "tools/source_fingerprint.py", "tools/release_canonical.py", "tools/release_contract.py",
        ),
    ),
    CheckSpec(
        "date-ranges",
        run_date_ranges,
        (
            "site/data/dates.json", "site/data/j.json", "release/facsimile/set-C.json",
            "source/chronology.json", "source/witnesses.json", "tools/date_range.py",
            "tools/card_fields.py", "tools/witnesses.py",
        ),
    ),
    CheckSpec("uncertain-readings", run_uncertain_readings, ("source/canonical.json", "studio/data/review.json", "site/data/j.json", "tools/uncertain_readings.py")),
    CheckSpec(
        "notebook-map",
        run_notebook_map,
        (
            "docs/notebooks/", "release/facsimile/", "release/public.json", "source/canonical.json",
            "studio/data/review.json", "site/data/ids.json", "site/data/pools.json", "site/data/cards.json",
            "site/img/p/", "site/img/m/", "tools/notebook_map.py", "tools/facsimile_gate.py",
            "tools/prosody.py", "tools/release_list.py",
        ),
    ),
    CheckSpec("posting-log", run_posting_log, ("release/facsimile/posted.json", "release/posts/", "source/canonical.json", "tools/posting_log.py", "tools/release_list.py")),
    CheckSpec("cadence", run_cadence, ("release/facsimile/cadence.json", "tools/facsimile_batch.py")),
    CheckSpec("reader-judgements", run_reader_judgements, ("release/facsimile/reader-judgements.json", "schemas/reader-judgements.schema.json", "source/canonical.json", "tools/reader_judgements.py", "tools/card_fields.py")),
    CheckSpec("docs-links", run_docs_links, ("README.md", "CLAUDE.md", "docs/", "tools/docs_links.py", "tools/docs_links_allow.txt")),
    CheckSpec("prosody", run_prosody, ("source/canonical.json", "source/prosody/", "tools/prosody.py")),
    CheckSpec("pronunciation", run_pronunciation, ("source/canonical.json", "audio_build/pronunciation/", "tools/pronunciation.py", "tools/prosody.py")),
    CheckSpec("committee", run_committee, ("docs/committee/", "schemas/operator-profile.v1.schema.json", "tools/committee.py")),
    CheckSpec("tools-index", run_tools_index, ("tools/", "docs/")),
    CheckSpec("html", run_html_lint, ("site/", "studio/index.html", "tools/html_lint.py", "tools/build_public.py")),
    CheckSpec(
        "asset-graph",
        run_asset_graph,
        (
            "site/", "release/public.json", "source/", "studio/data/", "images-manifest.json",
            "tools/asset_graph_check.py", "tools/asset_graph_allow.json", "tools/build_public.py",
            "tools/cite.py", "tools/feeds.py", "tools/share_cards.py", "tools/short_links.py", "tools/web_app.py",
            "tests/fixtures/image-audit-release.json",
        ),
    ),
    CheckSpec("test-inventory", run_test_inventory, ("tools/", "tests/")),
    CheckSpec("origin-audit-allow", run_origin_audit_allow, ("tools/origin_audit.py", "tools/origin-audit-allow.json")),
    CheckSpec("secret-scan", run_secret_scan, ("*",)),
    CheckSpec(
        "launch-status",
        run_launch_status,
        ("docs/launch-status.md", "docs/launch-status/", "docs/decisions.md", "docs/asks.md", "release/facsimile/",
         "release/profile/", "release/press/", "tools/launch_status.py", "tools/posting_gap.py", "tools/release_list.py",
         "tools/profile_check.py"),
    ),
    CheckSpec("plan-sync", run_plan_sync, ("docs/plan.md", "claude/plan.md", "tools/plan_sync.py", "tools/plan_sync_allow.json")),
    CheckSpec(
        "intake",
        run_intake_check,
        ("docs/intake/", "tools/intake_check.py", "source/canonical.json", "site/data/ids.json",
         "docs/sigla.md", "docs/witnesses.md"),
    ),
    CheckSpec("docs-paths", run_docs_paths, ("docs/", "CLAUDE.md", "TEST_INFRA.md", "TEST_READY.md", "tools/")),
    CheckSpec(
        "profile",
        run_profile,
        (
            "release/profile/", "README.md", "studio/notes.html", "source/canonical.json", "site/data/j.json",
            "studio/data/review.json", "release/public.json", "release/facsimile/posted.json",
            "tools/profile_check.py", "tools/public_guard.py", "tools/feeds.py",
            "tools/facsimile_gate.py", "tools/match_witnesses.py",
        ),
    ),
)
CHECKS_BY_NAME = {c.name: c for c in CHECKS}


def _normalize_rel(path: str) -> str:
    rel = path.replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    return rel.lstrip("/")


def input_matches(path: str, pattern: str) -> bool:
    """True when relative repository path `path` matches declared input `pattern`."""
    rel = _normalize_rel(path)
    if not rel:
        return False
    if pattern == "*":
        return True
    if pattern.endswith("/"):
        return rel.startswith(pattern)
    if pattern.startswith("*."):
        return rel.endswith(pattern[1:])
    if "*" in pattern or "?" in pattern or "[" in pattern:
        return fnmatch.fnmatchcase(rel, pattern)
    return rel == pattern


def select_changed_checks(changed_paths, checks=CHECKS, root: Path | None = None) -> list[CheckSpec]:
    """Checks whose declared inputs intersect `changed_paths` (all checks on GLOBAL_INPUTS).

    With `root`, docs-paths is also selected when a changed path is one the docs
    reference (a documented file deleted or renamed without editing the docs)."""
    normalized = [_normalize_rel(p) for p in changed_paths if _normalize_rel(p)]
    if any(input_matches(p, pat) for p in normalized for pat in GLOBAL_INPUTS):
        return list(checks)
    selected = [
        c for c in checks
        if any(input_matches(p, pat) for p in normalized for pat in c.inputs)
    ]
    if root is not None and normalized:
        dp = next((c for c in checks if c.name == "docs-paths"), None)
        if dp is not None and dp not in selected and (root / "tools" / "docs_paths.py").is_file():
            _ensure_tools_path(root)
            import docs_paths
            if docs_paths.touches_documented_path(root, normalized):
                selected = [c for c in checks if c in selected or c is dp]
    # A changed Markdown file may be the target of a link or anchor in a document that did
    # not change, and a deleted or renamed documented path can break a link: run docs-links.
    dl = next((c for c in checks if c.name == "docs-links"), None)
    if (dl is not None and dl not in selected and root is not None and normalized
            and (root / "tools" / "docs_links.py").is_file()):
        _ensure_tools_path(root)
        import docs_links
        if docs_links.touches_link_target(root, normalized):
            selected = [c for c in checks if c in selected or c is dl]
    if dl is not None and dl not in selected and (
            any(p.endswith(".md") for p in normalized)
            or any(c.name == "docs-paths" for c in selected)):
        selected = [c for c in checks if c in selected or c is dl]
    return selected


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True)


def changed_files_against_merge_base(root: Path, base_ref: str | None = None) -> tuple[list[str] | None, str]:
    """Return (changed_paths, base_label) from `git diff --name-only` vs merge base plus untracked files.

    Returns (None, reason) when git or a merge base is unavailable (caller fails safe by running all checks).
    Raises ValueError when an explicit `base_ref` is invalid.
    """
    try:
        if base_ref is not None:
            r = _git(root, "merge-base", "HEAD", base_ref)
            if r.returncode == 0 and r.stdout.strip():
                base_sha = r.stdout.decode("utf-8", "replace").strip()
                label = f"merge-base with {base_ref}"
            else:
                r2 = _git(root, "rev-parse", "--verify", "--quiet", base_ref + "^{commit}")
                if r2.returncode == 0 and r2.stdout.strip():
                    base_sha = r2.stdout.decode("utf-8", "replace").strip()
                    label = base_ref
                else:
                    raise ValueError(f"base {base_ref!r} is not a valid commit")
        else:
            base_sha = None
            label = ""
            for ref in ("origin/main", "main"):
                r = _git(root, "merge-base", "HEAD", ref)
                if r.returncode == 0 and r.stdout.strip():
                    base_sha = r.stdout.decode("utf-8", "replace").strip()
                    label = f"merge-base with {ref}"
                    break
            if base_sha is None:
                # no origin/main or main merge base (single-branch or shallow clone): fail safe, run everything
                return None, "no merge base with origin/main or main"

        diff = _git(root, "diff", "--name-only", "--no-renames", "-z", base_sha)
        if diff.returncode != 0:
            err = diff.stderr.decode("utf-8", "replace").strip() or f"exit {diff.returncode}"
            return None, f"git diff failed ({err})"
        paths = {p for p in diff.stdout.decode("utf-8", "replace").split("\0") if p}

        untracked = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
        if untracked.returncode == 0:
            paths.update(p for p in untracked.stdout.decode("utf-8", "replace").split("\0") if p)
        return sorted(paths), label
    except (OSError, subprocess.SubprocessError) as e:
        if base_ref is not None:
            raise ValueError(f"cannot resolve base {base_ref!r}: {e}") from e
        return None, f"git unavailable ({e})"


def timed(fn, *args, clock=time.monotonic):
    """Call fn(*args); return (its result, seconds elapsed by `clock`). A test passes a fake clock (issue #760)."""
    t0 = clock()
    result = fn(*args)
    return result, clock() - t0


def run_gate_timing(root: Path, timings, full_run: bool, show: bool = False, write: bool = False) -> int:
    """Compare the elapsed seconds of each step that ran (timings: [(seconds, name)]) with tools/gate-time-budget.json
    (issue #760). Prints the table with --timings, and with --write-timings refreshes measured_s. Returns the problem count."""
    if not (root / "tools" / "gate_timing.py").exists():
        return 0  # a synthetic tree (a test fixture) without the budget module; the repository itself always has it
    _ensure_tools_path(root)
    import gate_timing
    steps = [(name, secs) for secs, name in timings]
    try:
        data = gate_timing.load(root)
    except ValueError as e:
        print(f"gate timing: {e}")
        return 1
    found = gate_timing.validate(data) + gate_timing.assess("checks", steps, data)
    if full_run:
        found += gate_timing.stale("checks", [c.name for c in CHECKS], data)
    if show:
        print("timings (slowest first):")
        for secs, name in sorted(timings, key=lambda item: (-item[0], item[1])):
            print(f"  {secs:7.3f}s  {name}")
        print(f"total: {sum(s for _, s in steps):.3f}s ({len(steps)} check(s))")
        print("budget use (largest share first):")
        for line in gate_timing.table("checks", steps, data)[:10]:
            print(line)
    if write:
        print(f"gate timing: refreshed measured_s for {gate_timing.write_measured(root, 'checks', steps)} step(s)")
    for p in found:
        print(f"GATE-TIMING {p}")
    print(f"gate timing: {len(found)} problem(s)")
    return len(found)


def _parse_only_names(values: list[str]) -> list[str]:
    names = []
    for raw in values:
        for part in raw.split(","):
            name = part.strip()
            if not name:
                raise ValueError("empty check name in --only")
            if name not in CHECKS_BY_NAME:
                valid = ", ".join(c.name for c in CHECKS)
                raise ValueError(f"unknown check {name!r}; valid checks (see --list): {valid}")
            if name not in names:
                names.append(name)
    return names


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="rewrite manifest/ shards from the current tree")
    ap.add_argument("--list", action="store_true", help="list available checks and their declared inputs")
    ap.add_argument("--only", action="append", default=[], metavar="NAME[,NAME]",
                    help="run only the named check(s) (comma-separated or repeatable)")
    ap.add_argument("--timings", action="store_true", help="print elapsed seconds per check, slowest first")
    ap.add_argument("--write-timings", action="store_true",
                    help="author-run: after the run, refresh measured_s in tools/gate-time-budget.json (budgets are never rewritten)")
    ap.add_argument("--changed", action="store_true",
                    help="run only checks whose declared inputs changed since the git merge base")
    ap.add_argument("--base", default=None, metavar="REF",
                    help="git ref to compare against with --changed (default: origin/main, else main)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2

    if args.write and (args.list or args.only or args.changed or args.timings or args.write_timings or args.base is not None):
        print("--write cannot be combined with --list, --only, --changed, --timings, --write-timings or --base", file=sys.stderr)
        return 2
    if args.list and (args.only or args.changed or args.timings or args.write_timings or args.base is not None):
        print("--list cannot be combined with --only, --changed, --timings, --write-timings or --base", file=sys.stderr)
        return 2
    if args.base is not None and not args.changed:
        print("--base requires --changed", file=sys.stderr)
        return 2

    try:
        only_names = _parse_only_names(args.only) if args.only else None
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    if args.list:
        for c in CHECKS:
            print(f"{c.name:<22} {', '.join(c.inputs)}")
        return 0

    conflicts = record_conflicts(ROOT)
    if conflicts:
        for rel, line_no in conflicts:
            print(f"CONFLICT {rel}:{line_no}")
        print(f"{len(conflicts)} unresolved merge marker(s) in project records")
        return 1
    if args.write:
        n = write_manifest(ROOT, tracked_files(ROOT))
        print(f"wrote {n} entries to manifest/")
        return 0

    selected = list(CHECKS)
    if args.changed:
        try:
            changed, label = changed_files_against_merge_base(ROOT, args.base)
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        if changed is None:
            print(f"changed: {label}; running all {len(CHECKS)} check(s)")
        else:
            selected = select_changed_checks(changed, selected, ROOT)
            if selected:
                print(f"changed: {len(changed)} file(s) changed since {label}; "
                      f"running {len(selected)} of {len(CHECKS)} check(s): {', '.join(c.name for c in selected)}")
            else:
                print(f"changed: {len(changed)} file(s) changed since {label}; 0 check(s) selected")

    if only_names is not None:
        only_set = set(only_names)
        selected = [c for c in selected if c.name in only_set]

    problems = 0
    timings = []
    for spec in selected:
        found, secs = timed(spec.run, ROOT)
        problems += found
        timings.append((secs, spec.name))

    problems += run_gate_timing(ROOT, timings, full_run=only_names is None and not args.changed,
                                show=args.timings, write=args.write_timings)

    print("OK" if problems == 0 else f"{problems} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
