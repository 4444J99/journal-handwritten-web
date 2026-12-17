#!/usr/bin/env python3
"""The posting log of the daily facsimile lane (journal-handwritten-web #250).

Three views of one record: what was posted on which day (release/facsimile/posted.json and
the POSTED markers in the package folders), what is slated next (the dated package folders
tools/facsimile_post.py queue builds under release/posts/), and the gaps between them.

    python3 tools/facsimile_post.py report    [--out-root DIR] [--today D] [--per-day N] [--days N] [--json FILE]
    python3 tools/facsimile_post.py dashboard [--out-root DIR] [--today D] [--per-day N] [--days N] [--out FILE]
    python3 tools/facsimile_post.py check     [--out-root DIR] [--per-day N]

`report` prints a text summary. `dashboard` writes a private HTML page (default
<out-root>/dashboard.html, git-ignored, linked from nowhere, never inside site/ or studio/)
with a thumbnail of each package's first slide. `check` exits 2 when two packages are slated
for the same slot or a posted package was rebuilt; tools/check.py runs the same check.

A slot is one of the --per-day places on a day (the author's pace, 1, 2 or 3; default 2). A day's
places are taken by the packages that passed the gate in that day's folder and by the posts
recorded for that day. Every finding names ids, pages, dates and folders only: no poem text.

The record is read through tools/release_list.py (#293): a page's posting day is its corrected
day, a re-post takes a place on the day it went up again, and a withdrawn page appears in the
history on the day it came down without taking a place.

Nothing here posts, builds, moves or deletes a package. The module needs no Pillow except for
the dashboard thumbnails.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import html
import io
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import release_list

ROOT = Path(__file__).resolve().parent.parent
POSTED_REL = Path("release") / "facsimile" / "posted.json"
DEFAULT_OUT_ROOT = ROOT / "release" / "posts"
DAY_DIR = re.compile(r"^\d{4}-\d{2}-\d{2}$")
VF_DIR = re.compile(r"^vf-\d{4}(-\d+)?$")
PACES = (1, 2, 3)   # 3: one set of three a day (#253: release in sets of three)
THUMB = 160


# ------------------------------------------------------------------ package folders

def _iso_day(text: str):
    """The text when it is a real calendar date written YYYY-MM-DD, else None."""
    if not isinstance(text, str) or not DAY_DIR.match(text):
        return None
    try:
        return text if dt.date.fromisoformat(text).isoformat() == text else None
    except ValueError:
        return None


def _manifest(d: Path) -> dict:
    m = d / "manifest.json"
    try:
        doc = json.loads(m.read_text()) if m.is_file() else {}
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def _package_dirs(out_root: Path, retired: bool = False):
    """Package folders tools/facsimile_post.py built, at out_root/<YYYY-MM-DD>/vf-NNNN.

    With retired=True, also those moved to out_root/_superseded/<start>/<YYYY-MM-DD>/vf-NNNN.
    Symlinked folders are never followed.
    """
    out_root = Path(out_root)
    if not out_root.is_dir():
        return
    bases = [out_root]
    sup = out_root / "_superseded"
    if retired and sup.is_dir() and not sup.is_symlink():
        bases += sorted(p for p in sup.iterdir() if p.is_dir() and not p.is_symlink())
    for base in bases:
        for day in sorted(p for p in base.iterdir()
                          if p.is_dir() and not p.is_symlink() and DAY_DIR.match(p.name)):
            for d in sorted(p for p in day.iterdir()
                            if p.is_dir() and not p.is_symlink() and VF_DIR.match(p.name)):
                if str(_manifest(d).get("tool", "")).startswith("facsimile-post/"):
                    yield d


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def packages(out_root: Path) -> list[dict]:
    """Every package folder, live and retired, with what its manifest and marker say."""
    out_root = Path(out_root)
    found = []
    for d in _package_dirs(out_root, retired=True):
        m = _manifest(d)
        rel = d.relative_to(out_root).as_posix()
        marker = d / "POSTED"
        found.append({
            "dir": d, "rel": rel, "retired": rel.startswith("_superseded/"),
            "page": m.get("page"), "id": m.get("id"), "date": m.get("date"),
            # a package over a platform limit (#278) is held like one that failed the gate
            "gate": "fail" if m.get("limits") == "fail" else m.get("gate"), "posted": marker.is_file(),
            "marker": _marker_day(marker) if marker.is_file() else None,
        })
    return found


def _marker_day(marker: Path) -> str:
    text = marker.read_text(errors="replace").strip()
    if _iso_day(text):
        return text
    return dt.datetime.fromtimestamp(marker.stat().st_mtime, ZoneInfo("America/New_York")).date().isoformat()


def altered_files(d: Path) -> list[str]:
    """Files of a package that differ from its manifest: changed, missing, or a slide it does not list."""
    m = _manifest(d)
    listed = m.get("files") if isinstance(m.get("files"), dict) else {}
    out = []
    for name, digest in sorted(listed.items()):
        p = d / name
        if not p.is_file():
            out.append(f"{name} missing")
        elif sha256_file(p) != digest:
            out.append(f"{name} changed")
    for p in sorted(d.iterdir()):
        if p.is_file() and p.suffix == ".jpg" and p.name not in listed:
            out.append(f"{p.name} not in the manifest")
    return out


def fingerprint(out_root: Path, d: Path) -> dict:
    """What posted.json keeps of a posted package, so a later rebuild is caught."""
    return {"dir": Path(d).relative_to(out_root).as_posix(), "manifest": sha256_file(Path(d) / "manifest.json")}


# ------------------------------------------------------------------ the record

def load_posted(root: Path = ROOT) -> dict:
    p = Path(root) / POSTED_REL
    if not p.exists():
        return {"posted": {}, "packages": {}}
    return release_list.read(p)


TOP_KEYS = release_list.TOP_KEYS


def file_problems(path: Path, order=None, today: str | None = None) -> list[str]:
    """Everything wrong with posted.json as a file, in plain words; [] for a sound one.

    The only record of what was posted publicly (docs/schemas/posted-v1.schema.json). Refused: text
    that is not JSON, a duplicate key, an unknown top-level key, a page not in the notebook order,
    a day that is not a real date, a change out of sequence, an entry or change that repeats one
    above it, a bad fingerprint, and a day after `today` (a piece not yet released)."""
    path = Path(path)
    if not path.is_file():
        return []
    try:
        doc = release_list.read(path)
    except (ValueError, OSError) as e:
        return [str(e)]
    return record_problems(doc, order) + extra_problems(doc) + future_problems(doc, today)


def extra_problems(doc: dict, today: str | None = None) -> list[str]:
    """What record_problems does not say: an unknown top-level key and a change written twice."""
    out = [f"{POSTED_REL}: unknown top-level key {k!r} (allowed: {', '.join(TOP_KEYS)})"
           for k in sorted(doc) if k not in TOP_KEYS]
    if "_doc" in doc and not isinstance(doc["_doc"], str):
        out.append(f"{POSTED_REL}: '_doc' is not text")
    seen = set()
    for n, ch in enumerate(doc.get("changes") if isinstance(doc.get("changes"), list) else [], 1):
        key = json.dumps(ch, sort_keys=True, default=str)
        if isinstance(ch, dict) and key in seen:
            out.append(f"change {n} ({ch.get('op')} {ch.get('page')}): the same change is written twice")
        seen.add(key)
    return out


def future_problems(doc: dict, today: str | None = None) -> list[str]:
    """A day after `today` anywhere in the record (caption days included): a piece not yet released."""
    today = today or release_list.today_ny()
    posted = doc.get("posted") if isinstance(doc.get("posted"), dict) else {}
    changes = doc.get("changes") if isinstance(doc.get("changes"), list) else []
    fps = doc.get("packages") if isinstance(doc.get("packages"), dict) else {}
    # effective days only: a posting corrected by `redate` is judged by its corrected day
    pages, _ = release_list.replay(doc)
    days = [(f"{page} {e['kind']}", e["date"]) for page, t in pages.items() for e in t["events"]]
    ranges = doc.get("posted_ranges", {})
    if isinstance(ranges, dict):
        days.extend((f"{page} posting range ends", dates["end"]) for page, dates in ranges.items()
                    if release_list.is_posting_range(dates))
    for page, fp in fps.items():
        cap = fp.get("caption") if isinstance(fp, dict) else None
        if isinstance(cap, dict):
            days.append((f"{page} caption", cap.get("date")))
    for n, ch in enumerate(changes, 1):
        if isinstance(ch, dict) and "recorded" in ch:
            days.append((f"change {n} ({ch.get('op')} {ch.get('page')}) recorded", ch["recorded"]))
    return [f"record: {what} {day}, after today ({today}): a piece that is not yet released"
            for what, day in days if release_list.iso_day(day) and day > today]


def record_problems(doc: dict, order=None) -> list[str]:
    """posted.json itself: every entry a known page with a real date, every change a well-formed
    step in sequence (tools/release_list.py), every fingerprint well formed."""
    posted = doc.get("posted")
    if not isinstance(posted, dict):
        return [f"{POSTED_REL}: 'posted' is not an object"]
    out = release_list.problems(doc, order)
    fps = doc.get("packages", {})
    if not isinstance(fps, dict):
        return out + [f"{POSTED_REL}: 'packages' is not an object"]
    for page, fp in sorted(fps.items()):
        if page not in posted:
            out.append(f"record: package fingerprint for {page}, which is not recorded as posted")
        if not isinstance(fp, dict) or not ({"dir", "manifest", "caption"} & set(fp)):
            out.append(f"record: package fingerprint for {page} is malformed")
            continue
        if ("dir" in fp or "manifest" in fp) and (
                not isinstance(fp.get("dir"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", str(fp.get("manifest", "")))
                or fp["dir"].startswith("/") or ".." in Path(fp["dir"]).parts):
            out.append(f"record: package fingerprint for {page} is malformed")
        cap = fp.get("caption")
        if "caption" in fp and not (
                isinstance(cap, dict) and re.fullmatch(r"[0-9a-f]{64}", str(cap.get("sha256", "")))
                and release_list.iso_day(cap.get("date"))
                and isinstance(cap.get("fields"), dict) and cap["fields"]
                and all(isinstance(k, str) and isinstance(v, str) for k, v in cap["fields"].items())):
            out.append(f"record: as-posted caption for {page} is malformed")
    return out


def check(root: Path = ROOT, out_root: Path = DEFAULT_OUT_ROOT, per_day: int = 2, order=None) -> list[str]:
    """Findings that fail the posting log: slot collisions, posted packages rebuilt, a bad record."""
    if per_day not in PACES:
        raise ValueError("--per-day is 1, 2 or 3 (the author's pace; 3 is one set of three)")
    doc = load_posted(root)
    findings = record_problems(doc, order) + extra_problems(doc)
    posted = release_list.first_posted(doc) if isinstance(doc.get("posted"), dict) else {}
    fps = doc.get("packages") if isinstance(doc.get("packages"), dict) else {}
    ranges = release_list.unresolved_ranges(doc)
    out_root = Path(out_root)
    pkgs = packages(out_root)
    live = [p for p in pkgs if not p["retired"]]
    marked_pages = {p["page"] for p in pkgs if p["posted"]}

    # the same page live in two dated folders
    by_page: dict = {}
    for p in live:
        by_page.setdefault(p["page"], []).append(p)
    for page, ps in sorted(by_page.items(), key=lambda kv: str(kv[0])):
        if len(ps) > 1:
            findings.append(f"slot: {page} ({ps[0]['id']}) is slated more than once: "
                            + ", ".join(p["rel"] for p in ps))

    # more packages on a day than the day has places, when an unposted one is among them
    # A posted page takes a place on each day it went up (its first posting and every re-post,
    # as corrected); a package rebuilt for a posted page takes none (it is reported below). An
    # unposted package takes a place on its folder's day when it passed the gate.
    days: dict = {}
    seen = set(ranges)
    ids = {}
    for p in live:
        if p["posted"] or p["page"] in posted:
            ids.setdefault(p["page"], p["id"])
    if isinstance(doc.get("posted"), dict):
        for page, when, _kind in release_list.postings(doc):
            seen.add(page)
            if _iso_day(when):
                days.setdefault(when, []).append((ids.get(page), page, True))
    for p in pkgs:
        page = p["page"]
        if p["posted"] or page in posted or page in ranges:
            if page not in seen and _iso_day(p["marker"]):
                seen.add(page)
                days.setdefault(p["marker"], []).append((p["id"], page, True))
        elif not p["retired"] and page not in marked_pages and p["gate"] == "pass" and _iso_day(p["date"]):
            days.setdefault(p["date"], []).append((p["id"], page, False))
    for day, occ in sorted(days.items()):
        if len(occ) > per_day and not all(was for _, _, was in occ):
            names = ", ".join(f"{i or '-'} {pg}{' (posted)' if was else ''}" for i, pg, was in occ)
            findings.append(f"slot: {day} has {len(occ)} packages for {per_day} place(s): {names}")

    # a posted package rebuilt
    for page, fp in sorted(fps.items()):
        if not isinstance(fp, dict) or not isinstance(fp.get("dir"), str) or ".." in Path(fp["dir"]).parts:
            continue
        d = out_root / fp["dir"]
        if (d / "manifest.json").is_file():
            if sha256_file(d / "manifest.json") != fp.get("manifest"):
                findings.append(f"rebuilt: {page} ({fp['dir']}) was rebuilt after it was posted")
        elif any(p["page"] == page for p in pkgs):
            findings.append(f"rebuilt: {page} was posted from {fp['dir']}, which is gone, "
                            "and another package for it exists")
    for p in pkgs:
        page = p["page"]
        fp = fps.get(page) if isinstance(fps.get(page), dict) else None
        if p["posted"]:
            bad = altered_files(p["dir"])
            if bad:
                findings.append(f"rebuilt: {p['rel']} is marked POSTED but its files differ from its manifest: "
                                + "; ".join(bad))
            continue
        if p["retired"]:
            continue
        fp_dir = fp.get("dir") if fp is not None and isinstance(fp.get("dir"), str) else None
        if fp_dir is not None and fp_dir != p["rel"]:
            findings.append(f"rebuilt: {p['rel']} is a new package for {page}, posted from {fp_dir}")
        elif fp_dir is None and page in marked_pages:
            findings.append(f"rebuilt: {p['rel']} is a new package for {page}, whose posted folder is marked POSTED")
        elif (fp_dir is None and page in posted and _iso_day(posted[page]) and _iso_day(p["date"])
              and p["date"] > posted[page]):
            findings.append(f"rebuilt: {p['rel']} is dated {p['date']}, after {page} was posted on {posted[page]}")
        elif (fp_dir is None and page in ranges and _iso_day(p["date"])
              and p["date"] > ranges[page]["end"]):
            findings.append(f"rebuilt: {p['rel']} is dated {p['date']}, after {page}'s posting range ended "
                            f"on {ranges[page]['end']}")
    return findings


# ------------------------------------------------------------------ the summary

def today_ny() -> str:
    return dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def summary(root: Path = ROOT, out_root: Path = DEFAULT_OUT_ROOT, today: str | None = None,
            per_day: int = 2, days: int = 14, vf=None, order=None) -> dict:
    """Posted history, the next `days` days slot by slot, the gaps and the check findings."""
    if per_day not in PACES:
        raise ValueError("--per-day is 1, 2 or 3 (the author's pace; 3 is one set of three)")
    if days < 1:
        raise ValueError("--days must be at least 1")
    today = today or today_ny()
    if _iso_day(today) is None:
        raise ValueError(f"{today!r} is not a date written YYYY-MM-DD")
    vf = vf or (lambda page: None)
    out_root = Path(out_root)
    doc = load_posted(root)
    posted = release_list.first_posted(doc) if isinstance(doc.get("posted"), dict) else {}
    steps = release_list.history(doc) if isinstance(doc.get("posted"), dict) else []
    fps = doc.get("packages") if isinstance(doc.get("packages"), dict) else {}
    pkgs = packages(out_root)
    live = [p for p in pkgs if not p["retired"]]

    def pick(page):
        fp = fps.get(page)
        if isinstance(fp, dict):
            for p in pkgs:
                if p["rel"] == fp.get("dir"):
                    return p
        marked = [p for p in pkgs if p["page"] == page and p["posted"]]
        if marked:
            return marked[0]
        same = [p for p in live if p["page"] == page]
        return same[0] if len(same) == 1 else None

    history = []
    for step in steps:
        page = step["page"]
        p = None if step.get("date_range") else pick(page)
        h = {"day": step["date"], "page": page, "id": (p or {}).get("id") or vf(page),
             "package": p["rel"] if p else None, "thumb": p["dir"] if p else None, "kind": step["kind"]}
        if step.get("corrected_from"):
            h["corrected_from"] = step["corrected_from"]
        if step.get("date_range"):
            h["date_range"] = step["date_range"]
        history.append(h)
    recorded = set(posted) | release_list.unresolved_ranges(doc).keys()
    for p in pkgs:
        if p["posted"] and p["page"] not in recorded:
            recorded.add(p["page"])
            history.append({"day": p["marker"], "page": p["page"], "id": p["id"], "package": p["rel"],
                            "thumb": p["dir"], "kind": "posted", "unrecorded": True})
    rank = {"posted": 0, "withdrawn": 1, "reposted": 2}
    history.sort(key=lambda h: (str(h["day"]), str(h["id"]), rank[h["kind"]]))

    post_days = {h["day"] for h in history if _iso_day(h["day"]) and h["kind"] != "withdrawn"}
    bounded = release_list.unresolved_ranges(doc)
    gaps_behind = []
    t = dt.date.fromisoformat(today)
    if post_days:
        d = dt.date.fromisoformat(min(post_days))
        while d < t:
            day = d.isoformat()
            if day not in post_days and not any(r["start"] <= day <= r["end"] for r in bounded.values()):
                gaps_behind.append(day)
            d += dt.timedelta(days=1)

    posted_pages = recorded
    held = [{"day": p["date"], "page": p["page"], "id": p["id"], "package": p["rel"]}
            for p in live if p["page"] not in posted_pages and p["gate"] != "pass"]
    held.sort(key=lambda h: (str(h["day"]), str(h["id"])))
    ahead, open_slots = [], 0
    for i in range(days):
        day = (t + dt.timedelta(days=i)).isoformat()
        entries = [h | {"state": h["kind"]} for h in history if h["day"] == day and h["kind"] != "withdrawn"]
        for p in live:
            if p["date"] != day or p["page"] in posted_pages:
                continue
            if p["gate"] == "pass":
                entries.append({"day": day, "page": p["page"], "id": p["id"], "package": p["rel"],
                                "thumb": p["dir"], "state": "slated"})
        slots = [dict(e, slot=n + 1) for n, e in enumerate(entries)]
        for n in range(len(entries), per_day):
            slots.append({"day": day, "slot": n + 1, "state": "gap"})
            open_slots += 1
        ahead.append({"day": day, "slots": slots, "over": max(0, len(entries) - per_day)})
    later = sorted((p for p in live if _iso_day(p["date"]) and p["date"] >= (t + dt.timedelta(days=days)).isoformat()
                    and p["page"] not in posted_pages and p["gate"] == "pass"), key=lambda p: (p["date"], p["id"]))
    missed = sorted(({"day": p["date"], "page": p["page"], "id": p["id"], "package": p["rel"]} for p in live
                     if _iso_day(p["date"]) and p["date"] < today and p["page"] not in posted_pages
                     and p["gate"] == "pass"), key=lambda m: (m["day"], str(m["id"])))
    findings = check(root, out_root, per_day, order)
    down = release_list.withdrawn(doc) if isinstance(doc.get("posted"), dict) else {}
    return {"withdrawn": [{"day": d, "page": pg, "id": vf(pg)} for pg, d in sorted(down.items())],
            "missed": missed, "today": today, "per_day": per_day, "days": days, "packages_folder": out_root.is_dir(),
            "history": history, "gaps_behind": gaps_behind, "ahead": ahead, "open_slots": open_slots,
            "held": held, "later": [{"day": p["date"], "page": p["page"], "id": p["id"]} for p in later],
            "retired": sum(1 for p in pkgs if p["retired"]), "findings": findings}


def report_text(s: dict) -> str:
    L = [f"Facsimile posting log  today {s['today']}  pace {s['per_day']} per day"]
    if not s["packages_folder"]:
        L.append("no packages folder: only the posted record is read")
    L.append("")
    L.append(f"Posted ({len(s['history'])})")
    for h in s["history"]:
        tail = f"  {h['kind']}" if h.get("kind", "posted") != "posted" else ""
        if h.get("corrected_from"):
            tail += "  (corrected from " + ", ".join(h["corrected_from"]) + ")"
        tail += f"  {h['package']}" if h.get("package") else ""
        if h.get("unrecorded"):
            tail += "  (marked POSTED, not yet in posted.json: run `posted`)"
        L.append(f"  {h['day']}  {h['id'] or '-'}  {h['page']}{tail}")
    if not s["history"]:
        L.append("  nothing yet")
    L.append("Days without a post since the first: " + (", ".join(s["gaps_behind"]) or "none"))
    if s["missed"]:
        L.append("Slated for a past day, not posted: "
                 + ", ".join(f"{m['day']} {m['id']} {m['page']}" for m in s["missed"]))
    L.append("")
    L.append(f"Next {s['days']} days")
    for day in s["ahead"]:
        cells = []
        for sl in day["slots"]:
            if sl["state"] == "gap":
                cells.append(f"{sl['slot']} gap")
            else:
                cells.append(f"{sl['slot']} {sl['id'] or '-'} {sl['page']} {sl['state']}")
        over = f"  OVER by {day['over']}" if day["over"] else ""
        L.append(f"  {day['day']}  " + "  |  ".join(cells) + over)
    L.append(f"Open places: {s['open_slots']} of {s['days'] * s['per_day']}")
    if s["later"]:
        L.append("Slated beyond the window: " + ", ".join(f"{p['day']} {p['id']}" for p in s["later"]))
    if s.get("withdrawn"):
        L.append("Withdrawn, out of the queue until a re-post is recorded: "
                 + ", ".join(f"{w['day']} {w['id'] or '-'} {w['page']}" for w in s["withdrawn"]))
    if s["held"]:
        L.append("Held (gate failed): " + ", ".join(f"{h['day']} {h['id']} {h['page']}" for h in s["held"]))
    if s["retired"]:
        L.append(f"Retired packages kept in _superseded: {s['retired']}")
    L.append("")
    if s["findings"]:
        L.append(f"Check: FAIL ({len(s['findings'])})")
        L += [f"  {f}" for f in s["findings"]]
    else:
        L.append("Check: OK")
    return "\n".join(L) + "\n"


def summary_json(s: dict) -> dict:
    """The summary without local folder paths, for --json."""
    def clean(v):
        if isinstance(v, dict):
            return {k: clean(x) for k, x in v.items() if k != "thumb"}
        if isinstance(v, list):
            return [clean(x) for x in v]
        return v
    return clean(s)


# ------------------------------------------------------------------ the dashboard

def thumbnail(d) -> str | None:
    """A data: URI of the package's first slide, THUMB px square, or None."""
    if d is None:
        return None
    slides = sorted(Path(d).glob("vf-*_01.jpg"))
    if not slides:
        return None
    from PIL import Image  # only the dashboard needs Pillow
    with Image.open(slides[0]) as im:
        im = im.convert("RGB")
        im.thumbnail((THUMB, THUMB))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80, optimize=False, progressive=False)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


CSS = """
:root{--bg:#f6f5f2;--fg:#1c1c1c;--mute:#6b6b6b;--line:#d9d6cf;--card:#fff;--posted:#2f7d4f;--slated:#2b5fa8;
--gap:#b5651d;--bad:#b3261e}
@media (prefers-color-scheme:dark){:root{--bg:#141414;--fg:#ececec;--mute:#9a9a9a;--line:#333;--card:#1d1d1d;
--posted:#6cc490;--slated:#86aef0;--gap:#e3a25f;--bad:#f2867d}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:14px/1.45 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;padding:16px;max-width:1100px}
h1{font-size:16px;margin:0 0 4px}h2{font-size:14px;margin:24px 0 8px;color:var(--mute);font-weight:normal}
.meta{color:var(--mute)}table{border-collapse:collapse;width:100%}
td,th{border-top:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
.day{white-space:nowrap;width:9em}.slots{display:flex;flex-wrap:wrap;gap:8px}
.slot{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--line);padding:6px;
display:flex;gap:8px;align-items:center;min-width:220px}
.slot img{width:64px;height:64px;object-fit:cover;display:block}
.posted,.reposted{border-left-color:var(--posted)}.slated{border-left-color:var(--slated)}
.gap{border-left-color:var(--gap);border-style:dashed;color:var(--gap)}.over{color:var(--bad)}
.state{color:var(--mute)}ul{padding-left:18px;margin:4px 0}.bad{color:var(--bad)}.ok{color:var(--posted)}
@media (max-width:600px){.day{width:auto}td,th{display:block;border:0;padding:4px 0}tr{display:block;
border-top:1px solid var(--line);padding:6px 0}.slot{min-width:0;width:100%}}
"""


def dashboard_html(s: dict, thumbs: bool = True) -> str:
    e = html.escape

    def cell(sl):
        if sl["state"] == "gap":
            return f'<div class="slot gap">{sl["slot"]} &middot; gap</div>'
        src = thumbnail(sl.get("thumb")) if thumbs else None
        img = f'<img alt="{e(str(sl["id"] or ""))} slide 1" src="{src}">' if src else ""
        return (f'<div class="slot {e(sl["state"])}">{img}<div>{sl["slot"]} &middot; {e(str(sl["id"] or "-"))}'
                f'<br>{e(str(sl["page"]))}<br><span class="state">{e(sl["state"])}</span></div></div>')

    rows = []
    for day in s["ahead"]:
        over = f' <span class="over">over by {day["over"]}</span>' if day["over"] else ""
        rows.append(f'<tr><td class="day">{e(day["day"])}{over}</td><td><div class="slots">'
                    + "".join(cell(sl) for sl in day["slots"]) + "</div></td></tr>")
    hist = []
    for h in s["history"]:
        src = thumbnail(h.get("thumb")) if thumbs else None
        img = f'<img alt="{e(str(h["id"] or ""))} slide 1" src="{src}">' if src else ""
        note = ' <span class="bad">marked POSTED, not yet in posted.json</span>' if h.get("unrecorded") else ""
        kind = h.get("kind", "posted")
        if kind != "posted":
            note += f' <span class="state">{e(kind)}</span>'
        if h.get("corrected_from"):
            note += f' <span class="state">corrected from {e(", ".join(h["corrected_from"]))}</span>'
        css = "gap" if kind == "withdrawn" else "posted"
        hist.append(f'<tr><td class="day">{e(str(h["day"]))}</td><td><div class="slots"><div class="slot {css}">'
                    f'{img}<div>{e(str(h["id"] or "-"))}<br>{e(str(h["page"]))}{note}</div></div></div></td></tr>')
    findings = ("".join(f"<li>{e(f)}</li>" for f in s["findings"]))
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta name="robots" content="noindex,nofollow">',
        "<title>Posting log</title>", f"<style>{CSS}</style></head><body>",
        "<h1>Posting log</h1>",
        f'<div class="meta">today {e(s["today"])} &middot; pace {s["per_day"]} per day &middot; '
        f'open places {s["open_slots"]} of {s["days"] * s["per_day"]}</div>',
        '<h2>Check</h2>',
        (f'<ul class="bad">{findings}</ul>' if s["findings"] else '<div class="ok">OK</div>'),
        f'<h2>Next {s["days"]} days</h2><table>{"".join(rows)}</table>',
    ]
    if s["later"]:
        parts.append("<h2>Slated beyond the window</h2><ul>"
                     + "".join(f"<li>{e(p['day'])} {e(str(p['id']))} {e(p['page'])}</li>" for p in s["later"])
                     + "</ul>")
    if s.get("withdrawn"):
        parts.append("<h2>Withdrawn</h2><ul>"
                     + "".join(f"<li>{e(w['day'])} {e(str(w['id'] or '-'))} {e(w['page'])}</li>" for w in s["withdrawn"])
                     + "</ul>")
    if s["held"]:
        parts.append("<h2>Held (gate failed)</h2><ul>"
                     + "".join(f"<li>{e(h['day'])} {e(str(h['id']))} {e(h['page'])}</li>" for h in s["held"])
                     + "</ul>")
    parts.append(f'<h2>Posted ({len(s["history"])})</h2>'
                 + (f"<table>{''.join(hist)}</table>" if hist else '<div class="meta">nothing yet</div>'))
    parts.append('<h2>Days without a post since the first</h2><div class="meta">'
                 + (e(", ".join(s["gaps_behind"])) or "none") + "</div>")
    if s["missed"]:
        parts.append("<h2>Slated for a past day, not posted</h2><ul>"
                     + "".join(f"<li>{e(m['day'])} {e(str(m['id']))} {e(m['page'])}</li>" for m in s["missed"])
                     + "</ul>")
    parts.append("</body></html>\n")
    return "\n".join(parts)


def refuse_public_path(path: Path, root: Path = ROOT) -> None:
    """The dashboard is private: never written where the site or the Studio is published from."""
    p = Path(path).resolve()
    for public in ("site", "studio", "studio-cf"):
        base = (Path(root) / public).resolve()
        if p == base or base in p.parents:
            raise ValueError(f"the dashboard is private; refusing to write it under {public}/")
