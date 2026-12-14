#!/usr/bin/env python3
"""Cadence options for the facsimile sets, none chosen (journal-handwritten-web #420).

The posting pace is sets of three (2026-12-01); the cadence and the start are the author's and are
undecided (docs/decisions.md, Left open 7; the 09:00 / 12:00 / 15:00 schedule proposed in #253 is
not confirmed). Before choosing, the author asked to be shown options (#207). This tool lays the
current queue out under each option in OPTIONS, side by side, and decides nothing:

    python3 tools/cadence_options.py --out DIR [--sets N] [--start YYYY-MM-DD] [--db EXPORT]
                                     [--out-root POSTS]

It writes DIR/cadence-options.html and DIR/cadence-options.json. For each option: the date and
time (America/New_York, wall clock) of each post in the next N sets of three (default 4) with its
vf-NNNN and page id, the day the last shown set ends, and how many days posting the whole current
queue would take at that rate. --start is day one (default: tomorrow, America/New_York).

The queue is the order tools/facsimile_post.py `queue` slates, by its own test of each page
(facsimile_post.before_gate): notebook order, posted, withdrawn and POSTED-marked pages excluded,
held flagged pages and held copied-passage pages (#409) skipped (the standing ruling,
release/facsimile/rulings.json, clears both where the Studio records no choice). With --db (a Studio
export), pages the gate's record checks hold are skipped too: a
vis-<page> decision of "private" (people) or a piece sorted into Reserve or Archive (exposure).
Failures only a build can find (an identical scan file, metadata, caption, platform limits) are
not known here; `queue` finds them when it builds.

Nothing is written to release/facsimile/, no cadence file is created and nothing is posted. The
output is refused under site/, studio/, studio-cf/ and release/facsimile/. Exit codes: 0 written,
2 refused (a bad --start, --sets below 1, a refused --out), 64 usage.

An option is one row of OPTIONS. Two shapes are understood:
    {"times": ["HH:MM", ...], "every_days": D}   posts at those times on day one, then every D days
    {"every_hours": H, "from": "HH:MM"}          one post every H hours of wall-clock time from day one
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

# ------------------------------------------------------------------ the options (parameters only)

OPTIONS = [
    {"key": "A", "heading": "A: one set a day at 09:00, 12:00 and 15:00",
     "source": "the schedule proposed in #253, not confirmed",
     "times": ["09:00", "12:00", "15:00"], "every_days": 1},
    {"key": "B", "heading": "B: one post every three hours",
     "source": "the rate floated in #253; from 09:00 on day one, round the clock",
     "every_hours": 3, "from": "09:00"},
    {"key": "C", "heading": "C: one set every other day at 09:00, 12:00 and 15:00",
     "source": "the times of A",
     "times": ["09:00", "12:00", "15:00"], "every_days": 2},
    {"key": "D", "heading": "D: one set a week at 09:00, 12:00 and 15:00",
     "source": "the times of A; closest to the 2026-10-31 \"one poem per week\"",
     "times": ["09:00", "12:00", "15:00"], "every_days": 7},
]

TZ = ZoneInfo("America/New_York")
SET_SIZE = 3            # the author releases in sets of three (2026-12-01)
DEFAULT_SETS = 4
SCHEMA = "versforms.cadence-options.v1"
NAMES = ("cadence-options.html", "cadence-options.json")
PRIVATE_FROM = ("site", "studio", "studio-cf", "release/facsimile")


class Refused(ValueError):
    pass


# ------------------------------------------------------------------ queue

def queue_pages(inp, out_root: Path) -> tuple[list[str], list[dict]]:
    """(pages in slate order, skipped pages with the reason), from facsimile_post's own walk."""
    import facsimile_gate as gate
    import facsimile_post as fp
    slate, skipped = [], []
    posted = fp.posted_pages(inp.root)
    decisions = inp.db.get("decisions", {}) if inp.db_dir is not None else {}
    for pid in inp.order:
        passed_over = fp.before_gate(inp, pid, posted, out_root)
        if passed_over is not None:
            kind, why = passed_over
            if kind == "held":
                skipped.append({"page": pid, "id": inp.vf(pid), "reason": why})
            continue
        if inp.db_dir is not None:
            held = [why for ok, why in (gate.check_people(pid, inp.flagged, decisions),
                                        gate.check_exposure(inp.pages[pid], [], fp.piece_pools(inp, pid)))
                    if not ok]
            if held:
                skipped.append({"page": pid, "id": inp.vf(pid), "reason": "held: " + "; ".join(held)})
                continue
        slate.append(pid)
    return slate, skipped


# ------------------------------------------------------------------ times

def _hhmm(s: str) -> dt.time:
    try:
        h, m = s.split(":")
        return dt.time(int(h), int(m))
    except (ValueError, AttributeError):
        raise Refused(f"{s!r} is not a time written HH:MM") from None


def parse_day(s: str) -> dt.date:
    try:
        if len(s) != 10:
            raise ValueError
        return dt.date.fromisoformat(s)
    except (ValueError, TypeError):
        raise Refused(f"--start {s!r} is not a date written YYYY-MM-DD") from None


def tomorrow() -> dt.date:
    return dt.datetime.now(TZ).date() + dt.timedelta(days=1)


def wall_clock(option: dict, start: dt.date):
    """Endless naive wall-clock datetimes (America/New_York) at which the option posts."""
    if "every_hours" in option:
        step = dt.timedelta(hours=option["every_hours"])
        if step <= dt.timedelta(0):
            raise Refused(f"option {option['key']}: every_hours must be above 0")
        t = dt.datetime.combine(start, _hhmm(option["from"]))
        while True:
            yield t
            t += step
    times = sorted(_hhmm(x) for x in option["times"])
    if not times or option["every_days"] < 1:
        raise Refused(f"option {option['key']}: needs times and every_days of at least 1")
    day = start
    while True:
        for t in times:
            yield dt.datetime.combine(day, t)
        day += dt.timedelta(days=option["every_days"])


def stamp(naive: dt.datetime) -> dict:
    """One post time: the wall clock as written, its UTC offset, and a note if the clock skips it."""
    local = naive.replace(tzinfo=TZ)
    back = local.astimezone(dt.timezone.utc).astimezone(TZ).replace(tzinfo=None)
    off = local.utcoffset()
    mins = int(off.total_seconds() // 60)
    out = {"date": naive.date().isoformat(), "time": naive.strftime("%H:%M"),
           "utc_offset": f"{'-' if mins < 0 else '+'}{abs(mins) // 60:02d}:{abs(mins) % 60:02d}",
           "zone": local.tzname()}
    if back != naive:
        out["note"] = "this wall-clock time does not occur on this day (clocks go forward)"
    return out


def schedule(option: dict, pages: list[str], start: dt.date, sets: int, vf) -> dict:
    """The option's calendar for the next `sets` sets and its span for the whole queue."""
    clock = wall_clock(option, start)
    times = [next(clock) for _ in pages]
    posts = []
    for i, (pid, t) in enumerate(zip(pages, times)):
        if i >= sets * SET_SIZE:
            break
        posts.append({"n": i + 1, "set": i // SET_SIZE + 1, **stamp(t), "id": vf(pid), "page": pid})
    whole = (times[-1].date() - start).days + 1 if times else 0
    return {"key": option["key"], "heading": option["heading"], "source": option.get("source", ""),
            "parameters": {k: v for k, v in option.items() if k not in ("key", "heading", "source")},
            "posts": posts, "shown_sets": math.ceil(len(posts) / SET_SIZE),
            "last_shown_day": posts[-1]["date"] if posts else None,
            "whole_queue": {"posts": len(pages), "sets": math.ceil(len(pages) / SET_SIZE),
                            "days": whole, "last_day": times[-1].date().isoformat() if times else None}}


def sheet(pages: list[str], skipped: list[dict], start: dt.date, sets: int, vf,
          options: list[dict] = OPTIONS) -> dict:
    if sets < 1:
        raise Refused("--sets must be at least 1")
    return {"schema": SCHEMA, "timezone": "America/New_York", "start": start.isoformat(), "sets": sets,
            "set_size": SET_SIZE, "chosen": None,
            "queue": [{"id": vf(p), "page": p} for p in pages], "skipped": skipped,
            "options": [schedule(o, pages, start, sets, vf) for o in options]}


# ------------------------------------------------------------------ output

CSS = """body{font:15px/1.45 system-ui,sans-serif;margin:16px;max-width:60rem;color:#111;background:#fff}
h1{font-size:1.3rem}h2{font-size:1.1rem;margin-top:2rem}table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #ccc;padding:.25rem .5rem;text-align:left;font-variant-numeric:tabular-nums}
.k{color:#555}.wrap{overflow-x:auto}
@media (prefers-color-scheme:dark){body{color:#eee;background:#111}td,th{border-color:#444}.k{color:#aaa}}"""


def render_html(doc: dict) -> str:
    e = html.escape
    out = ["<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           "<title>Cadence options</title>", f"<style>{CSS}</style></head><body>",
           "<h1>Cadence options</h1>",
           f'<p class="k">Generated by tools/cadence_options.py (#420). None chosen. Times are wall clock, '
           f"America/New_York. Day one: {e(doc['start'])}. Queue: {len(doc['queue'])} pages in sets of "
           f"{doc['set_size']}; {len(doc['skipped'])} skipped. Showing the next {doc['sets']} sets under each "
           f"option.</p>"]
    for o in doc["options"]:
        w = o["whole_queue"]
        out += [f"<h2>{e(o['heading'])}</h2>", f'<p class="k">{e(o["source"])}</p>', "<ul>",
                f"<li>Last shown set ends: {e(str(o['last_shown_day']))}</li>",
                f"<li>Whole current queue: {w['posts']} posts, {w['sets']} sets, {w['days']} days "
                f"(last day {e(str(w['last_day']))})</li>", "</ul>",
                '<div class="wrap"><table><thead><tr><th>Set</th><th>Date</th><th>Time</th><th>Offset</th>'
                "<th>Id</th><th>Page</th><th>Note</th></tr></thead><tbody>"]
        for p in o["posts"]:
            out.append(f"<tr><td>{p['set']}</td><td>{e(p['date'])}</td><td>{e(p['time'])}</td>"
                       f"<td>{e(p['utc_offset'])}</td><td>{e(p['id'])}</td><td>{e(p['page'])}</td>"
                       f"<td>{e(p.get('note', ''))}</td></tr>")
        out.append("</tbody></table></div>")
    if doc["skipped"]:
        out += ["<h2>Skipped</h2>", '<div class="wrap"><table><thead><tr><th>Id</th><th>Page</th><th>Reason</th>'
                "</tr></thead><tbody>"]
        out += [f"<tr><td>{e(s['id'])}</td><td>{e(s['page'])}</td><td>{e(s['reason'])}</td></tr>"
                for s in doc["skipped"]]
        out.append("</tbody></table></div>")
    out.append("</body></html>")
    return "\n".join(out) + "\n"


def refuse_private(out: Path, root: Path = ROOT) -> None:
    p = Path(out).resolve()
    for rel in PRIVATE_FROM:
        base = (Path(root) / rel).resolve()
        if p == base or base in p.parents:
            raise Refused(f"refusing to write the option sheet under {rel}/")


def write(doc: dict, out: Path, root: Path = ROOT) -> list[Path]:
    refuse_private(out, root)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    h, j = (out / n for n in NAMES)
    h.write_text(render_html(doc), encoding="utf-8")
    j.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return [h, j]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True, help="folder for cadence-options.html and .json")
    ap.add_argument("--sets", type=int, default=DEFAULT_SETS, help=f"sets of three to show (default {DEFAULT_SETS})")
    ap.add_argument("--start", help="day one, YYYY-MM-DD (default: tomorrow, America/New_York)")
    ap.add_argument("--db", type=Path, help="Studio export, so the gate's record holds are skipped too")
    ap.add_argument("--out-root", type=Path, default=ROOT / "release" / "posts",
                    help="package folders, for POSTED markers (default release/posts)")
    a = ap.parse_args(argv)
    try:
        start = parse_day(a.start) if a.start is not None else tomorrow()
        if a.sets < 1:
            raise Refused("--sets must be at least 1")
        refuse_private(a.out)
        import facsimile_post as fp
        inp = fp.Inputs(ROOT, a.db)
        pages, skipped = queue_pages(inp, a.out_root)
        doc = sheet(pages, skipped, start, a.sets, inp.vf)
        for p in write(doc, a.out):
            print(p)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
