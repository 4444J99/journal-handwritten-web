#!/usr/bin/env python3
"""Date ranges: one honest range of writing for every piece and version (JHW #284).

    python3 tools/date_range.py build [--write]     # site/data/dates.json, the one computed value
    python3 tools/date_range.py show [--piece P]    # print ranges with the evidence that sets each bound
    python3 tools/date_range.py report [--strict]   # pieces whose currently shown date disagrees

The range is computed from the evidence the repository holds and is never narrower than that
evidence supports. Each bound names every item of evidence that sets it (ties list all of them).
A bound with no evidence is null: an explicit open end, not a guess.

Evidence, per version (a version sits on one or more notebook pages):

- set estimate: ``release/facsimile/set-C.json`` ``time.written`` (a spread's override where one is
  given), in any form the lighter gate accepts (``card_fields.parse_estimate``). It bounds both ends.
  A version on several pages takes the widest of its pages' estimates.
- chronology window: a ``photo_anchored`` or ``interpolated`` window ``source/chronology.json``
  gives the piece on that page (``card_fields.chronology_windows``). This is where notebook order
  and dated neighbouring pages count: the window names the photos either side. It bounds both ends.
- witnesses: confirmed records in ``source/witnesses.json`` (``tools/witnesses.py``): a witness that
  predates the piece (or this version) bounds the earliest date, one that shows this version bounds
  the latest. A date the author wrote or stated is a witness whose ``captured.source`` is
  ``inscription`` or ``author``. Times are taken to the day, which never narrows a bound.

The earliest date is the largest lower bound and the latest the smallest upper bound. A piece's
range is that of its first writing: the earliest of its versions' earliest dates, the earliest of
their latest dates, then narrowed by witnesses of the piece as a whole.

Considered and never used as a bound (``EXCLUDED``, written into the output): the scan time and
scan witnesses (Two-Clock Rule, docs/decisions.md 2026-11-25), the scan device, folder and file
names, notebook order on its own, and witnesses the author has not confirmed.

The output is deterministic: the same inputs give the same bytes. Nothing reads the clock.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import card_fields  # noqa: E402
import witnesses as W  # noqa: E402

OUT = Path("site/data/dates.json")
CORPUS = Path("site/data/j.json")
SET_FILE = Path("release/facsimile/set-C.json")
CHRONOLOGY = Path("source/chronology.json")
FORMAT = "versforms-dates"
FORMAT_VERSION = 1
GENERATOR = "date-range/1"
STATES = ("day", "range", "open", "conflict")

EXCLUDED = [
    {"source": "scan time",
     "reason": "release/facsimile/set-C.json time.scanned and the spreads' file times say when a page was "
               "digitized, never when it was written (Two-Clock Rule, docs/decisions.md 2026-11-25)"},
    {"source": "scan witnesses",
     "reason": "witnesses of kind scan in source/witnesses.json are ordered but never bound a date (Two-Clock Rule)"},
    {"source": "scan device",
     "reason": "time.scanned.device names the scanner and carries no date of writing"},
    {"source": "folder and file names",
     "reason": "site/data/j.json prov.path and the spread file names carry no date; private folder names are "
               "kept out of this repository"},
    {"source": "notebook order alone",
     "reason": "versions of one piece sit on pages far apart in the notebook (site/data/j.json groups), so a "
               "page's place in the order is not evidence of when it was written; order counts only through "
               "a dated window in source/chronology.json"},
    {"source": "unconfirmed witnesses",
     "reason": "only records the author has confirmed in source/witnesses.json count"},
]
DOC = ("The range of writing of every piece and version, computed by tools/date_range.py from the "
       "evidence the repository holds (docs/dates.md). A null bound is open: no evidence sets it. "
       "Built by python3 tools/date_range.py build --write; do not edit by hand.")


# ------------------------------------------------------------------ inputs

def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def load_inputs(root: Path = ROOT) -> dict:
    """Everything the computation reads, from a repository root. Missing optional files read as absent."""
    root = Path(root)
    corpus = _json(root / CORPUS) or {"pages": [], "pieces": []}
    register = _json(root / W.REGISTER)
    records = []
    if isinstance(register, dict):
        ids = {p["id"]: {v["id"] for v in p.get("V", [])} for p in corpus.get("pieces", [])}
        records, _ = W.validate_register(register, ids)  # invalid records are tools/check.py's to report
    return {"corpus": corpus, "set": _json(root / SET_FILE), "chronology": _json(root / CHRONOLOGY),
            "witnesses": records}


# ------------------------------------------------------------------ evidence

def _item(source: str, ref: str, value: str, basis) -> dict:
    return {"source": source, "ref": ref, "value": value, "basis": basis}


def set_estimates(set_doc, page: dict) -> tuple[str, str, dict] | None:
    """(earliest, latest, evidence) from the set's written estimate for one page, or None."""
    if not isinstance(set_doc, dict) or not isinstance(page, dict):
        return None  # the set estimate covers the notebook's own pages only
    tval = dict(set_doc.get("time") or {})
    spread = ((page.get("sp") or {}).get("k")) if isinstance(page, dict) else None
    over = (set_doc.get("spreads") or {}).get(spread) or {}
    tval.update(over)
    est = card_fields.parse_estimate(tval.get("written"))
    if not est:
        return None
    ref = str(SET_FILE) + " time.written" + (f" (spread {spread})" if "written" in over else "")
    return est[0], est[1], _item("set", ref, tval["written"], tval.get("written.basis"))


def _pick(cands: list[tuple[str, dict]], largest: bool) -> tuple[str | None, list[dict]]:
    """The bound over (date, evidence) candidates and every item that sets it, in a fixed order."""
    if not cands:
        return None, []
    best = max(d for d, _ in cands) if largest else min(d for d, _ in cands)
    items = []
    for d, ev in cands:
        if d == best and ev not in items:
            items.append(ev)
    return best, sorted(items, key=lambda e: (e["source"], e["ref"], e["value"], str(e["basis"])))


def _state(lo, hi) -> str:
    if lo is None or hi is None:
        return "open"
    if lo > hi:
        return "conflict"
    return "day" if lo == hi else "range"


def _range(lo, lo_ev, hi, hi_ev, lo_rule, hi_rule) -> dict:
    return {"earliest": {"date": lo, "rule": lo_rule if lo else "open: no evidence sets the earliest date",
                         "evidence": lo_ev},
            "latest": {"date": hi, "rule": hi_rule if hi else "open: no evidence sets the latest date",
                       "evidence": hi_ev},
            "state": _state(lo, hi),
            "span_days": ((dt.date.fromisoformat(hi) - dt.date.fromisoformat(lo)).days + 1
                          if lo and hi and lo <= hi else None)}


def _witness_item(e: dict) -> dict:
    return _item("witness", e["id"], e["captured"], f"{e['kind']} {e['relation']}")


def version_pages(v: dict) -> list[str]:
    pages = []
    for part in v.get("P") or []:
        if part and part[0] not in pages:
            pages.append(part[0])
    if not pages and v.get("pg"):
        pages.append(v["pg"])
    return pages


def compute(inputs: dict) -> dict:
    """The dates document: every piece in site/data/j.json order, each with its versions."""
    corpus, set_doc, chron = inputs["corpus"], inputs["set"], inputs["chronology"]
    pages = {p["id"]: p for p in corpus.get("pages", [])}
    out = []
    for piece in corpus.get("pieces", []):
        pid = piece["id"]
        vids = [v["id"] for v in piece.get("V", [])]
        wit = W.piece_chronology(inputs["witnesses"], pid, vids)
        versions = []
        for v in piece.get("V", []):
            on = version_pages(v)
            # each page: the set estimate and any chronology window narrow one another; the version
            # then runs from the earliest of its pages' starts to the latest of their ends.
            per_page = []
            for pg in on:
                p_lo, p_hi = [], []
                est = set_estimates(set_doc, pages.get(pg))
                if est:
                    p_lo.append((est[0], est[2]))
                    p_hi.append((est[1], est[2]))
                for w in card_fields.chronology_windows([pid], chron, pg):
                    basis = w["basis"] + (("; anchors " + " ".join(w["anchors"])) if w["anchors"] else "")
                    ev = _item("chronology", f"{w['piece']} {pg}", f"{w['start']}..{w['end']}", basis)
                    p_lo.append((w["start"], ev))
                    p_hi.append((w["end"], ev))
                per_page.append((_pick(p_lo, largest=True), _pick(p_hi, largest=False)))
            lo, hi = [], []
            page_conflicts = [x for x in per_page if x[0][0] and x[1][0] and x[0][0] > x[1][0]]
            if page_conflicts:
                # Do not let the hull across several pages conceal a conflict
                # already present on one constituent page.
                a = max(x[0][0] for x in page_conflicts)
                b = min(x[1][0] for x in page_conflicts)
                lo += [(a, e) for x in page_conflicts if x[0][0] == a for e in x[0][1]]
                hi += [(b, e) for x in page_conflicts if x[1][0] == b for e in x[1][1]]
            elif per_page and all(a for (a, _), _ in per_page):
                a = min(a for (a, _), _ in per_page)
                lo += [(a, e) for (pa, evs), _ in per_page if pa == a for e in evs]
            if not page_conflicts and per_page and all(b for _, (b, _) in per_page):
                b = max(b for _, (b, _) in per_page)
                hi += [(b, e) for _, (pb, evs) in per_page if pb == b for e in evs]
            vw = wit["versions"].get(v["id"]) or {}
            for side, bucket in (("earliest", lo), ("latest", hi)):
                b = vw.get(side) or {}
                if b.get("date"):
                    bucket += [(b["date"][:10], _witness_item(e)) for e in b["evidence"]]
            a, a_ev = _pick(lo, largest=True)
            b, b_ev = _pick(hi, largest=False)
            r = _range(a, a_ev, b, b_ev,
                       "earliest start of its pages (set estimate narrowed by chronology windows), raised by witnesses that predate it",
                       "latest end of its pages (set estimate narrowed by chronology windows), lowered by witnesses that show it")
            versions.append({"versionId": v["id"], "pages": on, **r})

        # the piece: its first writing
        lo, hi = [], []
        if versions and all(x["earliest"]["date"] for x in versions):
            a = min(x["earliest"]["date"] for x in versions)
            lo += [(a, ev) for x in versions if x["earliest"]["date"] == a for ev in x["earliest"]["evidence"]]
        if wit["earliest"]["date"]:
            lo += [(wit["earliest"]["date"][:10], _witness_item(e)) for e in wit["earliest"]["evidence"]]
        dated = [x for x in versions if x["latest"]["date"]]
        if dated:
            b = min(x["latest"]["date"] for x in dated)
            hi += [(b, ev) for x in dated if x["latest"]["date"] == b for ev in x["latest"]["evidence"]]
        if wit["latest"]["date"]:
            hi += [(wit["latest"]["date"][:10], _witness_item(e)) for e in wit["latest"]["evidence"]]
        a, a_ev = _pick(lo, largest=True)
        b, b_ev = _pick(hi, largest=False)
        r = _range(a, a_ev, b, b_ev,
                   "earliest of the versions' earliest dates, raised by witnesses that predate the piece",
                   "earliest of the versions' latest dates: the piece existed once any version did")
        out.append({"pieceId": pid, **r, "unconfirmed": wit["unconfirmed"], "versions": versions})
    page_list = [compute_page(out, pg["id"], pg, set_doc) for pg in corpus.get("pages", [])]
    return {"format": FORMAT, "formatVersion": FORMAT_VERSION, "generator": GENERATOR, "_doc": DOC,
            "excluded": EXCLUDED, "pieces": out, "pages": page_list}


def text(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=1) + "\n"


def build(root: Path = ROOT) -> dict:
    return compute(load_inputs(root))


def load(root: Path = ROOT) -> dict:
    """The one computed value: site/data/dates.json, or the same computation when the file is absent."""
    doc = _json(Path(root) / OUT)
    return doc if isinstance(doc, dict) and doc.get("format") == FORMAT else build(root)


def check(root: Path = ROOT) -> list[str]:
    """Problems for tools/check.py: the dates file is missing or out of step with its inputs."""
    root = Path(root)
    if not (root / CORPUS).is_file():
        return []
    path = root / OUT
    if not path.is_file():
        return [f"{OUT} missing; run python3 tools/date_range.py build --write"]
    if path.read_text(encoding="utf-8") != text(build(root)):
        return [f"{OUT} is out of step with its evidence; run python3 tools/date_range.py build --write"]
    return []


# ------------------------------------------------------------------ the page (card and caption)

def page_versions(doc: dict, page_id: str) -> list[tuple[str, dict]]:
    """(pieceId, version range) for every version with a part on the page, in document order."""
    return [(p["pieceId"], v) for p in doc.get("pieces", []) for v in p["versions"] if page_id in v["pages"]]


def compute_page(pieces: list[dict], page_id: str, page: dict | None, set_doc) -> dict:
    """The range of the writing on one page. With versions on it: from the earliest version's start to the
    latest version's end (the hull, never narrower than any of them). With none (a page whose writing is
    not a reader piece): the page's own set estimate, or open."""
    vs = [v for p in pieces for v in p["versions"] if page_id in v["pages"]]
    lo = hi = None
    lo_ev, hi_ev = [], []
    if vs:
        if all(v["earliest"]["date"] for v in vs):
            lo = min(v["earliest"]["date"] for v in vs)
            lo_ev = _pick([(lo, e) for v in vs if v["earliest"]["date"] == lo for e in v["earliest"]["evidence"]], True)[1]
        if all(v["latest"]["date"] for v in vs):
            hi = max(v["latest"]["date"] for v in vs)
            hi_ev = _pick([(hi, e) for v in vs if v["latest"]["date"] == hi for e in v["latest"]["evidence"]], False)[1]
        rules = ("earliest start of the versions on the page", "latest end of the versions on the page")
    else:
        est = set_estimates(set_doc, page)
        if est:
            lo, hi, lo_ev, hi_ev = est[0], est[1], [est[2]], [est[2]]
        rules = ("the page's set estimate (no reader piece on the page)",) * 2
    pids = sorted({p["pieceId"] for p in pieces for v in p["versions"] if page_id in v["pages"]})
    return {"pageId": page_id, **_range(lo, lo_ev, hi, hi_ev, *rules), "pieces": pids}


def page_range(doc: dict, page_id: str) -> dict:
    """The page's range from the dates document (open when the page is not in it)."""
    for p in doc.get("pages", []):
        if p["pageId"] == page_id:
            return p
    return {"pageId": page_id, **_range(None, [], None, [], "", ""), "pieces": []}


# ------------------------------------------------------------------ report

def _shown(lo, hi) -> str:
    return f"{lo or 'open'}..{hi or 'open'}"


def _interval(text_value) -> tuple[str, str] | None:
    """A shown date as (first day, last day): YYYY, YYYY-MM, YYYY-MM-DD or a written estimate form."""
    if not isinstance(text_value, str):
        return None
    est = card_fields.parse_estimate(text_value)
    if est:
        return est
    try:
        if len(text_value) == 4:
            return card_fields._bound(text_value, None, None, False), card_fields._bound(text_value, None, None, True)
        if len(text_value) == 7:
            y, m = text_value.split("-")
            return card_fields._bound(y, m, None, False), card_fields._bound(y, m, None, True)
        if len(text_value) == 10:
            d = dt.date.fromisoformat(text_value).isoformat()
            return d, d
    except ValueError:
        return None
    return None


def _card_rows(card: list) -> dict:
    return {k: v for dom in card if dom.get("domain") == "time" for k, v in dom.get("rows", [])}


def disagreements(root: Path = ROOT, doc: dict | None = None) -> list[dict]:
    """Every place a date is shown that does not match the computed value, in a fixed order.

    Shown dates: the card rows in site/data/cards.json (earliest, latest, precision); a version's
    own date in site/data/j.json (the reader's version label), which must fall inside the computed
    range; the card of every package under release/posts/ (local, git-ignored); and the set's
    written estimate, which disagrees when the evidence conflicts with it."""
    root = Path(root)
    doc = doc or load(root)
    corpus = _json(root / CORPUS) or {"pieces": []}
    found = []

    def add(piece, where, shown, computed):
        found.append({"pieceId": piece, "where": where, "shown": shown, "computed": computed})

    def card_check(page_id, rows, where):
        want = page_range(doc, page_id)
        got = (rows.get("earliest"), rows.get("latest"))
        null = lambda x: None if x in (None, "null", card_fields.UNKNOWN) else x  # noqa: E731
        if (null(got[0]), null(got[1])) != (want["earliest"]["date"], want["latest"]["date"]) \
                or rows.get("precision") != want["state"]:
            for piece in want["pieces"] or [f"(page {page_id})"]:
                add(piece, where, f"{_shown(null(got[0]), null(got[1]))} {rows.get('precision')}",
                    f"{_shown(want['earliest']['date'], want['latest']['date'])} {want['state']}")

    cards = _json(root / "site" / "data" / "cards.json") or {}
    for page_id in sorted((cards.get("pages") or {})):
        card_check(page_id, _card_rows(cards["pages"][page_id].get("card") or []), f"site/data/cards.json {page_id}")

    posts = root / "release" / "posts"
    if posts.is_dir():
        for card_path in sorted(posts.glob("*/vf-*/card.json")):
            man = _json(card_path.parent / "manifest.json") or {}
            page_id = man.get("page")
            if not page_id:
                continue
            rows = (_json(card_path) or {}).get("time") or {}
            card_check(page_id, rows, f"{card_path.relative_to(root).as_posix()}")

    ranges = {(p["pieceId"], v["versionId"]): v for p in doc["pieces"] for v in p["versions"]}
    for piece in corpus.get("pieces", []):
        for v in piece.get("V", []):
            if v.get("d") is None:
                continue
            r = ranges.get((piece["id"], v["id"]))
            iv = _interval(str(v["d"]))
            lo, hi = (r["earliest"]["date"], r["latest"]["date"]) if r else (None, None)
            if iv is None or (lo and iv[0] < lo) or (hi and iv[1] > hi):
                add(piece["id"], f"site/data/j.json {v['id']} d", str(v["d"]), _shown(lo, hi))

    for p in doc["pieces"]:
        for v in p["versions"]:
            if v["state"] == "conflict":
                sets = sorted({e["value"] for e in v["earliest"]["evidence"] + v["latest"]["evidence"]
                               if e["source"] == "set"})
                add(p["pieceId"], f"time.written {v['versionId']}", " ".join(sets) or "null",
                    f"{_shown(v['earliest']['date'], v['latest']['date'])} conflict")
    return sorted(found, key=lambda f: (f["pieceId"], f["where"]))


# ------------------------------------------------------------------ cli

def _evidence_line(items: list[dict]) -> str:
    return "; ".join(f"{e['source']} {e['ref']} {e['value']}" + (f" ({e['basis']})" if e["basis"] else "")
                     for e in items) or "none"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", type=Path, default=ROOT)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="compute site/data/dates.json (dry run unless --write)")
    b.add_argument("--write", action="store_true")
    s = sub.add_parser("show", help="print each piece's range and the evidence that sets each bound")
    s.add_argument("--piece")
    r = sub.add_parser("report", help="pieces whose currently shown date disagrees with the computed range")
    r.add_argument("--strict", action="store_true", help="exit 1 when any disagreement is found")
    a = ap.parse_args(argv)
    root = a.root

    if a.cmd == "build":
        body = text(build(root))
        path = root / OUT
        same = path.is_file() and path.read_text(encoding="utf-8") == body
        if a.write and not same:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
            print(f"wrote {OUT}")
        else:
            print(f"{OUT}: " + ("up to date" if same else "differs (run with --write)"))
        return 0 if same or a.write else 1

    doc = build(root)
    if a.cmd == "show":
        pieces = [p for p in doc["pieces"] if not a.piece or p["pieceId"] == a.piece]
        if a.piece and not pieces:
            print(f"no piece {a.piece}", file=sys.stderr)
            return 2
        for p in pieces:
            print(f"{p['pieceId']}  {_shown(p['earliest']['date'], p['latest']['date'])}  {p['state']}")
            print(f"  earliest: {_evidence_line(p['earliest']['evidence'])}")
            print(f"  latest:   {_evidence_line(p['latest']['evidence'])}")
            for v in p["versions"]:
                print(f"  {v['versionId']}  {_shown(v['earliest']['date'], v['latest']['date'])}  {v['state']}")
        return 0

    found = disagreements(root, doc)
    for f in found:
        print(f"{f['pieceId']}  {f['where']}  shown {f['shown']}  computed {f['computed']}")
    print(f"disagreements: {len(found)} across {len({f['pieceId'] for f in found})} piece(s)")
    return 1 if (a.strict and found) else 0


if __name__ == "__main__":
    sys.exit(main())
