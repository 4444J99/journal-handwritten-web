#!/usr/bin/env python3
"""Deposit packages: a dated, citable bundle for each released page (journal-handwritten-web #270).

    python3 tools/deposit.py build [--out DIR]                       # every page in release/facsimile/posted.json
    python3 tools/deposit.py build --page diary1 --date 2026-12-02   # one page, dated by hand (prepared ahead)
    python3 tools/deposit.py check DIR                               # verify a built bundle (manifest, metadata)
    python3 tools/deposit.py missing                                 # which deposit settings the author has not set

The proposal the author accepted in principle (#207): Instagram announces; the citable record lives on
the site with stable identifiers plus a free dated deposit (Internet Archive or Zenodo). This tool
prepares the deposit. It never uploads anything and opens no network connection: depositing is the
author's act.

A bundle, `<out>/<date>/<vf-NNNN>/` (default out: release/deposits/, git-ignored), holds:

    vf-NNNN.jpg           the page scan, the repository master site/img/p/<page>.jpg, byte for byte
    card.json             the catalogue card: displayed domains, then the computed record with provenance
    card.txt              the same card as `key  value` lines, domain by domain
    id.txt                the permanent identifier
    README.txt            what each file is (plain technical text)
    zenodo.json           Zenodo deposition metadata ({"metadata": {...}}, the REST API's shape)
    internetarchive.csv   the `ia upload --spreadsheet` sheet: one row per file
    manifest-sha256.txt   `sha256  name` for every file above

and beside it `vf-NNNN.zip`, the same files in a zip with fixed times and order. The date is the
page's date in release/facsimile/posted.json (its release), or --date; it is also the card's
`entered` and `rev.date`. Deterministic: no clock, no environment, no absolute paths, so the same
inputs give the same bytes.

Creator, licence and the site address are the author's to state. They are read from
release/deposit/settings.json and are null until he sets them; the metadata then carries null
(Zenodo) or an empty cell (Internet Archive) and `missing` / `check` name every unset field.

Exit codes: 0 done, 1 check found a problem, 2 refused (unknown page, no date, unreadable input), 64 usage.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import io
import json
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402

TOOL_VERSION = "deposit/1"
SETTINGS = Path("release") / "deposit" / "settings.json"
OUT_DEFAULT = Path("release") / "deposits"
MANIFEST = "manifest-sha256.txt"
FILES = ("card.json", "card.txt", "id.txt", "README.txt", "zenodo.json", "internetarchive.csv")
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
# Settings the author states; every one is null in the committed file until he does.
AUTHOR_FIELDS = ("creator", "license", "license_url", "site_url")
IA_COLUMNS = ("identifier", "file", "title", "mediatype", "collection", "creator", "date",
              "subject[0]", "subject[1]", "subject[2]", "subject[3]", "subject[4]", "description", "licenseurl",
              "source")   # one subject column per tag: five (facsimile_post.tags_for, #253; facsimile_gate.TAGS_MAX)


class Refused(Exception):
    pass


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_settings(root: Path) -> dict:
    p = Path(root) / SETTINGS
    if not p.is_file():
        raise Refused(f"{SETTINGS} is missing")
    doc = json.loads(p.read_text(encoding="utf-8"))
    for k in AUTHOR_FIELDS:
        doc.setdefault(k, None)
    return doc


def missing_settings(settings: dict) -> list[str]:
    return [k for k in AUTHOR_FIELDS if not settings.get(k)]


def card_text(card: dict) -> str:
    return "\n\n".join("\n".join(f"{k}  {v}" for k, v in card[d]) for d in fp.DOMAINS) + "\n"


def title_of(vf: str, card: dict) -> str:
    rows = dict(card["object"])
    return f"{vf}, {rows.get('class', 'page')}"


def resolver_url(settings: dict, vf: str) -> str | None:
    base = settings.get("site_url")
    return (base.rstrip("/") + "/id/" + vf) if base else None


def zenodo_metadata(vf: str, date: str, card: dict, settings: dict, tags: list[str]) -> dict:
    z = settings.get("zenodo") or {}
    url = resolver_url(settings, vf)
    meta = {
        "upload_type": z.get("upload_type", "image"),
        "image_type": z.get("image_type", "other"),
        "title": title_of(vf, card),
        "publication_date": date,
        "creators": [{"name": settings["creator"]}] if settings.get("creator") else None,
        "description": "<pre>" + html.escape(card_text(card).rstrip("\n"), quote=False) + "</pre>",
        "access_right": "open",
        "license": settings.get("license"),
        "keywords": [t.lstrip("#") for t in tags],
        "version": dict(card["state"]).get("rev"),
        "related_identifiers": [{"identifier": url, "relation": "isIdenticalTo", "resource_type": "image"}] if url else [],
        "notes": f"Permanent identifier {vf} (scheme vf-1). Files listed with SHA-256 in {MANIFEST}.",
    }
    return {"metadata": meta}


def ia_sheet(vf: str, date: str, card: dict, settings: dict, tags: list[str], files: list[str]) -> str:
    ia = settings.get("internet_archive") or {}
    ident = f"{ia.get('identifier_prefix') or 'versforms'}-{vf}"
    subjects = [t.lstrip("#") for t in tags]
    if len(subjects) > 5:
        raise Refused(f"{len(subjects)} tags; the Internet Archive sheet holds five subjects")
    first = {
        "identifier": ident, "title": title_of(vf, card), "mediatype": ia.get("mediatype", "image"),
        "collection": ia.get("collection") or "", "creator": settings.get("creator") or "", "date": date,
        "description": card_text(card).rstrip("\n").replace("\n", "<br>"),
        "licenseurl": settings.get("license_url") or "", "source": resolver_url(settings, vf) or "",
    }
    for i, s in enumerate(subjects):
        first[f"subject[{i}]"] = s
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=IA_COLUMNS, lineterminator="\n")
    w.writeheader()
    for i, name in enumerate(files):
        row = dict(first) if i == 0 else {"identifier": ident}
        row["file"] = name
        w.writerow(row)
    return buf.getvalue()


def readme(vf: str, page_id: str, date: str, scan: dict, settings: dict) -> str:
    url = resolver_url(settings, vf)
    lines = [
        vf,
        "",
        f"Released {date}. Permanent identifier {vf} (scheme vf-1, never reused or renumbered).",
        f"Address: {url}" if url else "Address: /id/" + vf + " on the project site",
        "",
        "Files",
        f"  {vf}.jpg  the page scan, unaltered ({scan['width']} x {scan['height']} px, {scan['bytes']} bytes)",
        "  card.json  the catalogue card: displayed fields, then the computed record with the provenance of each field",
        "  card.txt  the catalogue card as text, one field per line",
        "  id.txt  the permanent identifier",
        "  README.txt  this file",
        "  zenodo.json  deposition metadata for Zenodo",
        "  internetarchive.csv  upload sheet for the Internet Archive (ia upload --spreadsheet)",
        f"  {MANIFEST}  SHA-256 of every other file",
        "",
        f"Checking: sha256sum -c {MANIFEST}",
        f"Built by {TOOL_VERSION} from the repository record of page {page_id}.",
    ]
    return "\n".join(lines) + "\n"


def bundle_files(inp: fp.Inputs, page_id: str, date: str, settings: dict) -> dict[str, bytes]:
    """{file name: bytes} for one page's bundle, the manifest included."""
    if page_id not in inp.pages:
        raise Refused(f"unknown page {page_id}")
    try:
        dt.date.fromisoformat(date)
    except (TypeError, ValueError):
        raise Refused(f"{page_id}: a release date YYYY-MM-DD is required")
    scan_path = inp.scan_path(page_id)
    if not scan_path.is_file():
        raise Refused(f"no page scan for {page_id}")
    scan_bytes = scan_path.read_bytes()
    with Image.open(scan_path) as im:
        size = im.size
        img = im.convert("RGB")
    card = fp.build_card(inp, page_id, date, scan_bytes, img)
    vf = inp.vf(page_id)
    tags = fp.tags_for(inp.set, card)
    scan_name = f"{vf}.jpg"
    out = {
        scan_name: scan_bytes,
        "card.json": (json.dumps(fp.card_record(card), indent=1, ensure_ascii=False) + "\n").encode(),
        "card.txt": card_text(card).encode(),
        "id.txt": (vf + "\n").encode(),
        "README.txt": readme(vf, page_id, date, {"width": size[0], "height": size[1], "bytes": len(scan_bytes)},
                             settings).encode(),
        "zenodo.json": (json.dumps(zenodo_metadata(vf, date, card, settings, tags), indent=1, ensure_ascii=False)
                        + "\n").encode(),
    }
    upload = [scan_name, "card.json", "card.txt", "id.txt", "README.txt",
              "zenodo.json", "internetarchive.csv", MANIFEST]
    out["internetarchive.csv"] = ia_sheet(vf, date, card, settings, tags, upload).encode()
    out[MANIFEST] = manifest_text(out).encode()
    return out


def manifest_text(files: dict[str, bytes]) -> str:
    return "".join(f"{sha256(files[n])}  {n}\n" for n in sorted(files) if n != MANIFEST)


def zip_bytes(vf: str, files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(f"{vf}/{name}", date_time=ZIP_TIME)
            info.compress_type = zipfile.ZIP_STORED if name.endswith(".jpg") else zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3
            z.writestr(info, files[name])
    return buf.getvalue()


def released(root: Path) -> dict[str, str]:
    """{page id: date} from release/facsimile/posted.json (the author's record of what was posted):
    the day each page was first published, as corrected (tools/release_list.py). A page withdrawn
    since is still a page that was published, so it stays."""
    import release_list
    return release_list.first_posted(release_list.load(root))


def build(root: Path, out: Path, pages: dict[str, str]) -> list[dict]:
    """Write one bundle per page; returns [{page, id, date, dir, zip, files}] in notebook order."""
    inp = fp.Inputs(root)
    settings = load_settings(root)
    results = []
    order = {p: i for i, p in enumerate(inp.order)}
    for page_id in sorted(pages, key=lambda p: (order.get(p, len(order)), p)):
        date = pages[page_id]
        files = bundle_files(inp, page_id, date, settings)
        vf = inp.vf(page_id)
        d = Path(out) / date / vf
        d.mkdir(parents=True, exist_ok=True)
        for old in d.iterdir():
            if old.is_file() and old.name not in files:
                old.unlink()
        for name, b in files.items():
            (d / name).write_bytes(b)
        z = Path(out) / date / f"{vf}.zip"
        z.write_bytes(zip_bytes(vf, files))
        results.append({"page": page_id, "id": vf, "date": date, "dir": d, "zip": z, "files": sorted(files)})
    return results


def check(d: Path) -> list[str]:
    """Problems with a built bundle folder: manifest mismatch, stray or missing files, unset metadata."""
    d = Path(d)
    problems = []
    man = d / MANIFEST
    if not man.is_file():
        return [f"{MANIFEST} is missing"]
    listed = {}
    for line in man.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        listed[name] = digest
    present = {p.name for p in d.iterdir() if p.is_file()} - {MANIFEST}
    for name in sorted(present - set(listed)):
        problems.append(f"{name}: not in the manifest")
    for name, digest in sorted(listed.items()):
        p = d / name
        if not p.is_file():
            problems.append(f"{name}: listed but missing")
        elif sha256(p.read_bytes()) != digest:
            problems.append(f"{name}: SHA-256 differs from the manifest")
    for name in FILES:
        if name not in listed:
            problems.append(f"{name}: missing from the bundle")
    vf = (d / "id.txt").read_text(encoding="utf-8").strip() if (d / "id.txt").is_file() else d.name
    if f"{vf}.jpg" not in listed:
        problems.append(f"{vf}.jpg: missing from the bundle")
    if (d / "card.json").is_file() and (d / f"{vf}.jpg").is_file():
        try:
            fixity = json.loads((d / "card.json").read_text(encoding="utf-8"))["object"]["fixity"]
            if fixity != "sha256:" + sha256((d / f"{vf}.jpg").read_bytes())[:16]:
                problems.append("card.json fixity does not match the scan")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError):
            problems.append("card.json: malformed metadata")
    if (d / "zenodo.json").is_file():
        try:
            meta = json.loads((d / "zenodo.json").read_text(encoding="utf-8"))["metadata"]
            if not isinstance(meta, dict):
                raise TypeError("metadata is not an object")
            for k in ("creators", "license", "related_identifiers"):
                if not meta.get(k):
                    problems.append(f"zenodo.json: {k} is not set (release/deposit/settings.json)")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError):
            problems.append("zenodo.json: malformed metadata")
    if (d / "internetarchive.csv").is_file():
        try:
            rows = list(csv.DictReader(io.StringIO((d / "internetarchive.csv").read_text(encoding="utf-8"))))
        except (OSError, UnicodeDecodeError, csv.Error):
            problems.append("internetarchive.csv: malformed metadata")
            rows = []
        if rows and "file" not in rows[0]:
            problems.append("internetarchive.csv: malformed metadata (no file column)")
        elif not rows:
            problems.append("internetarchive.csv: no rows")
        else:
            for k in ("creator", "licenseurl", "source"):
                if not rows[0].get(k):
                    problems.append(f"internetarchive.csv: {k} is not set (release/deposit/settings.json)")
            listed_upload = {r["file"] for r in rows}
            for name in listed_upload - present - {MANIFEST}:
                problems.append(f"internetarchive.csv: names {name}, which is not in the bundle")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("build", help="write the bundles")
    b.add_argument("--out", type=Path, help="output root (default: <root>/release/deposits)")
    b.add_argument("--page", action="append", help="a page id (repeatable); default: every posted page")
    b.add_argument("--date", help="release date for --page pages that are not in posted.json")
    b.add_argument("--root", type=Path, default=ROOT)
    c = sub.add_parser("check", help="verify a built bundle folder")
    c.add_argument("dir", type=Path)
    m = sub.add_parser("missing", help="list the deposit settings the author has not set")
    m.add_argument("--root", type=Path, default=ROOT)
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 64 if e.code else 0
    if a.cmd is None:
        ap.print_usage(sys.stderr)
        return 64
    try:
        if a.cmd == "missing":
            miss = missing_settings(load_settings(a.root))
            print("deposit settings: all set" if not miss else "not set: " + ", ".join(miss))
            return 0
        if a.cmd == "check":
            problems = check(a.dir)
            for p in problems:
                print(f"PROBLEM  {p}")
            print("deposit bundle: OK" if not problems else f"deposit bundle: {len(problems)} problem(s)")
            return 1 if problems else 0
        posted = released(a.root)
        if a.page:
            pages = {}
            for p in a.page:
                date = posted.get(p) or a.date
                if not date:
                    raise Refused(f"{p} is not in release/facsimile/posted.json; give --date")
                pages[p] = date
        else:
            pages = posted
        if not pages:
            print("no released pages (release/facsimile/posted.json is empty); nothing built")
            return 0
        out = a.out or (a.root / OUT_DEFAULT)
        for r in build(a.root, out, pages):
            print(f"built    {r['date']}/{r['id']}  ({r['page']}, {len(r['files'])} files, {r['zip'].name})")
        miss = missing_settings(load_settings(a.root))
        if miss:
            print("not set (the metadata carries null until the author sets them in "
                  f"{SETTINGS}): " + ", ".join(miss))
        print("nothing was uploaded; depositing is the author's act")
        return 0
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except fp.Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
