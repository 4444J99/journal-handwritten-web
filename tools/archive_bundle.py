#!/usr/bin/env python3
"""Rebuild the private archive bundle from this repository (journal-handwritten-web #8).

The first build session produced an archive bundle (web images, plain and Markdown text,
`journal.json` with draft groups, a checksum manifest and the pages flagged for review).
Its working folder was not preserved (README, "Not in this repository yet"). This tool
rebuilds the same kind of bundle, deterministically, from what the repository holds:

    source/canonical.json     pages, blocks, lines, pieces, versions, author reviews, assets
    studio/data/review.json   piece kind and status, and the 32 visibility-flagged pages
    site/img/{p,i}/           the preserved page images (p: full size, i: web size)
    site/img/s/               the 2015 spreads holding writing cut off by the page crops

    python3 tools/archive_bundle.py build  [--out DIR] [--no-images] [--replace]
    python3 tools/archive_bundle.py verify [DIR]

Bundle layout (default DIR: archive-bundle/ at the repository root, git-ignored):

    README.txt          what the bundle is and how it was made
    journal.json        every page in notebook order with its blocks and lines, and every piece
                        with its draft group (the versions of the piece, page by page)
    flagged.json        the visibility-flagged pages with their flag keys, in notebook order
    text/<page>.txt     one plain-text file per page; blocks separated by a blank line
    markdown/<page>.md  one Markdown file per page, with block kinds and the transcriber's
                        uncertain-reading notes as recorded in the data
    journal.txt, journal.md   the whole notebook in one file each
    images/p, images/i  copies of the page images (omitted with --no-images)
    images/s            copies of the spreads (omitted with --no-images)
    MANIFEST.sha256     sha256 of every other file in the bundle

Line text is the transcription as recorded. Where the author corrected a line in the studio
(`reviews.current` with status `corrected`), the corrected text is used and the line says so in
journal.json; confirmed lines are marked confirmed. Nothing is inferred, rewritten or summarized.
Every repository image is checked against the sha256 recorded for it in canonical.json before it is
copied; a mismatch stops the build, and so does a recorded image missing from the checkout
(unless --no-images).

The bundle carries unpublished line text, so it is private: it is never written under a published
folder (site/, studio/, studio-cf/, playground/, release/posts/) or inside .git, and the default
location is git-ignored. Exit codes: 0 done, 1 verify found a difference, 3 inputs unreadable or
inconsistent, 64 usage.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "archive-bundle/1"
DEFAULT_OUT = ROOT / "archive-bundle"
MARKER = "journal.json"
PUBLISHED = ("site", "studio", "studio-cf", "playground", "release/posts", ".git")
IMAGE_TIERS = (("p", "site/img/p/{}.jpg"), ("i", "site/img/i/{}.jpg"))
SPREAD = "site/img/s/{}.jpg"
BLOCK_LABEL = {"text": None, "title": "title", "quotation": "quotation", "list": "list",
               "drawing": "drawing", "marginalia": "marginalia"}


class BundleError(Exception):
    """Inputs unreadable or inconsistent (exit 3)."""


class UsageError(Exception):
    """Bad arguments or output location (exit 64)."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load(root: Path, rel: str):
    path = root / rel
    try:
        raw = path.read_bytes()
        return json.loads(raw), sha256_bytes(raw)
    except (OSError, ValueError) as exc:
        raise BundleError(f"{rel}: {exc}") from exc


def line_reading(line: dict, reviews: dict) -> dict:
    """The text of one line and where it comes from, without changing either."""
    review = reviews.get(line["id"]) or {}
    status = review.get("status")
    if status == "corrected" and isinstance(review.get("text"), str):
        return {"id": line["id"], "text": review["text"], "reading": "author-corrected",
                "transcribed": line["originalText"]}
    reading = "author-confirmed" if status == "confirmed" else "transcribed-unverified"
    return {"id": line["id"], "text": line["originalText"], "reading": reading}


def collect(root: Path = ROOT, *, require_images: bool = True) -> dict:
    """Everything the bundle holds, as data; no file is written.

    With `require_images` (a build with images) every page image and spread that canonical.json records
    must be in the checkout: a missing one is an input error, not an omission the manifest would hide."""
    canon, canon_sha = _load(root, "source/canonical.json")
    review, review_sha = _load(root, "studio/data/review.json")
    try:
        pages = {p["id"]: p for p in canon["pages"]}
        blocks = {b["id"]: b for b in canon["blocks"]}
        lines = {ln["id"]: ln for ln in canon["lines"]}
        order = list(canon["order"]["pages"])
        reviews = dict((canon.get("reviews") or {}).get("current") or {})
        assets = {a["path"]: a for a in canon["assets"]}
        items = {it["id"]: it for it in review["items"]}
        flags = list(review["flagged"])
    except (KeyError, TypeError) as exc:
        raise BundleError(f"unexpected data shape: {exc}") from exc
    if sorted(order) != sorted(pages):
        raise BundleError("canonical order.pages does not list exactly the canonical pages")

    flag_keys: dict[str, list[str]] = {}
    for f in flags:
        flag_keys.setdefault(f["page"], []).append(f["key"])
    unknown = sorted(set(flag_keys) - set(pages))
    if unknown:
        raise BundleError(f"review.json flags unknown pages: {', '.join(unknown)}")

    files: list[dict] = []  # repository files to copy: {"src", "dest", "sha256"}

    def image(rel: str, dest: str) -> dict | None:
        path = root / rel
        recorded = (assets.get(rel) or {}).get("sha256")
        if not path.is_file():
            if recorded is not None and require_images:
                raise BundleError(f"{rel}: preserved in canonical.json but missing from the checkout")
            return None
        digest = sha256_file(path)
        if recorded is not None and recorded != "sha256:" + digest:
            raise BundleError(f"{rel}: sha256 {digest} differs from canonical.json {recorded}")
        files.append({"src": rel, "dest": dest, "sha256": digest})
        return {"source": rel, "file": dest, "sha256": digest, "bytes": path.stat().st_size,
                "recordedInCanonical": recorded is not None}

    out_pages = []
    spreads_seen: set[str] = set()
    for seq, pid in enumerate(order, 1):
        page = pages[pid]
        images = {}
        for tier, pattern in IMAGE_TIERS:
            got = image(pattern.format(pid), f"images/{tier}/{pid}.jpg")
            if got:
                images[tier] = got
        spread = None
        sp = (page.get("reader") or {}).get("sp") or {}
        spread_file = sp.get("f")
        if spread_file:
            spread = {"spread": spread_file, "side": sp.get("s"), "cropBox": sp.get("cb")}
            if spread_file not in spreads_seen:
                got = image(SPREAD.format(spread_file), f"images/s/{spread_file}.jpg")
                if got:
                    spread["image"] = got
                    spreads_seen.add(spread_file)
            else:
                spread["image"] = {"file": f"images/s/{spread_file}.jpg"}
        out_blocks = []
        for bid in page["blockIds"]:
            b = blocks[bid]
            out_blocks.append({
                "id": bid, "type": b.get("type"),
                "fromSpread": bool((b.get("studio") or {}).get("spread")),
                "lines": [line_reading(lines[lid], reviews) for lid in b["lineIds"]],
            })
        out_pages.append({
            "id": pid, "seq": seq, "images": images, "spread": spread,
            "recoveredFromSpread": any(b["fromSpread"] for b in out_blocks),
            "flagged": pid in flag_keys, "flagKeys": flag_keys.get(pid, []),
            "uncertain": list(page.get("uncertainty") or []),
            "blocks": out_blocks,
        })

    block_index = {pid: pages[pid]["blockIds"] for pid in pages}
    out_pieces = []
    versions = {v["id"]: v for v in canon["versions"]}
    for piece in canon["pieces"]:
        item = items.get(piece["id"]) or {}
        drafts = []
        for vid in piece["versionIds"]:
            v = versions[vid]
            drafts.append({"version": vid, "method": (v.get("reader") or {}).get("method"),
                           "members": [{"page": m["pageId"], "blocks": list(m["blockIds"]),
                                        "blockNumbers": [block_index[m["pageId"]].index(b) for b in m["blockIds"]]}
                                       for m in v["members"]]})
        out_pieces.append({"id": piece["id"], "kind": item.get("kind"), "status": item.get("status"),
                           "draftCount": len(drafts), "drafts": drafts})

    return {
        "schema": SCHEMA,
        "sources": {"source/canonical.json": canon_sha, "studio/data/review.json": review_sha},
        "counts": {"pages": len(out_pages), "lines": sum(len(b["lines"]) for p in out_pages for b in p["blocks"]),
                   "pieces": len(out_pieces), "draftGroups": sum(1 for p in out_pieces if p["draftCount"] > 1),
                   "flaggedPages": len(flag_keys),
                   "pagesWithSpreadText": sum(1 for p in out_pages if p["recoveredFromSpread"]),
                   "authorConfirmed": sum(1 for p in out_pages for b in p["blocks"] for ln in b["lines"] if ln["reading"] == "author-confirmed"),
                   "authorCorrected": sum(1 for p in out_pages for b in p["blocks"] for ln in b["lines"] if ln["reading"] == "author-corrected")},
        "pages": out_pages,
        "pieces": out_pieces,
        "_files": files,
    }


def page_text(page: dict) -> str:
    return "\n\n".join("\n".join(ln["text"] for ln in b["lines"]) for b in page["blocks"] if b["lines"]) + "\n"


def page_markdown(page: dict) -> str:
    out = [f"# {page['id']} · page {page['seq']}", ""]
    if page["flagged"]:
        out += ["Flagged for review: " + ", ".join(page["flagKeys"]), ""]
    if page["spread"]:
        out += [f"Spread: {page['spread']['spread']} ({page['spread']['side']} side)", ""]
    for b in page["blocks"]:
        tags = [t for t in (BLOCK_LABEL.get(b["type"], b["type"]), "from the spread, outside the page crop" if b["fromSpread"] else None) if t]
        if tags:
            out += [f"*[{'; '.join(tags)}]*", ""]
        quote = "> " if b["type"] == "quotation" else ""
        out += [quote + _md_escape(ln["text"]) + "  " for ln in b["lines"]]
        if out[-1].endswith("  "):
            out[-1] = out[-1][:-2]
        out.append("")
    if page["uncertain"]:
        out += ["## Uncertain readings (transcriber's notes)", ""] + [f"- {_md_escape(u)}" for u in page["uncertain"]] + [""]
    return "\n".join(out).rstrip("\n") + "\n"


def _md_escape(text: str) -> str:
    """Keep a transcribed line literal in Markdown: escape only what would change its rendering."""
    text = text.replace("\\", "\\\\")
    for ch in "*_`[]<>#|":
        text = text.replace(ch, "\\" + ch)
    if RULE_LINE.match(text):
        return "\\" + text
    m = LIST_MARKER.match(text)
    if m:
        text = m.group(1) + m.group(2) + "\\" + m.group(3) + text[m.end():]
    return text


LIST_MARKER = re.compile(r"(\s*)(\d*)([-+.)=~])(?=\s|$)")
RULE_LINE = re.compile(r"\s*([-=]\s*){2,}$")


README = """Archive bundle ({schema})

Rebuilt by tools/archive_bundle.py from the journal-handwritten-web repository.
Sources (sha256):
{sources}

{pages} pages in notebook order, {lines} lines, {pieces} pieces ({drafts} with more than one draft),
{flagged} pages flagged for review, {spread} pages with writing recovered from the 2015 spreads.
Author-confirmed lines: {confirmed}. Author-corrected lines: {corrected}.
Every other line is the machine transcription, not yet verified by the author.

journal.json        pages, blocks and lines; pieces and their draft groups
flagged.json        flagged pages and their flag keys
text/, markdown/    one file per page; journal.txt and journal.md hold the whole notebook
images/             page images (p: full size, i: web size) and spreads (s){images_note}
MANIFEST.sha256     sha256 of every other file; check with: python3 tools/archive_bundle.py verify DIR

Restore steps (tools/restore_drill.py performs these in this order):
1. Copy the bundle into a new empty directory; do not restore in place.
2. Verify every file against MANIFEST.sha256.
3. Load journal.json and resolve every page-to-scan reference.
4. Verify every referenced scan exists and matches its journal.json SHA-256.

Private: this bundle carries unpublished line text. Do not publish or commit it.
"""


def render(data: dict, with_images: bool) -> dict[str, bytes]:
    """Every text file of the bundle, path -> bytes (images and MANIFEST excluded)."""
    files: dict[str, bytes] = {}
    pages = data["pages"]
    public = {k: v for k, v in data.items() if not k.startswith("_")}
    if not with_images:
        public = json.loads(json.dumps(public))
        for p in public["pages"]:
            for img in p["images"].values():
                img["file"] = None
            if p["spread"] and p["spread"].get("image"):
                p["spread"]["image"]["file"] = None
    files["journal.json"] = (json.dumps(public, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    flagged = [{"page": p["id"], "seq": p["seq"], "keys": p["flagKeys"]} for p in pages if p["flagged"]]
    files["flagged.json"] = (json.dumps(flagged, ensure_ascii=False, indent=2) + "\n").encode()
    whole_txt, whole_md = [], []
    for p in pages:
        txt, md = page_text(p), page_markdown(p)
        files[f"text/{p['id']}.txt"] = txt.encode()
        files[f"markdown/{p['id']}.md"] = md.encode()
        whole_txt.append(f"=== {p['id']} · page {p['seq']} ===\n\n{txt}")
        whole_md.append(md)
    files["journal.txt"] = "\n".join(whole_txt).encode()
    files["journal.md"] = "\n---\n\n".join(whole_md).encode()
    c = data["counts"]
    files["README.txt"] = README.format(
        schema=SCHEMA, sources="\n".join(f"  {v}  {k}" for k, v in sorted(data["sources"].items())),
        pages=c["pages"], lines=c["lines"], pieces=c["pieces"], drafts=c["draftGroups"],
        flagged=c["flaggedPages"], spread=c["pagesWithSpreadText"], confirmed=c["authorConfirmed"],
        corrected=c["authorCorrected"],
        images_note="" if with_images else "; omitted in this build (--no-images)").encode()
    return files


def check_out(out: Path, root: Path = ROOT) -> Path:
    out = out.resolve()
    root = root.resolve()
    for rel in PUBLISHED:
        guard = (root / rel).resolve()
        if out == guard or guard in out.parents:
            raise UsageError(f"refusing to write the private bundle under {rel}/")
    if out == root or out in root.parents:
        raise UsageError("refusing to write the bundle over the repository itself")
    return out


def manifest_text(directory: Path) -> str:
    rows = []
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        rel = path.relative_to(directory).as_posix()
        if rel != "MANIFEST.sha256":
            rows.append(f"{sha256_file(path)}  {rel}\n")
    return "".join(rows)


def build(out: Path, *, root: Path = ROOT, with_images: bool = True, replace: bool = False) -> dict:
    out = check_out(out, root)
    if out.exists():
        if not out.is_dir():
            raise UsageError(f"{out} exists and is not a directory")
        if any(out.iterdir()):
            if not replace:
                raise UsageError(f"{out} is not empty; pass --replace to rebuild an earlier bundle there")
            if not (out / MARKER).is_file() or not (out / "MANIFEST.sha256").is_file():
                raise UsageError(f"{out} does not hold an archive bundle; refusing to replace it")
    data = collect(root, require_images=with_images)
    texts = render(data, with_images)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".archive-bundle-", dir=out.parent))
    try:
        for rel, body in texts.items():
            dest = tmp / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
        if with_images:
            for f in data["_files"]:
                dest = tmp / f["dest"]
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / f["src"], dest)
                if sha256_file(dest) != f["sha256"]:
                    raise BundleError(f"{f['src']} changed while it was being copied")
        (tmp / "MANIFEST.sha256").write_text(manifest_text(tmp))
        if out.exists():
            shutil.rmtree(out)
        tmp.rename(out)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return {"out": str(out), "counts": data["counts"], "files": sum(1 for p in out.rglob("*") if p.is_file()),
            "manifest_sha256": sha256_file(out / "MANIFEST.sha256")}


def verify(directory: Path) -> list[str]:
    """Differences between MANIFEST.sha256 and the bundle's files; empty when they agree."""
    manifest = directory / "MANIFEST.sha256"
    if not manifest.is_file():
        return [f"{manifest}: missing"]
    recorded = {}
    for n, row in enumerate(manifest.read_text().splitlines(), 1):
        digest, sep, rel = row.partition("  ")
        if not sep or len(digest) != 64:
            return [f"MANIFEST.sha256 line {n}: not '<sha256>  <path>'"]
        recorded[rel] = digest
    actual = {}
    for row in manifest_text(directory).splitlines():
        digest, _, rel = row.partition("  ")
        actual[rel] = digest
    problems = [f"missing: {rel}" for rel in sorted(set(recorded) - set(actual))]
    problems += [f"not in manifest: {rel}" for rel in sorted(set(actual) - set(recorded))]
    problems += [f"changed: {rel}" for rel in sorted(set(recorded) & set(actual)) if recorded[rel] != actual[rel]]
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="write the bundle")
    b.add_argument("--out", type=Path, default=DEFAULT_OUT)
    b.add_argument("--no-images", action="store_true", help="text and data only; journal.json still records each image's sha256")
    b.add_argument("--replace", action="store_true", help="replace an earlier bundle in --out")
    v = sub.add_parser("verify", help="check a bundle against its MANIFEST.sha256")
    v.add_argument("dir", nargs="?", type=Path, default=DEFAULT_OUT)
    try:
        args = ap.parse_args(argv)
    except SystemExit as exc:
        return 64 if exc.code else 0
    try:
        if args.command == "build":
            result = build(args.out, with_images=not args.no_images, replace=args.replace)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0
        problems = verify(args.dir)
        for p in problems:
            print(p)
        print(f"{args.dir}: {'bundle matches its manifest' if not problems else f'{len(problems)} difference(s)'}")
        return 1 if problems else 0
    except UsageError as exc:
        print(f"archive bundle: {exc}", file=sys.stderr)
        return 64
    except BundleError as exc:
        print(f"archive bundle: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
