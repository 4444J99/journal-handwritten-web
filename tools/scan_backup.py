#!/usr/bin/env python3
"""Scan custody: an inventory of every scan, and a verifier for each backup copy (JHW #424).

    python3 tools/scan_backup.py inventory              # write source/scan-inventory.json
    python3 tools/scan_backup.py inventory --check      # exit 1 when the committed inventory is stale
    python3 tools/scan_backup.py verify DIR [--label NAME] [--json]
    python3 tools/scan_backup.py record --label NAME --date YYYY-MM-DD
    python3 tools/scan_backup.py status

Originals are the page scans (`site/img/p/`) and the 2015 two-page spreads (`site/img/s/`): the
files the corpus rests on. Every other image tier is derived and is listed separately with the
original it comes from (null for the line atlases, which are assembled from many pages).

`verify` matches a backup directory against the inventory by SHA-256, never by name alone: a
renamed but identical file counts as present; a file at an original's name whose bytes differ
counts as changed. It exits 1 on any missing or changed original. Missing derived files and extra
files are reported but do not fail the copy, since every derived tier can be rebuilt.

`record` appends to source/scan-backups.json that a labelled copy verified clean on a date. Only
the label and the date are stored, never a local path (tools/public_guard.py refuses those).
`status` prints how many distinct labelled copies have verified clean and when each was last.

The tool copies nothing anywhere and talks to no network service. Standard library only.
Exit status: 0 ok, 1 stale inventory / missing or changed original, 2 bad input.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INVENTORY = Path("source/scan-inventory.json")
BACKUPS = Path("source/scan-backups.json")
CANONICAL = Path("source/canonical.json")

ORIGINAL_DIRS = {"site/img/p": "page", "site/img/s": "spread"}
# derived tier directory -> (tier name, how its original is found)
DERIVED_DIRS = {
    "site/img/i": "page-mid",
    "site/img/m": "page-small",
    "site/img/p480": "page-480",
    "site/img/p800": "page-800",
    "site/img/crop": "cover-crop",
    "site/img/h": "hand-font-plate",
    "site/img/a": "line-atlas",
    "studio/img/thumbs": "studio-thumb",
    "images/cleaned": "cleaned",
}
MULTI_SOURCE_TIERS = {"line-atlas"}  # assembled from many pages: no single original
IGNORED_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
FORMAT_INVENTORY = "jhw-scan-inventory"
FORMAT_BACKUPS = "jhw-scan-backups"

LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._()+-]{0,62}[A-Za-z0-9)]$|^[A-Za-z0-9]$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class Refused(Exception):
    """Input the tool will not accept (exit 2)."""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def today_ny() -> str:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    except Exception:  # no tz database: fall back to UTC
        return dt.datetime.now(dt.timezone.utc).date().isoformat()


# ---------------------------------------------------------------- inventory

def canonical_assets(root: Path) -> dict:
    """path -> asset record, from source/canonical.json `assets`."""
    p = root / CANONICAL
    if not p.is_file():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    return {a["path"]: a for a in data.get("assets", [])}


def _files(root: Path, rel_dir: str):
    d = root / rel_dir
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.is_file() and p.name not in IGNORED_NAMES)


def _sha_hex(asset) -> str | None:
    s = (asset or {}).get("sha256")
    return s.split(":", 1)[1] if s and ":" in s else s


def build_inventory(root: Path) -> tuple[dict, list[str]]:
    """(inventory, problems). Problems are disagreements with canonical.json."""
    assets = canonical_assets(root)
    problems = []
    originals, derived = [], []
    page_scans = {}

    def entry(path: Path):
        rel = path.relative_to(root).as_posix()
        digest = sha256_file(path)
        asset = assets.get(rel)
        if asset is not None:
            want = _sha_hex(asset)
            if want and want != digest:
                problems.append(f"{rel}: bytes differ from source/canonical.json assets")
            if asset.get("bytes") is not None and asset["bytes"] != path.stat().st_size:
                problems.append(f"{rel}: size differs from source/canonical.json assets")
        return rel, digest, asset

    for rel_dir, kind in ORIGINAL_DIRS.items():
        for path in _files(root, rel_dir):
            rel, digest, asset = entry(path)
            if asset is None:
                problems.append(f"{rel}: original scan has no asset in source/canonical.json")
            if kind == "page":
                page_scans[path.stem] = rel
            originals.append({
                "path": rel,
                "kind": kind,
                "asset": asset["id"] if asset else None,
                "page": (asset or {}).get("pageId") or path.stem,
                "bytes": path.stat().st_size,
                "sha256": digest,
            })

    for rel_dir, tier in DERIVED_DIRS.items():
        for path in _files(root, rel_dir):
            rel, digest, asset = entry(path)
            source = None
            if tier not in MULTI_SOURCE_TIERS:
                page = (asset or {}).get("pageId") or path.stem
                source = page_scans.get(page)
                if source is None:
                    problems.append(f"{rel}: derived file with no page scan to come from")
            derived.append({
                "path": rel,
                "tier": tier,
                "asset": asset["id"] if asset else None,
                "from": source,
                "bytes": path.stat().st_size,
                "sha256": digest,
            })

    covered = {e["path"] for e in originals} | {e["path"] for e in derived}
    for rel in sorted(assets):
        if rel not in covered:
            problems.append(f"{rel}: asset in source/canonical.json is not in any inventoried tier")

    originals.sort(key=lambda e: e["path"])
    derived.sort(key=lambda e: e["path"])
    inv = {
        "format": FORMAT_INVENTORY,
        "version": 1,
        "note": "Generated by tools/scan_backup.py inventory. Originals are what a backup must hold; "
                "derived tiers can be rebuilt from them.",
        "totals": {
            "originals": len(originals),
            "original_bytes": sum(e["bytes"] for e in originals),
            "derived": len(derived),
            "derived_bytes": sum(e["bytes"] for e in derived),
        },
        "originals": originals,
        "derived": derived,
    }
    return inv, problems


def dump(obj) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False) + "\n"


def load_inventory(root: Path) -> dict:
    p = root / INVENTORY
    if not p.is_file():
        raise Refused(f"{INVENTORY} is missing; run `python3 tools/scan_backup.py inventory`")
    inv = json.loads(p.read_text(encoding="utf-8"))
    if inv.get("format") != FORMAT_INVENTORY:
        raise Refused(f"{INVENTORY} is not a scan inventory")
    return inv


def cmd_inventory(root: Path, check: bool, out) -> int:
    inv, problems = build_inventory(root)
    for p in problems:
        print(f"problem: {p}", file=out)
    text = dump(inv)
    target = root / INVENTORY
    if check:
        current = target.read_text(encoding="utf-8") if target.is_file() else None
        if current != text:
            print(f"stale: {INVENTORY} does not match the scans; run "
                  "`python3 tools/scan_backup.py inventory`", file=out)
            return 1
        if problems:
            return 1
        t = inv["totals"]
        print(f"ok: {INVENTORY} current ({t['originals']} originals, {t['derived']} derived)", file=out)
        return 0
    if problems:
        print(f"refused: {INVENTORY} was not updated ({len(problems)} problem(s))", file=out)
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    t = inv["totals"]
    print(f"wrote {INVENTORY}: {t['originals']} originals ({t['original_bytes']:,} bytes), "
          f"{t['derived']} derived ({t['derived_bytes']:,} bytes)", file=out)
    return 0


# ---------------------------------------------------------------- verify

def _tails(rel: str):
    """Path suffixes of `rel`, longest first: a/b/c.jpg, b/c.jpg, c.jpg."""
    parts = rel.split("/")
    return ["/".join(parts[i:]) for i in range(len(parts))]


def scan_dir(directory: Path) -> dict:
    """relative posix path -> sha256 for every regular file under directory (symlinks not followed)."""
    found = {}
    for dirpath, dirnames, filenames in os.walk(directory, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            if name in IGNORED_NAMES or name.startswith("._"):
                continue
            p = Path(dirpath) / name
            if p.is_symlink() or not p.is_file():
                continue
            found[p.relative_to(directory).as_posix()] = sha256_file(p)
    return found


def verify(inv: dict, directory: Path) -> dict:
    files = scan_dir(directory)
    by_hash = {}
    for rel, digest in files.items():
        by_hash.setdefault(digest, []).append(rel)
    known = {e["sha256"] for e in inv["originals"]} | {e["sha256"] for e in inv["derived"]}
    unknown = {rel for rel, d in files.items() if d not in known}

    report = {"present": [], "renamed": [], "changed": [], "missing": [],
              "derived_present": 0, "derived_missing": [], "extra": []}
    claimed = set()
    for e in inv["originals"]:
        copies = by_hash.get(e["sha256"], [])
        if copies:
            tails = set(_tails(e["path"]))
            same_name = [c for c in copies if any(c == t or c.endswith("/" + t) for t in tails)]
            if same_name:
                report["present"].append(e["path"])
            else:
                report["renamed"].append({"path": e["path"], "found_as": copies[0]})
            continue
        hit = None
        for tail in _tails(e["path"]):
            cands = sorted(c for c in unknown - claimed if c == tail or c.endswith("/" + tail))
            if cands:
                hit = cands[0]
                break
        if hit:
            claimed.add(hit)
            report["changed"].append({"path": e["path"], "found_as": hit})
        else:
            report["missing"].append(e["path"])
    for e in inv["derived"]:
        if e["sha256"] in by_hash:
            report["derived_present"] += 1
        else:
            report["derived_missing"].append(e["path"])
    report["extra"] = sorted(unknown - claimed)
    report["files_scanned"] = len(files)
    report["clean"] = not report["missing"] and not report["changed"]
    return report


def cmd_verify(root: Path, directory: str, label: str | None, as_json: bool, out) -> int:
    inv = load_inventory(root)
    d = Path(directory)
    if not d.is_dir():
        raise Refused(f"not a directory: {directory}")
    if label is not None:
        check_label(label)
    rep = verify(inv, d)
    n = len(inv["originals"])
    if as_json:
        out.write(dump({"label": label, **rep}))
    else:
        name = f"copy '{label}'" if label else "copy"
        ok = len(rep["present"]) + len(rep["renamed"])
        print(f"{name}: {rep['files_scanned']} files scanned", file=out)
        print(f"originals: {ok}/{n} present ({len(rep['renamed'])} under another name), "
              f"{len(rep['changed'])} changed, {len(rep['missing'])} missing", file=out)
        print(f"derived: {rep['derived_present']}/{len(inv['derived'])} present", file=out)
        print(f"extra: {len(rep['extra'])} files match nothing in the inventory", file=out)
        for e in rep["changed"]:
            print(f"changed  {e['path']}  (bytes differ at {e['found_as']})", file=out)
        for p in rep["missing"]:
            print(f"missing  {p}", file=out)
        for e in rep["renamed"]:
            print(f"renamed  {e['path']}  (identical bytes at {e['found_as']})", file=out)
        for p in rep["extra"]:
            print(f"extra    {p}", file=out)
        if rep["clean"]:
            print("clean: every original is present with identical bytes", file=out)
            if label:
                print(f"to record it: python3 tools/scan_backup.py record --label '{label}' --date {today_ny()}",
                      file=out)
        else:
            print("NOT CLEAN: missing or changed originals", file=out)
    return 0 if rep["clean"] else 1


# ---------------------------------------------------------------- record / status

def _local_path_re():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from public_guard import LOCAL_PATH_RE
        return LOCAL_PATH_RE
    except Exception:
        return None


def check_label(label: str) -> None:
    if "/" in label or "\\" in label or label.startswith("~") or re.match(r"^[A-Za-z]:", label):
        raise Refused("label looks like a path; give a name for the copy (e.g. 'archive disk'), never where it is")
    rx = _local_path_re()
    if rx is not None and rx.search(label):
        raise Refused("label looks like a path; give a name for the copy, never where it is")
    if not LABEL_RE.match(label):
        raise Refused("label must be 1-64 letters, digits, spaces or . _ - ( ) +, starting with a letter or digit")


def check_date(date: str) -> None:
    if not DATE_RE.match(date):
        raise Refused("date must be YYYY-MM-DD")
    try:
        dt.date.fromisoformat(date)
    except ValueError:
        raise Refused(f"not a date: {date}")
    if date > today_ny():
        raise Refused(f"date {date} is in the future")


def load_backups(root: Path) -> dict:
    p = root / BACKUPS
    if not p.is_file():
        return {"format": FORMAT_BACKUPS, "version": 1, "records": []}
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("format") != FORMAT_BACKUPS:
        raise Refused(f"{BACKUPS} is not a backup record")
    return data


def cmd_record(root: Path, label: str, date: str, out) -> int:
    check_label(label)
    check_date(date)
    data = load_backups(root)
    rec = {"label": label, "date": date}
    if rec in data["records"]:
        print(f"already recorded: '{label}' verified clean on {date}", file=out)
        return 0
    data["records"].append(rec)
    data["records"].sort(key=lambda r: (r["date"], r["label"]))
    data["note"] = ("Appended by tools/scan_backup.py record after `verify` reported a copy clean. "
                    "Labels and dates only; no paths.")
    (root / BACKUPS).write_text(dump({"format": data["format"], "version": data["version"],
                                      "note": data["note"], "records": data["records"]}), encoding="utf-8")
    print(f"recorded: '{label}' verified clean on {date}", file=out)
    return 0


def cmd_status(root: Path, out) -> int:
    data = load_backups(root)
    last = {}
    for r in data["records"]:
        if r["label"] not in last or r["date"] > last[r["label"]]:
            last[r["label"]] = r["date"]
    print(f"{len(last)} distinct labelled cop{'y' if len(last) == 1 else 'ies'} verified clean", file=out)
    for label, date in sorted(last.items(), key=lambda kv: (kv[1], kv[0]), reverse=True):
        print(f"  {date}  {label}", file=out)
    return 0


def main(argv=None, root: Path = ROOT, out=None) -> int:
    out = out or sys.stdout
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("inventory", help="write source/scan-inventory.json")
    p.add_argument("--check", action="store_true", help="exit 1 when the committed inventory is stale")
    p = sub.add_parser("verify", help="compare a backup directory with the inventory by hash")
    p.add_argument("dir")
    p.add_argument("--label")
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    p = sub.add_parser("record", help="record that a labelled copy verified clean on a date")
    p.add_argument("--label", required=True)
    p.add_argument("--date", required=True)
    sub.add_parser("status", help="labelled copies verified clean, and when")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "inventory":
            return cmd_inventory(root, a.check, out)
        if a.cmd == "verify":
            return cmd_verify(root, a.dir, a.label, a.json, out)
        if a.cmd == "record":
            return cmd_record(root, a.label, a.date, out)
        return cmd_status(root, out)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
