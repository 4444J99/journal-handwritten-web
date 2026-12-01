#!/usr/bin/env python3
"""Witness register: validate it, order a piece's witnesses and bound its date (JHW #268).

A witness is any dated record that a piece or one of its versions existed at a moment: a
notebook scan, a photo, an iOS note, a later notebook. The register is
``source/witnesses.json``; one record per witness, closed shape, defined in
``schemas/witness-record.schema.json`` and documented in ``docs/witnesses.md``.

    python3 tools/witnesses.py validate [--file F] [--no-corpus]
    python3 tools/witnesses.py chronology [--file F] [--piece P]
    python3 tools/witnesses.py build [--write]
    python3 tools/witnesses.py template --kind photo --piece p001 [--version V]

Rules this tool keeps:

- Confirmation belongs to the author. A record's ``status`` and ``decision`` are written by
  the author by hand; no function here sets or changes them. ``template`` always produces a
  ``pending_review`` record. Only ``confirmed`` records count anywhere (chronology, sidecar).
- Public-safe shape only: no text, titles, folders, file names, local paths, coordinates or
  street addresses. Place is city level at most. Unknown keys are refused.
- Two-Clock Rule: a scan's capture date is when the page was digitized, never a bound on
  when it was written. Scan witnesses are ordered with the rest but never bound a date.

Bounds. Each witness's capture date is an interval set by its precision (``2015-03`` is
2015-03-01 00:00 to 2015-03-31 23:59:59). A witness that ``shows`` the text proves it existed
by the end of that interval, so the latest possible date is the smallest such end. A witness
that ``predates`` the text (the surface photographed before the text was on it) proves it did
not exist before the start of that interval, so the earliest possible date is the largest such
start. Each bound names every witness that sets it. Times are compared as recorded wall-clock
time; a stated offset is kept in the record but not applied.

The reader sidecar ``site/data/witnesses.json`` holds the confirmed records only, in order.
"""
from __future__ import annotations

import argparse
import calendar
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTER = Path("source/witnesses.json")
SIDECAR = Path("site/data/witnesses.json")
CORPUS = Path("site/data/j.json")

FORMAT = "versforms-witnesses"
SIDECAR_FORMAT = "versforms-witnesses-reader"
FORMAT_VERSION = 1

KINDS = ("scan", "photo", "note", "notebook")
PRECISIONS = ("year", "month", "day", "time", "unknown")
DATE_SOURCES = ("metadata", "inscription", "author")
RELATIONS = ("shows", "predates")
STATUSES = ("pending_review", "confirmed", "rejected")
DECIDED = ("confirmed", "rejected")
NO_BOUND_KINDS = ("scan",)  # Two-Clock Rule

RECORD_KEYS = {"id", "kind", "captured", "device", "place", "link", "status", "decision"}
RECORD_REQUIRED = RECORD_KEYS - {"decision"}  # as the schema: every key present, null where unknown
CAPTURED_KEYS = {"value", "precision", "source"}
PLACE_KEYS = {"city", "region", "country"}
LINK_KEYS = {"pieceId", "versionId", "relation"}
DECISION_KEYS = {"by", "on"}

ID = re.compile(r"^wit-[a-z0-9]+(?:-[a-z0-9]+)*$")
PIECE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FORMS = {
    "year": re.compile(r"^\d{4}$"),
    "month": re.compile(r"^\d{4}-\d{2}$"),
    "day": DAY,
    "time": re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?$"),
}
MAX_LABEL = 80
# Anything that could carry a path, a URL or an address is refused in free-form labels.
PATHLIKE = re.compile(r"[/\\~]|:[/\\]|^file:|@")
DIGIT = re.compile(r"\d")


# ------------------------------------------------------------------ dates

def interval(captured):
    """(start, end) wall-clock datetimes for a captured date, or None when unknown/invalid."""
    if not isinstance(captured, dict):
        return None
    value, precision = captured.get("value"), captured.get("precision")
    try:
        if precision == "year" and FORMS["year"].match(value or ""):
            y = int(value)
            return datetime(y, 1, 1), datetime(y, 12, 31, 23, 59, 59)
        if precision == "month" and FORMS["month"].match(value or ""):
            y, m = (int(x) for x in value.split("-"))
            last = calendar.monthrange(y, m)[1]
            return datetime(y, m, 1), datetime(y, m, last, 23, 59, 59)
        if precision == "day" and DAY.match(value or ""):
            d = datetime.strptime(value, "%Y-%m-%d")
            return d, d + timedelta(hours=23, minutes=59, seconds=59)
        if precision == "time" and FORMS["time"].match(value or ""):
            wall = re.sub(r"(?:Z|[+-]\d{2}:\d{2})$", "", value)
            t = datetime.fromisoformat(wall)
            return t, t
    except ValueError:
        return None
    return None


def render(moment, precision):
    """A bound as text: a date, or a wall-clock time for time-precision witnesses."""
    if precision == "time":
        return moment.strftime("%Y-%m-%dT%H:%M:%S")
    return moment.strftime("%Y-%m-%d")


# ------------------------------------------------------------- validation

def _label_errors(value, name):
    if not isinstance(value, str) or not value.strip():
        return [f"{name} must be non-empty text"]
    errors = []
    if len(value) > MAX_LABEL:
        errors.append(f"{name} longer than {MAX_LABEL} characters")
    if PATHLIKE.search(value):
        errors.append(f"{name} looks like a path, address or URL")
    return errors


def record_errors(record, corpus=None):
    """Problems with one record. ``corpus`` maps piece id -> set of version ids, when known."""
    if not isinstance(record, dict):
        return ["not an object"]
    e = []
    extra = sorted(set(record) - RECORD_KEYS)
    if extra:
        e.append("unknown keys: " + ", ".join(extra))
    missing = sorted(RECORD_REQUIRED - set(record))
    if missing:
        e.append("missing keys: " + ", ".join(missing))
    if not ID.match(str(record.get("id") or "")):
        e.append("id must look like wit-<lowercase words and digits>")
    if record.get("kind") not in KINDS:
        e.append("kind must be one of " + ", ".join(KINDS))

    cap = record.get("captured")
    if not isinstance(cap, dict):
        e.append("captured must be an object")
    else:
        extra = sorted(set(cap) - CAPTURED_KEYS)
        if extra:
            e.append("captured: unknown keys: " + ", ".join(extra))
        missing = sorted(CAPTURED_KEYS - set(cap))
        if missing:
            e.append("captured: missing keys: " + ", ".join(missing))
        precision = cap.get("precision")
        if precision not in PRECISIONS:
            e.append("captured.precision must be one of " + ", ".join(PRECISIONS))
        elif precision == "unknown":
            if cap.get("value") is not None:
                e.append("captured.value must be null when precision is unknown")
            if cap.get("source") is not None:
                e.append("captured.source must be null when precision is unknown")
        else:
            if interval(cap) is None:
                e.append(f"captured.value does not match precision {precision!r}")
            if cap.get("source") not in DATE_SOURCES:
                e.append("captured.source must be one of " + ", ".join(DATE_SOURCES))

    device = record.get("device")
    if device is not None:
        e += _label_errors(device, "device")

    place = record.get("place")
    if place is not None:
        if not isinstance(place, dict) or not place:
            e.append("place must be null or an object with city, region or country")
        else:
            extra = sorted(set(place) - PLACE_KEYS)
            if extra:
                e.append("place: unknown keys (city level at most): " + ", ".join(extra))
            for key in sorted(set(place) & PLACE_KEYS):
                errs = _label_errors(place[key], f"place.{key}")
                if not errs and DIGIT.search(place[key]):
                    errs.append(f"place.{key} holds digits (street numbers and coordinates are not kept)")
                e += errs

    link = record.get("link")
    if not isinstance(link, dict):
        e.append("link must be an object")
    else:
        extra = sorted(set(link) - LINK_KEYS)
        if extra:
            e.append("link: unknown keys: " + ", ".join(extra))
        missing = sorted(LINK_KEYS - set(link))
        if missing:
            e.append("link: missing keys: " + ", ".join(missing))
        pid, vid = link.get("pieceId"), link.get("versionId")
        if not isinstance(pid, str) or not PIECE.match(pid):
            e.append("link.pieceId must be a piece id")
        if vid is not None and (not isinstance(vid, str) or not PIECE.match(vid)):
            e.append("link.versionId must be null or a version id")
        if link.get("relation") not in RELATIONS:
            e.append("link.relation must be one of " + ", ".join(RELATIONS))
        if corpus is not None and isinstance(pid, str):
            if pid not in corpus:
                e.append(f"link.pieceId {pid!r} is not a piece in {CORPUS}")
            elif isinstance(vid, str) and vid not in corpus[pid]:
                e.append(f"link.versionId {vid!r} is not a version of {pid}")

    status = record.get("status")
    if status not in STATUSES:
        e.append("status must be one of " + ", ".join(STATUSES))
    decision = record.get("decision")
    if status in DECIDED:
        if not isinstance(decision, dict) or set(decision) != DECISION_KEYS \
                or decision.get("by") != "author" or not DAY.match(str(decision.get("on") or "")):
            e.append(f'status {status} needs decision {{"by": "author", "on": "YYYY-MM-DD"}}')
    elif decision is not None:
        e.append("a pending record has no decision; only the author decides")
    return e


def validate_register(data, corpus=None):
    """(records, problems) for a register document. Records are returned only when valid."""
    if not isinstance(data, dict) or data.get("format") != FORMAT \
            or data.get("formatVersion") != FORMAT_VERSION or not isinstance(data.get("witnesses"), list):
        return [], [f"not a witness register (format {FORMAT!r}, formatVersion {FORMAT_VERSION}, witnesses list)"]
    extra = sorted(set(data) - {"format", "formatVersion", "witnesses"})
    problems = ["register: unknown keys: " + ", ".join(extra)] if extra else []
    records, seen = [], set()
    for i, record in enumerate(data["witnesses"]):
        errors = record_errors(record, corpus)
        rid = record.get("id") if isinstance(record, dict) else None
        if not errors and rid in seen:
            errors.append("duplicate id")
        if errors:
            problems += [f"{rid or '#' + str(i)}: {msg}" for msg in errors]
        else:
            seen.add(rid)
            records.append(record)
    return records, problems


def load_corpus(root):
    path = Path(root) / CORPUS
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return {p["id"]: {v["id"] for v in p.get("V", []) if "id" in v} for p in data.get("pieces", [])}


def load_register(path):
    path = Path(path)
    if not path.is_file():
        return None, [f"{path} missing"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return None, [f"{path}: not JSON: {exc}"]
    # None is the load-failure sentinel, so any parsed value that is not an object
    # (null included) is refused here with a problem, never passed on as "loaded".
    if not isinstance(data, dict):
        return None, [f"{path}: not a witness register (a JSON object is required)"]
    return data, []


# --------------------------------------------------------------- ordering

KIND_RANK = {k: i for i, k in enumerate(KINDS)}


def order_key(record):
    """Undated last; then by interval start, interval end, kind, id."""
    span = interval(record.get("captured"))
    if span is None:
        return (1, datetime.max, datetime.max, KIND_RANK.get(record.get("kind"), 99), record.get("id", ""))
    return (0, span[0], span[1], KIND_RANK.get(record.get("kind"), 99), record.get("id", ""))


def confirmed(records):
    return [r for r in records if r.get("status") == "confirmed"]


# ------------------------------------------------------------- chronology

def _bound(candidates, side):
    """The bound over (record, span) candidates: the largest start or the smallest end."""
    if not candidates:
        return None, []
    if side == "earliest":
        best = max(span[0] for _, span in candidates)
        setters = [r for r, span in candidates if span[0] == best]
    else:
        best = min(span[1] for _, span in candidates)
        setters = [r for r, span in candidates if span[1] == best]
    finest = "time" if any(r["captured"]["precision"] == "time" for r in setters) else "day"
    return render(best, finest), setters


def _evidence(setters):
    return [{"id": r["id"], "kind": r["kind"], "captured": r["captured"]["value"],
             "precision": r["captured"]["precision"], "relation": r["link"]["relation"],
             "versionId": r["link"].get("versionId")} for r in setters]


def _bounds(early, late):
    """Earliest and latest possible dates with their evidence, from candidate lists."""
    e_date, e_set = _bound(early, "earliest")
    l_date, l_set = _bound(late, "latest")
    earliest = {"date": e_date, "evidence": _evidence(e_set),
                "rule": "largest start of a confirmed witness that predates the text" if e_set
                else "no confirmed witness predates the text"}
    latest = {"date": l_date, "evidence": _evidence(l_set),
              "rule": "smallest end of a confirmed witness that shows the text" if l_set
              else "no confirmed witness shows the text"}
    consistent = not (e_set and l_set and
                      max(s[0] for _, s in early) > min(s[1] for _, s in late))
    return earliest, latest, consistent


def piece_chronology(records, piece_id, versions=()):
    """Order one piece's confirmed witnesses and bound its date (and each version's).

    ``records`` are valid register records (any status); only confirmed ones are used.
    ``versions`` names version ids to report even when no witness links to them.
    """
    mine = [r for r in records if r["link"]["pieceId"] == piece_id]
    sure = sorted(confirmed(mine), key=order_key)
    dated = [(r, interval(r["captured"])) for r in sure]
    usable = [(r, s) for r, s in dated if s is not None and r["kind"] not in NO_BOUND_KINDS]

    # The piece: any witness showing it or a version of it proves it existed; only a witness of
    # the piece as a whole proves it did not yet exist (an earlier version may predate a later one).
    early = [(r, s) for r, s in usable if r["link"]["relation"] == "predates" and r["link"].get("versionId") is None]
    late = [(r, s) for r, s in usable if r["link"]["relation"] == "shows"]
    earliest, latest, consistent = _bounds(early, late)

    out_versions = {}
    vids = sorted(set(versions) | {r["link"]["versionId"] for r in sure if r["link"].get("versionId")})
    for vid in vids:
        v_early = early + [(r, s) for r, s in usable
                           if r["link"]["relation"] == "predates" and r["link"].get("versionId") == vid]
        v_late = [(r, s) for r, s in usable
                  if r["link"]["relation"] == "shows" and r["link"].get("versionId") == vid]
        v_e, v_l, v_ok = _bounds(v_early, v_late)
        out_versions[vid] = {"earliest": v_e, "latest": v_l, "consistent": v_ok}

    witnesses = []
    for r, span in dated:
        witnesses.append({
            "id": r["id"], "kind": r["kind"],
            "captured": r["captured"]["value"], "precision": r["captured"]["precision"],
            "from": render(span[0], r["captured"]["precision"]) if span else None,
            "to": render(span[1], r["captured"]["precision"]) if span else None,
            "relation": r["link"]["relation"], "versionId": r["link"].get("versionId"),
            "bounds": span is not None and r["kind"] not in NO_BOUND_KINDS,
        })
    return {
        "pieceId": piece_id,
        "witnesses": witnesses,
        "earliest": earliest,
        "latest": latest,
        "consistent": consistent,
        "versions": out_versions,
        "unconfirmed": sum(1 for r in mine if r.get("status") == "pending_review"),
    }


def chronology(records, corpus=None, piece=None):
    """Chronologies for every piece with a witness (or the one asked for), in piece id order."""
    pieces = sorted({r["link"]["pieceId"] for r in records} | ({piece} if piece else set()))
    if piece:
        pieces = [piece]
    return [piece_chronology(records, pid, sorted((corpus or {}).get(pid, ()))) for pid in pieces]


# ----------------------------------------------------------------- sidecar

def sidecar_entry(r):
    entry = {
        "id": r["id"], "kind": r["kind"],
        "captured": {"value": r["captured"]["value"], "precision": r["captured"]["precision"]},
        "device": r.get("device"),
        "place": r.get("place"),
        "pieceId": r["link"]["pieceId"], "versionId": r["link"].get("versionId"),
        "relation": r["link"]["relation"],
    }
    return entry


def build_sidecar(records):
    """The reader sidecar: confirmed witnesses only, by piece, then in chronological order."""
    chosen = sorted(confirmed(records), key=lambda r: (r["link"]["pieceId"], order_key(r)))
    return {"format": SIDECAR_FORMAT, "formatVersion": FORMAT_VERSION,
            "witnesses": [sidecar_entry(r) for r in chosen]}


def sidecar_text(sidecar):
    return json.dumps(sidecar, ensure_ascii=False, indent=1) + "\n"


def check(root):
    """Problems for tools/check.py: an invalid register, or a sidecar out of step with it."""
    root = Path(root)
    data, problems = load_register(root / REGISTER)
    if data is None:
        return problems
    records, problems = validate_register(data, load_corpus(root))
    if problems:
        return problems
    want = sidecar_text(build_sidecar(records))
    path = root / SIDECAR
    if not path.is_file():
        return [f"{SIDECAR} missing; run python3 tools/witnesses.py build --write"]
    if path.read_text(encoding="utf-8") != want:
        return [f"{SIDECAR} is out of step with {REGISTER}; run python3 tools/witnesses.py build --write"]
    return []


def template(kind, piece_id, version_id=None, relation="shows"):
    """A blank record for the author to fill in. Always pending: code never confirms."""
    return {
        "id": "wit-",
        "kind": kind,
        "captured": {"value": None, "precision": "unknown", "source": None},
        "device": None,
        "place": None,
        "link": {"pieceId": piece_id, "versionId": version_id, "relation": relation},
        "status": "pending_review",
    }


# --------------------------------------------------------------------- CLI

def _records(a, root, corpus):
    path = Path(a.file) if a.file else root / REGISTER
    data, problems = load_register(path)
    if data is None:
        return None, problems
    return validate_register(data, corpus)


def cmd_validate(a, root):
    corpus = None if a.no_corpus else load_corpus(root)
    records, problems = _records(a, root, corpus)
    for p in problems:
        print(p)
    if records is None:
        return 1
    n = len(confirmed(records))
    print(f"witnesses: {len(records)} valid ({n} confirmed), {len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_chronology(a, root):
    corpus = None if a.no_corpus else load_corpus(root)
    records, problems = _records(a, root, corpus)
    if records is None or problems:
        for p in problems:
            print(p, file=sys.stderr)
        print("refused: fix the register first", file=sys.stderr)
        return 1
    if a.piece and corpus is not None and a.piece not in corpus:
        print(f"no piece {a.piece!r} in {CORPUS}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(chronology(records, corpus, a.piece), ensure_ascii=False, indent=2) + "\n")
    return 0


def cmd_build(a, root):
    data, problems = load_register(root / REGISTER)
    records = []
    if data is not None:
        records, problems = validate_register(data, load_corpus(root))
    if problems:
        for p in problems:
            print(p)
        print("refused: fix the register first; sidecar unchanged")
        return 1
    text = sidecar_text(build_sidecar(records))
    path = root / SIDECAR
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        print(f"{SIDECAR} up to date ({len(confirmed(records))} confirmed witness(es))")
        return 0
    if not a.write:
        print(f"{SIDECAR} is stale; run with --write")
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"wrote {SIDECAR}; run python3 tools/check.py --write to record its checksum")
    return 0


def cmd_template(a, root):
    sys.stdout.write(json.dumps(template(a.kind, a.piece, a.version, a.relation), indent=2) + "\n")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check the register (or --file) against the schema and corpus")
    c = sub.add_parser("chronology", help="order each piece's confirmed witnesses and bound its date")
    for p in (v, c):
        p.add_argument("--file", help=f"a register other than {REGISTER}")
        p.add_argument("--no-corpus", action="store_true", help=f"do not check links against {CORPUS}")
    c.add_argument("--piece", help="one piece only")
    b = sub.add_parser("build", help=f"check or regenerate {SIDECAR}")
    b.add_argument("--write", action="store_true")
    t = sub.add_parser("template", help="print a blank pending record to fill in by hand")
    t.add_argument("--kind", required=True, choices=KINDS)
    t.add_argument("--piece", required=True)
    t.add_argument("--version")
    t.add_argument("--relation", default="shows", choices=RELATIONS)
    a = ap.parse_args(argv)
    root = Path(a.root)
    return {"validate": cmd_validate, "chronology": cmd_chronology,
            "build": cmd_build, "template": cmd_template}[a.cmd](a, root)


if __name__ == "__main__":
    sys.exit(main())
