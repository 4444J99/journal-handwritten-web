#!/usr/bin/env python3
"""Integrity check for the repository.

Verifies that every image the two pages ask for is present, and that every
file still matches the checksum recorded in the manifest.

    python3 tools/check.py            # check references + checksums
    python3 tools/check.py --write    # rewrite the manifest from the current tree

The manifest is sharded: one file per content file, at manifest/<path>.sha256,
holding the single `sha256sum` line for that path (JHW #241). A change to one
content file therefore touches exactly one manifest shard, so two pull requests
can only collide in the manifest where they already collide in the content.
The legacy single file MANIFEST.sha256 must not exist; --write removes it.

Exit status is non-zero on any missing file, any content file that is not in
the manifest, any checksum mismatch, or any malformed, misplaced or stale shard.
"""
import hashlib
import json
import re
import sys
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


def record_conflicts():
    """Catch unresolved normal/diff3 markers in the shared integration records."""
    found = []
    for rel in PROJECT_RECORDS:
        path = ROOT / rel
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


def tracked_files():
    for d in CONTENT_DIRS:
        for p in sorted((ROOT / d).rglob("*")):
            if p.is_file() and p.name not in IGNORED_NAMES:
                yield p.relative_to(ROOT)


def site_references():
    """Files the merged piece (site/) loads, derived from site/data/j.json."""
    data = json.loads((ROOT / "site/data/j.json").read_text())
    refs = {"site/index.html", "site/data/j.json"}
    # JHW #29: the handwriting font is a separate cached file referenced from
    # @font-face, and the offline service worker is registered by the page.
    # Both are load-bearing, so derive them from the page instead of assuming
    # they exist in every tree that runs this check.
    html = (ROOT / "site/index.html").read_text()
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


def studio_references():
    """Files the review studio loads. Full scans and spreads are shared with site/."""
    data = json.loads((ROOT / "studio/data/review.json").read_text())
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


def verify_variorum_coordinates(root: Path) -> list[str]:
    """Every version in source/canonical.json must yield an AST whose coordinates pass
    tools/validate_coord.py (JHW #198). Built without the optional NLP stack, so a bare
    checkout runs the same gate as a full environment: coordinates depend only on the text."""
    canonical = root / "source" / "canonical.json"
    if not canonical.is_file():
        return []
    sys.path.insert(0, str(root / "tools"))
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
    sys.path.insert(0, str(root / "tools"))
    import translations
    return translations.check_sidecar(root)


def verify_discourse(root: Path) -> list[str]:
    """The discourse section (site/discourse/) is built from exactly the declared methods and
    valid entries in source/discourse/, and no poem page references it (JHW #269)."""
    if not (root / "tools" / "discourse.py").is_file() or not (root / "source" / "discourse").is_dir():
        return []
    sys.path.insert(0, str(root / "tools"))
    import discourse
    return discourse.check(root)


def verify_dates(root: Path) -> list[str]:
    """The one computed date range of every piece (site/data/dates.json) is in step with its
    evidence: the set estimate, source/chronology.json and the confirmed witnesses (JHW #284)."""
    if not (root / "tools" / "date_range.py").is_file():
        return []
    sys.path.insert(0, str(root / "tools"))
    import date_range
    return date_range.check(root)


def verify_witnesses(root: Path) -> list[str]:
    """The witness register (source/witnesses.json) is valid and the reader sidecar
    (site/data/witnesses.json) is generated from exactly its confirmed records (JHW #268)."""
    if not (root / "tools" / "witnesses.py").is_file() or not (root / "source" / "witnesses.json").is_file():
        return []
    sys.path.insert(0, str(root / "tools"))
    import witnesses
    return witnesses.check(root)


def verify_corrections(root: Path) -> list[str]:
    """The author's corrections log (source/corrections/) is valid and append-only, and the source, reader
    data, card measurements, card index, editions and search index all show its readings (JHW #279)."""
    if not (root / "tools" / "corrections.py").is_file() or not (root / "source" / "canonical.json").is_file():
        return []
    sys.path.insert(0, str(root / "tools"))
    import corrections
    return corrections.check(root)


def verify_uncertain_readings(root: Path) -> list[str]:
    """Every uncertain or illegible reading in the transcriptions uses the one marking,
    [[?]] or [[? reading]] (docs/uncertain-readings.md, JHW #280)."""
    if not (root / "tools" / "uncertain_readings.py").is_file():
        return []
    sys.path.insert(0, str(root / "tools"))
    import uncertain_readings
    return uncertain_readings.check(root)


def verify_notebook_map(root: Path) -> list[str]:
    """The notebook map (docs/notebooks/) equals a fresh build from the repository's records (JHW #285)."""
    if not (root / "tools" / "notebook_map.py").is_file() or not (root / "docs" / "notebooks").is_dir():
        return []
    sys.path.insert(0, str(root / "tools"))
    import notebook_map
    return notebook_map.check(root)


def verify_posting_log(root: Path) -> list[str]:
    """The facsimile posting record (release/facsimile/posted.json) and, where the git-ignored
    package folder release/posts/ exists, no two packages in one slot and no posted package
    rebuilt (JHW #250)."""
    if not (root / "tools" / "posting_log.py").is_file() or not (root / "source" / "canonical.json").is_file():
        return []
    sys.path.insert(0, str(root / "tools"))
    import posting_log
    order = json.loads((root / "source" / "canonical.json").read_text(encoding="utf-8"))["order"]["pages"]
    try:
        return posting_log.check(root, root / "release" / "posts", 2, order)
    except ValueError as e:
        return [str(e)]


def verify_cadence(root: Path) -> list[str]:
    """The author's posting cadence (release/facsimile/cadence.json, versforms.cadence.v1) is every
    value null or every value present and valid (JHW #411)."""
    if not (root / "tools" / "facsimile_batch.py").is_file() or not (root / "release" / "facsimile").is_dir():
        return []
    sys.path.insert(0, str(root / "tools"))
    import facsimile_batch
    return facsimile_batch.check_record(root)


def verify_reader_judgements(root: Path) -> list[str]:
    """Readers' judgements (release/facsimile/reader-judgements.json, #421): the schema, numbering,
    pages, vocabulary and dates, and that the change only appended to origin/main's record."""
    if not (root / "tools" / "reader_judgements.py").is_file():
        return []
    sys.path.insert(0, str(root / "tools"))
    import reader_judgements
    return reader_judgements.check(root, report=lambda note: print(f"reader judgements: {note}"))


def main() -> int:
    conflicts = record_conflicts()
    if conflicts:
        for rel, line_no in conflicts:
            print(f"CONFLICT {rel}:{line_no}")
        print(f"{len(conflicts)} unresolved merge marker(s) in project records")
        return 1
    if "--write" in sys.argv:
        n = write_manifest(ROOT, tracked_files())
        print(f"wrote {n} entries to manifest/")
        return 0

    problems = 0
    refs = site_references() | studio_references()
    missing = sorted(r for r in refs if not (ROOT / r).is_file())
    for r in missing:
        print(f"MISSING  {r}")
    problems += len(missing)
    print(f"references: {len(refs)} checked, {len(missing)} missing")

    if LEGACY_MANIFEST.exists():
        print("LEGACY   MANIFEST.sha256  (the manifest is sharded under manifest/; run --write)")
        problems += 1
    recorded, shard_problems = read_manifest(ROOT)
    for p in shard_problems:
        print(p)
    problems += len(shard_problems)
    if recorded is not None:
        current = {rel.as_posix() for rel in tracked_files()}
        for rel, digest in recorded.items():
            path = ROOT / rel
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

    image_problems = verify_images_manifest(ROOT)
    for p in image_problems:
        print(f"IMAGES  {p}")
    problems += len(image_problems)
    print(f"image tiers: {len(image_problems)} problem(s)")

    crop_problems = verify_crops_manifest(ROOT)
    for p in crop_problems:
        print(f"CROPS   {p}")
    problems += len(crop_problems)
    print(f"crop tier: {len(crop_problems)} problem(s)")

    size_problems = verify_sizes_manifest(ROOT)
    for p in size_problems:
        print(f"SIZES   {p}")
    problems += len(size_problems)
    print(f"size tier: {len(size_problems)} problem(s)")

    sys.path.insert(0, str(ROOT / "tools"))
    from silent_launch_lint import scan  # no run may make a sound: every browser launch goes through the helper
    bare = scan(ROOT)
    for item in bare:
        print(f"BARE LAUNCH  {item}  (use tools/silent_browser.cjs: silentLaunch / silentChromeArgs)")
    problems += len(bare)
    print(f"silent launches: {len(bare)} bare")

    coord_problems = verify_variorum_coordinates(ROOT)
    for p in coord_problems:
        print(f"COORDS  {p}")
    problems += len(coord_problems)
    print(f"variorum coordinates: {len(coord_problems)} problem(s)")

    translation_problems = verify_translations(ROOT)
    for p in translation_problems:
        print(f"TRANSL  {p}")
    problems += len(translation_problems)
    print(f"translations: {len(translation_problems)} problem(s)")

    discourse_problems = verify_discourse(ROOT)
    for p in discourse_problems:
        print(f"DISCOURSE {p}")
    problems += len(discourse_problems)
    print(f"discourse: {len(discourse_problems)} problem(s)")

    witness_problems = verify_witnesses(ROOT)
    for p in witness_problems:
        print(f"WITNESS {p}")
    problems += len(witness_problems)
    print(f"witnesses: {len(witness_problems)} problem(s)")

    correction_problems = verify_corrections(ROOT)
    for p in correction_problems:
        print(f"CORRECT {p}")
    problems += len(correction_problems)
    print(f"corrections: {len(correction_problems)} problem(s)")

    date_problems = verify_dates(ROOT)
    for p in date_problems:
        print(f"DATES   {p}")
    problems += len(date_problems)
    print(f"date ranges: {len(date_problems)} problem(s)")

    mark_problems = verify_uncertain_readings(ROOT)
    for p in mark_problems:
        print(f"MARK    {p}")
    problems += len(mark_problems)
    print(f"uncertain readings: {len(mark_problems)} problem(s)")

    map_problems = verify_notebook_map(ROOT)
    for p in map_problems:
        print(f"NBMAP   {p}")
    problems += len(map_problems)
    print(f"notebook map: {len(map_problems)} problem(s)")

    log_problems = verify_posting_log(ROOT)
    for p in log_problems:
        print(f"POSTLOG {p}")
    problems += len(log_problems)
    print(f"posting log: {len(log_problems)} problem(s)")

    cadence_problems = verify_cadence(ROOT)
    for p in cadence_problems:
        print(f"CADENCE {p}")
    problems += len(cadence_problems)
    print(f"cadence: {len(cadence_problems)} problem(s)")

    reader_problems = verify_reader_judgements(ROOT)
    for p in reader_problems:
        print(f"READERS {p}")
    problems += len(reader_problems)
    print(f"reader judgements: {len(reader_problems)} problem(s)")

    # the single source of every page's prosody (#256): present, well-formed, current.
    # A checkout without the canonical source (a scratch fixture) has no pages to measure.
    prosody_problems = []
    if (ROOT / "source" / "canonical.json").is_file() and (ROOT / "tools" / "prosody.py").is_file():
        import prosody
        prosody_problems = prosody.run_check(ROOT)
    for p in prosody_problems:
        print(f"PROSODY {p}  (python3 tools/prosody.py write)")
    problems += len(prosody_problems)
    print(f"prosody: {len(prosody_problems)} problem(s)")

    # the voice-audio pronunciation summary (#35 Phase 3): present, well-formed, current with the
    # transcription and the author's pronunciations.
    pron_problems = []
    if (ROOT / "source" / "canonical.json").is_file() and (ROOT / "tools" / "pronunciation.py").is_file():
        import pronunciation
        pron_problems = pronunciation.run_check(ROOT)
    for p in pron_problems:
        print(f"PRONUNCIATION {p}  (python3 tools/pronunciation.py write)")
    problems += len(pron_problems)
    print(f"pronunciation: {len(pron_problems)} problem(s)")

    # the thesis committee (#203): eleven seats, their prompts, and any dossier's operator profile.
    committee_problems = []
    if (ROOT / "tools" / "committee.py").is_file():
        import committee
        committee_problems = committee.run_check(ROOT)
    for p in committee_problems:
        print(f"COMMITTEE {p}  (python3 tools/committee.py check)")
    problems += len(committee_problems)
    print(f"committee: {len(committee_problems)} problem(s)")

    # the generated tools index (#500): docs/tools.md is fresh and every tool has a header.
    tools_problems = []
    if (ROOT / "tools" / "tools_index.py").is_file():
        import tools_index
        tools_problems = tools_index.run_check(ROOT)
    for p in tools_problems:
        print(f"TOOLS {p}")
    problems += len(tools_problems)
    print(f"tools index: {len(tools_problems)} problem(s)")

    # the author's profile text (#454): a report of facts; it fails only on an Instagram limit
    # breach, a public-guard finding, or a file that cannot be read. No file: nothing to check.
    profile_problems, profile_notes = [], []
    if (ROOT / "tools" / "profile_check.py").is_file():
        import profile_check
        profile_problems, profile_notes = profile_check.run_check(ROOT)
    for p in profile_problems:
        print(f"PROFILE {p}  (python3 tools/profile_check.py)")
    problems += len(profile_problems)
    print(f"profile: {len(profile_problems)} problem(s)"
          + (" (no profile text yet)" if profile_notes == ["no profile text yet"] else ""))

    # relative links and anchors in the docs, and the chat records' names, rows and sections (#499).
    docs_problems = []
    if (ROOT / "tools" / "docs_links.py").is_file():
        import docs_links
        docs_problems = docs_links.run_check(ROOT)
    for p in docs_problems:
        print(f"DOCS    {p}  (python3 tools/docs_links.py)")
    problems += len(docs_problems)
    print(f"docs links: {len(docs_problems)} problem(s)")

    print("OK" if problems == 0 else f"{problems} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
