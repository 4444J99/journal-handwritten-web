#!/usr/bin/env python3
"""Ingest photo capture metadata into capture records bound to notebook page ids (JHW #624).

Step 3 of the variorum architecture review (docs/chats/2026-11-28-variorum-architecture-review.md).
Reads a folder of images or a JSON export of capture metadata and writes one capture record per
distinct file under ``source/captures/``. Contract and fields: ``docs/captures.md`` and
``docs/schemas/capture-v1.schema.json``.

    python3 tools/ingest_captures.py --folder DIR [--pages-map map.json]   # dry run
    python3 tools/ingest_captures.py --export export.json --write
    python3 tools/ingest_captures.py --folder DIR --write --force
    python3 tools/ingest_captures.py validate [--dir source/captures]

Rules this tool keeps:

- Dry run unless ``--write``. Image bytes are only read (to fingerprint and to read EXIF with
  Pillow), never modified, copied or stored.
- Idempotent: a record identical to the one on disk is left alone. A record that differs is
  refused unless ``--force``.
- Privacy: GPS coordinates are never stored, only the fact that they were dropped. Place is a
  city name only, and only when the export states one. Device is make and model.
- Dates are evidence, not verdicts: each date field found is listed with its source, and the
  capture date is the best of them. A capture date is when the photo was taken, never a bound on
  when the text was written (Two-Clock Rule, docs/dates.md). File modification times are not
  evidence and are never read.
- No poem text and no file names or paths are stored: the record holds the content fingerprint.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = Path("source/captures")
INVENTORY = Path("source/scan-inventory.json")

FORMAT = "versforms-capture"
FORMAT_VERSION = 1
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".webp")

# EXIF tag id -> name; only these are ever stored. GPS (tag 0x8825) is deliberately absent.
EXIF_TAGS = {
    0x010F: "Make", 0x0110: "Model", 0x0112: "Orientation", 0x0131: "Software",
    0x0132: "DateTime", 0x829A: "ExposureTime", 0x829D: "FNumber", 0x8827: "ISOSpeedRatings",
    0x9003: "DateTimeOriginal", 0x9004: "DateTimeDigitized", 0x920A: "FocalLength",
    0x9209: "Flash", 0xA434: "LensModel",
}
EXIF_NAMES = tuple(EXIF_TAGS.values())
DATE_FIELDS = ("DateTimeOriginal", "DateTimeDigitized", "DateTime")  # best evidence first
GPS_KEYS = ("gps", "GPS", "GPSInfo", "latitude", "longitude", "lat", "lon", "lng")

SHA_RE = re.compile(r"^[0-9a-f]{64}$")
EXIF_DATE_RE = re.compile(r"^(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
RECORD_KEYS = {"format", "formatVersion", "id", "fingerprint", "bytes", "pageId", "dimensions",
               "captured", "evidence", "device", "place", "exif", "dropped", "uncertainties"}
UNCERTAINTIES = ("date-fields-disagree", "image-unreadable", "no-capture-date", "no-device",
                 "no-dimensions", "unbound-page")
CAPTURED_KEYS = {"value", "precision", "source"}


class IngestError(Exception):
    pass


def norm_date(value):
    """EXIF 'YYYY:MM:DD HH:MM:SS' or ISO 'YYYY-MM-DDTHH:MM:SS' -> ISO wall-clock, else None."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    m = EXIF_DATE_RE.match(text)
    if m:
        text = "%s-%s-%sT%s:%s:%s" % m.groups()
    if not ISO_DATE_RE.match(text) or text.startswith("0000"):
        return None
    try:
        datetime.strptime(text, "%Y-%m-%dT%H:%M:%S")  # full calendar check (month length, leap years)
    except ValueError:
        return None
    return text


def clean_scalar(value):
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    if isinstance(value, str):
        value = value.replace("\x00", "").strip()
        return value or None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    try:  # PIL IFDRational and tuples of them
        return round(float(value), 6)
    except (TypeError, ValueError):
        return None


def filter_exif(raw):
    """Keep allow-listed EXIF fields with usable values. Anything else, GPS included, is dropped."""
    out = {}
    for name in EXIF_NAMES:
        if name in raw:
            value = clean_scalar(raw[name])
            if value is not None:
                out[name] = value
    return out


def had_gps(raw_meta):
    exif = raw_meta.get("exif")
    return any(key in raw_meta for key in GPS_KEYS) or (
        isinstance(exif, dict) and any(key in exif for key in GPS_KEYS))


def make_record(fingerprint, size, page_id, width, height, exif, city=None, gps_seen=False,
                readable=True):
    exif = filter_exif(exif)
    evidence = []
    for field in DATE_FIELDS:
        iso = norm_date(exif.get(field))
        if iso:
            evidence.append({"field": field, "value": iso, "source": "exif:" + field})
    uncertainties = []
    if evidence:
        best = evidence[0]
        captured = {"value": best["value"], "precision": "time", "source": best["source"]}
        if len({e["value"] for e in evidence}) > 1:
            uncertainties.append("date-fields-disagree")
    else:
        captured = {"value": None, "precision": "unknown", "source": "none"}
        uncertainties.append("no-capture-date")
    device = {k: exif[k] for k in ("Make", "Model") if isinstance(exif.get(k), str)}
    if not device:
        uncertainties.append("no-device")
    if width is None or height is None:
        uncertainties.append("no-dimensions")
    if not readable:
        uncertainties.append("image-unreadable")
    if page_id is None:
        uncertainties.append("unbound-page")
    record = {
        "format": FORMAT, "formatVersion": FORMAT_VERSION,
        "id": "capture:" + fingerprint[:16], "fingerprint": "sha256:" + fingerprint,
        "bytes": size, "pageId": page_id,
        "dimensions": {"width": width, "height": height} if width and height else None,
        "captured": captured, "evidence": evidence, "device": device or None,
        "place": {"city": city} if city else None,
        "exif": {k: v for k, v in exif.items() if k not in ("Make", "Model")},
        "dropped": ["gps"] if gps_seen else [],
        "uncertainties": sorted(uncertainties),
    }
    problems = validate_record(record)
    if problems:
        raise IngestError("; ".join(problems))
    return record


def validate_record(rec):
    """Closed-shape check; returns a list of problems (empty when valid)."""
    if not isinstance(rec, dict):
        return ["record is not an object"]
    p = []
    extra = set(rec) - RECORD_KEYS
    missing = RECORD_KEYS - set(rec)
    if extra:
        p.append("unknown keys: %s" % sorted(extra))
    if missing:
        p.append("missing keys: %s" % sorted(missing))
        return p
    if rec["format"] != FORMAT or rec["formatVersion"] != FORMAT_VERSION:
        p.append("wrong format or version")
    fp = rec["fingerprint"]
    if not (isinstance(fp, str) and fp.startswith("sha256:") and SHA_RE.match(fp[7:])):
        p.append("fingerprint must be sha256:<64 hex>")
    elif rec["id"] != "capture:" + fp[7:23]:
        p.append("id does not match the fingerprint")
    if not (isinstance(rec["bytes"], int) and rec["bytes"] >= 0):
        p.append("bytes must be a non-negative integer")
    if rec["pageId"] is not None and not (isinstance(rec["pageId"], str) and rec["pageId"]):
        p.append("pageId must be a string or null")
    d = rec["dimensions"]
    if d is not None and not (isinstance(d, dict) and set(d) == {"width", "height"}
                              and all(type(v) is int and v > 0 for v in d.values())):
        p.append("dimensions must be {width,height} positive integers or null")
    c = rec["captured"]
    if not (isinstance(c, dict) and set(c) == CAPTURED_KEYS):
        p.append("captured must have exactly value, precision, source")
    elif not isinstance(c["source"], str):
        p.append("captured.source must be a string")
    elif c["precision"] == "time":
        if not (isinstance(c["value"], str) and norm_date(c["value"]) == c["value"]):
            p.append("captured.value must be ISO wall-clock time")
    elif c["precision"] != "unknown" or c["value"] is not None:
        p.append("captured precision is time, or unknown with a null value")
    for e in rec["evidence"] if isinstance(rec["evidence"], list) else [None]:
        if not (isinstance(e, dict) and set(e) == {"field", "value", "source"}
                and e["field"] in DATE_FIELDS and isinstance(e["value"], str)
                and isinstance(e["source"], str) and norm_date(e["value"]) == e["value"]):
            p.append("evidence entries need field, ISO value, source")
            break
    if rec["device"] is not None and not (
            isinstance(rec["device"], dict) and rec["device"] and set(rec["device"]) <= {"Make", "Model"}
            and all(isinstance(v, str) and v for v in rec["device"].values())):
        p.append("device holds Make and Model only")
    pl = rec["place"]
    if pl is not None and not (isinstance(pl, dict) and set(pl) == {"city"}
                               and isinstance(pl["city"], str) and pl["city"]):
        p.append("place holds a city name only (no coordinates)")
    if not (isinstance(rec["exif"], dict) and set(rec["exif"]) <= set(EXIF_NAMES)
            and not {"Make", "Model"} & set(rec["exif"])
            and all(isinstance(v, (str, int, float)) and not isinstance(v, bool)
                    for v in rec["exif"].values())):
        p.append("exif holds allow-listed fields only")
    if rec["dropped"] not in ([], ["gps"]):
        p.append("dropped is [] or ['gps']")
    u = rec["uncertainties"]
    if not (isinstance(u, list) and all(isinstance(x, str) and x in UNCERTAINTIES for x in u)
            and u == sorted(u)):
        p.append("uncertainties must be a sorted list of documented values")
    return p


def known_pages(root=ROOT):
    path = root / INVENTORY
    if not path.is_file():
        return set()
    data = json.loads(path.read_text(encoding="utf-8"))
    return {o["page"] for o in data.get("originals", []) if o.get("kind") == "page" and o.get("page")}


def read_image(path):
    """(fingerprint hex, size, width, height, exif dict, gps_seen) from one file; read-only."""
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover
        raise IngestError("Pillow is required to read images") from exc
    data = path.read_bytes()
    exif, width, height, gps, readable = {}, None, None, False, False
    try:
        with Image.open(path) as img:
            img.load()  # decode pixels: a truncated or corrupt stream raises here
            width, height = img.size
            readable = True
            raw = img.getexif()
            gps = 0x8825 in raw
            exif = {EXIF_TAGS[t]: v for t, v in raw.items() if t in EXIF_TAGS}
            try:
                sub = raw.get_ifd(0x8769)
                exif.update({EXIF_TAGS[t]: v for t, v in sub.items() if t in EXIF_TAGS})
            except (KeyError, ValueError, AttributeError):
                pass
    except Exception:  # undecodable bytes (HEIC without a plugin, non-images): flagged, not hidden
        pass
    return hashlib.sha256(data).hexdigest(), len(data), width, height, exif, gps, readable


def load_pages_map(path):
    if path is None:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise IngestError("pages map must be an object of file name -> page id")
    return data


def entries_from_folder(folder, pages_map):
    folder = Path(folder)
    if not folder.is_dir():
        raise IngestError("not a folder: %s" % folder)
    out = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES):
        fp, size, w, h, exif, gps, readable = read_image(path)
        page = pages_map.get(path.name, path.stem)
        out.append({"label": path.name, "fingerprint": fp, "bytes": size, "page": page,
                    "width": w, "height": h, "exif": exif, "city": None, "gps": gps,
                    "readable": readable})
    return out


def export_stem(name):
    """Default page id for an export entry without a 'page' key: the file stem. An explicit
    "page": null requests an unbound record."""
    return Path(name).stem if isinstance(name, str) and name.strip() else None


def entries_from_export(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    items = data.get("captures") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise IngestError("export must be an object with a 'captures' list")
    out = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise IngestError("capture %d is not an object" % i)
        sha = str(item.get("sha256", "")).lower()
        if sha.startswith("sha256:"):
            sha = sha[7:]
        if not SHA_RE.match(sha):
            raise IngestError("capture %d: sha256 must be 64 hex digits" % i)
        city = item.get("city")
        out.append({"label": item.get("file") or "capture %d" % i, "fingerprint": sha,
                    "bytes": item.get("bytes", 0),
                    "page": item["page"] if "page" in item else export_stem(item.get("file")),
                    "width": item.get("width"), "height": item.get("height"),
                    "exif": item.get("exif") if isinstance(item.get("exif"), dict) else {},
                    "city": city.strip() if isinstance(city, str) and city.strip() else None,
                    "gps": had_gps(item), "readable": True})
    return out


def merge_entries(label, a, b):
    """Merge two entries for the same file content: fill gaps, reject conflicting values."""
    out = dict(a)
    for key in ("page", "width", "height", "city", "bytes"):
        if out.get(key) in (None, 0):
            out[key] = b.get(key)
        elif b.get(key) not in (None, 0, out[key]):
            raise IngestError("%s: conflicting %s for the same file content (%r, %r)"
                              % (label, key, out[key], b[key]))
    exif = {k: v for k, v in a["exif"].items() if clean_scalar(v) is not None}
    for key, value in b["exif"].items():
        if clean_scalar(value) is None:
            continue
        if key not in exif:
            exif[key] = value
        elif clean_scalar(exif[key]) != clean_scalar(value):
            raise IngestError("%s: conflicting EXIF %s for the same file content" % (label, key))
    out["exif"] = exif
    out["gps"] = a["gps"] or b["gps"]
    out["readable"] = a["readable"] or b["readable"]
    return out


def build_records(entries, pages=None):
    """Distinct records by fingerprint. Duplicate files merge (order-independent); conflicts are errors."""
    merged, notes = {}, []
    for e in entries:
        page = e["page"]
        if pages is not None and page is not None and page not in pages:
            raise IngestError("%s: unknown page id %r" % (e["label"], page))
        key = e["fingerprint"]
        if key in merged:
            notes.append("%s duplicates capture:%s" % (e["label"], key[:16]))
            merged[key] = merge_entries(e["label"], merged[key], e)
        else:
            merged[key] = e
    records = {}
    for key, e in merged.items():
        rec = make_record(key, e["bytes"], e["page"], e["width"], e["height"], e["exif"], e["city"],
                          e["gps"], e["readable"])
        records[rec["id"]] = rec
    return records, notes


def dump(rec):
    return json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def plan(records, out_dir):
    """id -> 'new' | 'unchanged' | 'differs'."""
    result = {}
    for rid, rec in sorted(records.items()):
        path = out_dir / (rid.replace(":", "-") + ".json")
        if not path.exists():
            result[rid] = "new"
        else:
            result[rid] = "unchanged" if path.read_text(encoding="utf-8") == dump(rec) else "differs"
    return result


def apply(records, out_dir, force=False):
    status = plan(records, out_dir)
    blocked = [r for r, s in status.items() if s == "differs"]
    if blocked and not force:
        raise IngestError("refusing to overwrite differing records without --force: %s" % ", ".join(blocked))
    out_dir.mkdir(parents=True, exist_ok=True)
    for rid, s in status.items():
        if s != "unchanged":
            (out_dir / (rid.replace(":", "-") + ".json")).write_text(dump(records[rid]), encoding="utf-8")
    return status


def validate_dir(out_dir):
    problems = []
    for path in sorted(out_dir.glob("*.json")) if out_dir.is_dir() else []:
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            problems.append("%s: %s" % (path.name, exc))
            continue
        problems += ["%s: %s" % (path.name, m) for m in validate_record(rec)]
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", nargs="?", choices=("ingest", "validate"), default="ingest")
    ap.add_argument("--folder")
    ap.add_argument("--export")
    ap.add_argument("--pages-map", help="JSON object: file name -> page id (default: file stem)")
    ap.add_argument("--out", default=str(ROOT / OUT_DIR))
    ap.add_argument("--dir", dest="vdir", default=str(ROOT / OUT_DIR))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--any-page", action="store_true", help="do not check page ids against the scan inventory")
    a = ap.parse_args(argv)
    try:
        if a.command == "validate":
            problems = validate_dir(Path(a.vdir))
            for m in problems:
                print("FAIL " + m)
            print("captures: %s" % ("OK" if not problems else "%d problem(s)" % len(problems)))
            return 1 if problems else 0
        if bool(a.folder) == bool(a.export):
            raise IngestError("give exactly one of --folder or --export")
        entries = (entries_from_folder(a.folder, load_pages_map(a.pages_map)) if a.folder
                   else entries_from_export(a.export))
        pages = None if a.any_page else known_pages()
        if pages is not None and not pages:
            raise IngestError("no page ids in %s to check against; pass --any-page to skip the check" % INVENTORY)
        records, notes = build_records(entries, pages)
        status = apply(records, Path(a.out), a.force) if a.write else plan(records, Path(a.out))
    except (IngestError, OSError, ValueError) as exc:
        print("ingest_captures: %s" % exc, file=sys.stderr)
        return 2
    for n in notes:
        print("note: " + n)
    for rid, s in status.items():
        print("%s %s page=%s" % (s if a.write or s != "new" else "would-write", rid, records[rid]["pageId"]))
    print("%s: %d record(s), %d duplicate(s)%s" % ("written" if a.write else "dry run", len(records),
                                                  len(notes), "" if a.write else " (use --write)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
