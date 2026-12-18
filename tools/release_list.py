#!/usr/bin/env python3
"""The release list of the daily facsimile lane: what was posted, withdrawn, re-posted, re-dated (JHW #293).

release/facsimile/posted.json holds posting evidence and changes, only ever added to:

- `posted`: {page id: YYYY-MM-DD}, the first posting of each page, as `facsimile_post.py posted`
  wrote it. An entry is never rewritten.
- `posted_ranges`: {page id: {"start": D0, "end": D1}} for a confirmed first posting
  with inclusive bounds. A later exact receipt can supplement it within those bounds.
- `changes`: a list of dated operations, in the order they were recorded. Each is one of

      {"op": "withdrawn", "page": P, "date": D, "reason": null, "recorded": R}
      {"op": "reposted", "page": P, "date": D, "recorded": R}
      {"op": "date-corrected", "page": P, "was": D0, "date": D, "recorded": R}

  `withdrawn` takes a posted page down on day D. `reason` is the author's stated reason, in the
  author's words, or null until the author gives one; no tool writes one on its own.
  `reposted` puts a withdrawn page up again on day D. `date-corrected` says the posting of P
  recorded as D0 (the first posting or a re-post) in fact went up on D. `recorded` is the day
  the operation was written down (America/New_York).

Nothing here rewrites an entry: every view is a replay of `posted` followed by `changes`. A
page's postings and withdrawals, after corrections, must alternate in time (posted, withdrawn,
re-posted, withdrawn, ...), with no day earlier than the one before it; `problems` says where they
do not. The views every reader of the list uses:

- `current(doc)`: {page: day of its current posting} for pages that are up now. The edition and
  reader cards, the search index and the public build read this.
- `first_posted(doc)`: {page: day of its first posting, corrected}, withdrawn pages included
  (they were published). The deposit reads this.
- `withdrawn(doc)`: {page: day withdrawn} for pages that are down now.
- `recorded(doc)`: every page the list names, up or down. The queue passes over all of them: a
  withdrawn page is not slated again until the author's re-post is recorded.
- `postings(doc)`: [(page, day, "posted"|"reposted")] for the posting log's day places.

    python3 tools/facsimile_post.py withdraw  --page P --date D [--reason TEXT]
    python3 tools/facsimile_post.py repost    --page P --date D
    python3 tools/facsimile_post.py redate    --page P --was D0 --date D
    python3 tools/facsimile_post.py history   [--page P]

Every one of these acts on the author's word only. The module needs nothing outside the
standard library.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
POSTED_REL = Path("release") / "facsimile" / "posted.json"
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TOP_KEYS = ("_doc", "posted", "posted_ranges", "packages", "changes")
OPS = ("withdrawn", "reposted", "date-corrected")
FIELDS = {
    "withdrawn": {"op", "page", "date", "reason", "recorded"},
    "reposted": {"op", "page", "date", "recorded"},
    "date-corrected": {"op", "page", "was", "date", "recorded"},
}


class Refused(ValueError):
    """An operation the list cannot take: it would contradict what is already recorded."""


def iso_day(text) -> str | None:
    """The text when it is a real calendar date written YYYY-MM-DD, else None."""
    if not isinstance(text, str) or not DAY.match(text):
        return None
    try:
        return text if dt.date.fromisoformat(text).isoformat() == text else None
    except ValueError:
        return None


def today_ny() -> str:
    return dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def _no_duplicate_keys(pairs):
    seen = set()
    for key, _ in pairs:
        if key in seen:
            raise ValueError(f"{POSTED_REL}: the key {key!r} appears twice in one object (a duplicate entry; "
                             "JSON would silently keep only the last)")
        seen.add(key)
    return dict(pairs)


def parse(text: str) -> dict:
    """The record read strictly: ValueError with a plain message for text that is not JSON, for a
    duplicate key anywhere in it, and for a top level that is not an object."""
    def _constant(name):
        raise ValueError(f"{POSTED_REL}: {name} is not standard JSON")
    try:
        doc = json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_constant=_constant)
    except json.JSONDecodeError as e:
        raise ValueError(f"{POSTED_REL}: not valid JSON (line {e.lineno}, column {e.colno}: {e.msg}); "
                         "nothing was changed: restore the file from git before running again") from None
    if not isinstance(doc, dict):
        raise ValueError(f"{POSTED_REL} is not a JSON object")
    unknown = sorted(k for k in doc if k not in TOP_KEYS)
    if unknown:
        raise ValueError(f"{POSTED_REL}: unknown top-level key {unknown[0]!r} (allowed: {', '.join(TOP_KEYS)})")
    return doc


def read(path: Path) -> dict:
    """parse() of a file; bytes that are not UTF-8 are refused with the same plain ValueError."""
    try:
        text = Path(path).read_bytes().decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError(f"{POSTED_REL}: not valid UTF-8 text ({e.reason} at byte {e.start}); "
                         "nothing was changed: restore the file from git before running again") from None
    return parse(text)


def load(root: Path = ROOT) -> dict:
    p = Path(root) / POSTED_REL
    if not p.is_file():
        return {"posted": {}}
    return read(p)


def is_posting_range(value) -> bool:
    return (
        isinstance(value, dict)
        and set(value) == {"start", "end"}
        and iso_day(value["start"]) is not None
        and iso_day(value["end"]) is not None
        and value["start"] <= value["end"]
    )


def unresolved_ranges(doc: dict) -> dict:
    """Posting evidence whose exact first day is still unknown."""
    ranges = doc.get("posted_ranges", {})
    posted = doc.get("posted")
    if not isinstance(ranges, dict):
        return {}
    return {page: dates for page, dates in ranges.items()
            if is_posting_range(dates) and not (isinstance(posted, dict) and page in posted)}


def posting_range_label(dates: dict) -> str:
    return f"{dates['start']} through {dates['end']}"


def _first_day(value):
    """A `posted` entry's day: the entry itself, or its `date` when it is an object."""
    return value.get("date") if isinstance(value, dict) else value


# ------------------------------------------------------------------ the replay

def replay(doc: dict, order=None) -> tuple[dict, list[str]]:
    """-> ({page: timeline}, problems). A timeline is {"events": [...], "up": bool} where each
    event is {"kind": "posted"|"withdrawn"|"reposted", "date": D, "corrected_from": [D0, ...],
    "reason": ..., "recorded": R} in the order they happened."""
    problems: list[str] = []
    posted = doc.get("posted")
    if posted is None:
        posted = {}
    if not isinstance(posted, dict):
        return {}, [f"{POSTED_REL}: 'posted' is not an object"]
    pages: dict[str, dict] = {}
    for page in sorted(posted):
        day = _first_day(posted[page])
        if order is not None and page not in order:
            problems.append(f"record: {page} is not a page in the notebook order")
        if iso_day(posted[page]) is None:  # the record keeps the day itself; an object is read, not accepted
            problems.append(f"record: {page} has no date written YYYY-MM-DD")
        pages[page] = {"events": [{"kind": "posted", "date": day, "corrected_from": [], "recorded": None}],
                       "up": True}

    ranges = doc.get("posted_ranges", {})
    if not isinstance(ranges, dict):
        problems.append(f"{POSTED_REL}: 'posted_ranges' is not an object")
    else:
        for page, dates in ranges.items():
            if order is not None and page not in order:
                problems.append(f"record: {page} is not a page in the notebook order")
            if not is_posting_range(dates):
                problems.append(f"record: {page} needs an ordered start and end in YYYY-MM-DD")
            elif iso_day(posted.get(page)) and not dates["start"] <= posted[page] <= dates["end"]:
                problems.append(f"record: {page} first posting is outside its recorded range")
            if is_posting_range(dates) and page not in pages:
                # a range-only posting is up with no exact day: the event keeps the range, never a day
                pages[page] = {"events": [{"kind": "posted", "date": None, "range": dates, "corrected_from": [],
                                           "recorded": None}], "up": True}

    changes = doc.get("changes", [])
    if not isinstance(changes, list):
        return pages, problems + [f"{POSTED_REL}: 'changes' is not a list"]
    last_recorded = None
    for n, ch in enumerate(changes, 1):
        where = f"change {n}"
        if not isinstance(ch, dict) or ch.get("op") not in OPS:
            problems.append(f"{where}: not one of {', '.join(OPS)}")
            continue
        op, page = ch["op"], ch.get("page")
        where = f"change {n} ({op} {page})"
        if set(ch) != FIELDS[op]:
            problems.append(f"{where}: fields are {', '.join(sorted(ch))}, expected {', '.join(sorted(FIELDS[op]))}")
            continue
        bad_day = [k for k in ("date", "was", "recorded") if k in ch and iso_day(ch[k]) is None]
        if bad_day:
            problems.append(f"{where}: {', '.join(bad_day)} not a date written YYYY-MM-DD")
            continue
        if op == "withdrawn" and ch["reason"] is not None and not (isinstance(ch["reason"], str) and ch["reason"].strip()):
            problems.append(f"{where}: reason is the author's words or null")
            continue
        if last_recorded is not None and ch["recorded"] < last_recorded:
            problems.append(f"{where}: recorded {ch['recorded']}, before the change above it ({last_recorded}); "
                            "changes are only ever appended")
        last_recorded = max(last_recorded or ch["recorded"], ch["recorded"])
        if order is not None and page not in order:
            problems.append(f"{where}: {page} is not a page in the notebook order")
            continue
        t = pages.get(page)
        if t is None:
            problems.append(f"{where}: {page} was never posted")
            continue
        if op == "withdrawn":
            if not t["up"]:
                problems.append(f"{where}: {page} is already withdrawn")
                continue
            t["events"].append({"kind": "withdrawn", "date": ch["date"], "reason": ch["reason"],
                                "recorded": ch["recorded"]})
            t["up"] = False
        elif op == "reposted":
            if t["up"]:
                problems.append(f"{where}: {page} is up; only a withdrawn page is re-posted")
                continue
            t["events"].append({"kind": "reposted", "date": ch["date"], "corrected_from": [],
                                "recorded": ch["recorded"]})
            t["up"] = True
        else:
            if ch["was"] == ch["date"]:
                problems.append(f"{where}: the corrected date is the date it corrects")
                continue
            hits = [e for e in t["events"] if e["kind"] != "withdrawn" and e["date"] == ch["was"]]
            if len(hits) != 1:
                problems.append(f"{where}: {page} has {'no' if not hits else 'more than one'} posting on {ch['was']}")
                continue
            hits[0]["corrected_from"].append(ch["was"])
            hits[0]["date"] = ch["date"]
    if isinstance(ranges, dict):
        for page, dates in sorted(ranges.items()):
            first = pages.get(page, {}).get("events", [{}])[0].get("date")
            if is_posting_range(dates) and iso_day(first) and not dates["start"] <= first <= dates["end"] \
                    and iso_day(posted.get(page)) is not None and first != posted.get(page):
                problems.append(f"record: {page} first posting is corrected to {first}, outside its recorded range")
    for page, t in sorted(pages.items()):
        days = [e["date"] or e["range"]["start"] if e.get("range") else e["date"] for e in t["events"]]
        if all(iso_day(d) for d in days):
            for a, b, e in zip(days, days[1:], t["events"][1:]):
                if b < a:
                    problems.append(f"record: {page} {e['kind']} on {b}, before the step above it ({a})")
    return pages, problems


def problems(doc: dict, order=None) -> list[str]:
    return replay(doc, order)[1]


def _day(e: dict) -> str:
    """An event's day; a range-only posting reads as its range, never as one day."""
    return e["date"] if e["date"] is not None else posting_range_label(e["range"])


def _latest_posting(t: dict) -> str:
    return _day([e for e in t["events"] if e["kind"] != "withdrawn"][-1])


def current(doc: dict) -> dict[str, str]:
    """{page: day of its current posting} for every page that is up now, in page order. A page posted
    only within a range reads as that range ("D0 through D1") until an exact day or re-post is recorded."""
    pages, _ = replay(doc)
    return {p: _latest_posting(t) for p, t in pages.items() if t["up"]}


def first_posted(doc: dict) -> dict[str, str]:
    """{page: day of its first posting, corrected}, for every page ever posted."""
    pages, _ = replay(doc)
    return {p: t["events"][0]["date"] for p, t in pages.items() if t["events"][0]["date"] is not None}


def withdrawn(doc: dict) -> dict[str, str]:
    """{page: day it was withdrawn} for every page that is down now."""
    pages, _ = replay(doc)
    return {p: t["events"][-1]["date"] for p, t in pages.items() if not t["up"]}


def recorded(doc: dict) -> dict[str, str]:
    """{page: "D" (up, its current posting day) | "withdrawn D"} for every page the list names."""
    pages, _ = replay(doc)
    return {p: (_latest_posting(t) if t["up"] else f"withdrawn {t['events'][-1]['date']}")
            for p, t in pages.items()}


def postings(doc: dict) -> list[tuple[str, str, str]]:
    """[(page, day, "posted"|"reposted")] for every posting, corrected, sorted by day then page."""
    pages, _ = replay(doc)
    out = [(p, e["date"], e["kind"]) for p, t in pages.items() for e in t["events"]
           if e["kind"] != "withdrawn" and e["date"] is not None]
    return sorted(out, key=lambda x: (str(x[1]), x[0]))


def history(doc: dict, page: str | None = None) -> list[dict]:
    """Every step of every page (or one page), in page order then the order they happened."""
    pages, _ = replay(doc)
    out = []
    for p in sorted(pages):
        if page is not None and p != page:
            continue
        for e in pages[p]["events"]:
            if e.get("range"):
                out.append({"page": p, "kind": "posted", "date": posting_range_label(e["range"]),
                            "date_range": e["range"]})
                continue
            row = {"page": p, "kind": e["kind"], "date": e["date"]}
            if e.get("corrected_from"):
                row["corrected_from"] = list(e["corrected_from"])
            if e["kind"] == "withdrawn":
                row["reason"] = e["reason"]
            out.append(row)
    return out


def history_lines(rows: list[dict], vf=None) -> list[str]:
    vf = vf or (lambda p: None)
    lines = []
    for r in rows:
        tail = ""
        if r.get("corrected_from"):
            tail += "  (corrected from " + ", ".join(r["corrected_from"]) + ")"
        if r["kind"] == "withdrawn":
            tail += "  reason: " + ("none given" if r["reason"] is None else r["reason"])
        lines.append(f"{r['date']}  {vf(r['page']) or '-'}  {r['page']}  {r['kind']}{tail}")
    return lines


# ------------------------------------------------------------------ appending

def append(root: Path, op: str, page: str, date: str, *, was: str | None = None, reason: str | None = None,
           recorded_on: str | None = None, order=None) -> dict:
    """Append one operation to release/facsimile/posted.json and return it.

    Refused (nothing written) when the list as it stands has problems, or when the operation
    would give it one: withdrawing a page that is not up, re-posting one that is not withdrawn,
    correcting a posting that is not there, or a day out of sequence.
    """
    if op not in OPS:
        raise Refused(f"{op!r} is not one of {', '.join(OPS)}")
    recorded_on = recorded_on or today_ny()
    checks = [("--date", date), ("recorded", recorded_on)]
    if op == "date-corrected":
        checks.append(("--was", was))
    for name, value in checks:
        if iso_day(value) is None:
            raise Refused(f"{name} {value!r} is not a date written YYYY-MM-DD")
    if op == "withdrawn" and reason is not None and not reason.strip():
        raise Refused("--reason is the author's words; leave it out to record none")
    path = Path(root) / POSTED_REL
    doc = load(root)
    before = problems(doc, order)
    if before:
        raise Refused("the release list has problems; fix them first: " + "; ".join(before))
    entry: dict = {"op": op, "page": page}
    if op == "date-corrected":
        entry["was"] = was
    entry["date"] = date
    if op == "withdrawn":
        entry["reason"] = reason
    entry["recorded"] = recorded_on
    trial = dict(doc, changes=list(doc.get("changes") or []) + [entry])
    after = problems(trial, order)
    if after:
        raise Refused("; ".join(after))
    out = {}
    for k, v in doc.items():  # keep the file's own key order, with `changes` after `posted`
        if k == "changes":
            continue
        out[k] = v
        if k == "posted":
            out["changes"] = trial["changes"]
    out.setdefault("changes", trial["changes"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return entry
