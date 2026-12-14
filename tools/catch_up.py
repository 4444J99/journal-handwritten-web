#!/usr/bin/env python3
"""Turn a gap in the daily facsimile posts into a plan, without posting anything (journal-handwritten-web #759).

    python3 tools/catch_up.py --db EXPORT [--per-day N] [--days D] [--today D] [--out-root POSTS] [--posted FILE] [--threshold FILE] [--json]

Reads release/facsimile/posted.json (or --posted), the gap threshold of tools/posting_gap.py
(release/facsimile/posting-gap-days.txt, or --threshold) and the queue in notebook order, and prints:

  - the gap: the newest recorded post, the whole days since it, the threshold, GAP or OK (the
    judgement tools/posting_gap.py makes), and the days missed (the days after the newest post
    and before today);
  - the packages ready, in notebook order, that pass the lighter gate (tools/facsimile_gate.py) and
    the platform limits, placed in the next --days days (default 7) at --per-day a day (1, 2 or 3;
    default 2, "one to two a day" being the author's rule, #207). A post already recorded for
    today takes one of today's places;
  - for each ready package the operator's two commands from docs/release-daily.md: the one that
    builds it (`facsimile_post.py page`) and the one that records it once the author says it went
    up (`facsimile_post.py posted`); when the page already has a live package under the package root
    from before the gap, `retire` commands come first: they move it to POSTS/_superseded/<today>/<date>/
    <id> (where `facsimile_post.py queue` archives a superseded package), so that exactly one live
    package is left for the record command to fingerprint;
  - every package held, with its reason: a flagged page or a copied passage held by a Studio record,
    a failing
    gate check or platform limit, a missing Studio verification, a refused build, or (at --per-day 3)
    a set of three not finished, whose packages wait until the set can be completed;
  - whether the runway is exhausted: fewer ready packages than places in the window.

It never posts, never builds into the repository, and never writes posted.json: the record is read
only, packages are built into a scratch folder that is removed at the end, and the commands are
printed, not run. Output is a function of its inputs (no clock but the --today default), so a rerun
is identical. It names ids, pages, dates and reasons only: no poem text. Dates are calendar dates in
America/New_York. `--json` prints the same as one JSON document. `tools/release_day.py --catch-up`
runs this tool.

Exit codes: 0 a plan was printed (a gap or an exhausted runway does not change it); 2 the plan could
not be made (the Studio export or the inputs could not be read); 64 usage or an unsound record (a
missing or malformed posted.json, a missing threshold, a bad day or pace, a newest post later
than --today, a missing --db).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shlex
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402
import posting_gap  # noqa: E402
import posting_log  # noqa: E402
import queue_runway  # noqa: E402
import release_list  # noqa: E402

SCHEMA = "versforms.catch-up-plan.v1"
DEFAULT_DAYS = 7
MAX_DAYS = 60
DEFAULT_PER_DAY = 2
SET_SIZE = 3            # at --per-day 3 a day is one set of three (#253)
DEFAULT_OUT_ROOT = "release/posts"


class Unsound(ValueError):
    """The record or an input cannot be trusted; nothing is planned (exit 64)."""


def today_ny(now: dt.datetime | None = None) -> str:
    """The America/New_York calendar date of `now` (an aware datetime; default: the current instant)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must carry a time zone")
    return now.astimezone(ZoneInfo("America/New_York")).date().isoformat()


def shown(path: Path | str | None, default: str) -> str:
    """A path as the operator would type it: the text as given (never resolved, so no folder the
    operator did not name appears), or `default`."""
    return default if path is None else str(path)


def build_command(page: str, vf: str, day: str, db: str, out_root: str) -> str:
    folder = f"{out_root.rstrip('/')}/{day}/{vf}"
    return ("python3 tools/facsimile_post.py page " + shlex.quote(page) + f" --date {day} --db "
            + shlex.quote(db) + " --out " + shlex.quote(folder))


def quote_ascii(arg: str) -> str:
    r"""`arg` quoted for a shell, in ASCII only and losslessly: shlex quoting when the text is ASCII, else
    $'...' with each non-ASCII byte of it as \xNN (bash, zsh and ksh decode that back to the same bytes)."""
    if arg.isascii():
        return shlex.quote(arg)
    out = []
    for ch in arg:
        if ch.isascii() and ch.isprintable():
            out.append("\\" + ch if ch in "\\'" else ch)
        else:
            out.append("".join(f"\\x{b:02x}" for b in ch.encode("utf-8", "surrogateescape")))
    return "$'" + "".join(out) + "'"


def ascii_command(cmd: str) -> str:
    """A printed command re-quoted so that it is ASCII yet runs on the same arguments."""
    return " ".join(quote_ascii(t) for t in shlex.split(cmd))


def retire_commands(out_root: str, src: str, dst: str) -> list[str]:
    """The commands that move a superseded package (src, dst relative to the package root) where
    `facsimile_post.py queue` archives one (retire_stale)."""
    base = out_root.rstrip("/")

    def full(rel: str) -> str:
        return shlex.quote(f"{base}/{rel}")
    return [f"mkdir -p {full(str(Path(dst).parent))}", f"mv {full(src)} {full(dst)}"]


def live_packages(marked: Path, today: str, posted: dict) -> dict:
    """{page: [{"from": rel, "to": rel}]}: the packages already built under `marked` for pages not posted,
    each with the archive folder retire_stale would give it (never an existing one: a repeat gets -2, -3)."""
    out: dict = {}
    taken: set = set()
    for d in fp._package_dirs(marked):
        page = fp._manifest(d).get("page")
        if not isinstance(page, str) or page in posted or (d / "POSTED").exists():
            continue
        target = Path("_superseded") / today / d.parent.name / d.name
        n = 1
        while (marked / target).exists() or target in taken:
            n += 1
            target = Path("_superseded") / today / d.parent.name / f"{d.name}-{n}"
        taken.add(target)
        out.setdefault(page, []).append({"from": d.relative_to(marked).as_posix(), "to": target.as_posix()})
    return out


def record_command(page: str, day: str, out_root: str = DEFAULT_OUT_ROOT) -> str:
    """The `posted` command; a package root other than the default is named, so it looks where `page` built."""
    cmd = "python3 tools/facsimile_post.py posted --page " + shlex.quote(page) + f" --date {day}"
    if out_root.rstrip("/") != DEFAULT_OUT_ROOT:
        cmd += " --out-root " + shlex.quote(out_root.rstrip("/"))
    return cmd


def public_reason(reason: str) -> str:
    """A held reason fit to print: a copied passage is named by kind only (its source stays in the Studio)."""
    return reason.split(" (", 1)[0] if reason.startswith("copied passage") else reason


def gap_summary(doc: dict, order, today: dt.date, threshold: int) -> dict:
    """The gap as tools/posting_gap.py judges it, plus the days missed. Raises Unsound."""
    found = release_list.problems(doc, order)
    if found:
        raise Unsound("; ".join(found))
    days = [dt.date.fromisoformat(day) for _page, day, _kind in release_list.postings(doc)]
    out = {"threshold_days": threshold, "last_post": None, "days_since_last_post": None, "state": "GAP",
           "missed": {"count": None, "first": None, "last": None},
           "posted_today": sum(1 for d in days if d == today)}
    if not days:
        return out
    newest = max(days)
    since = (today - newest).days
    if since < 0:
        raise Unsound(f"the newest recorded post ({newest.isoformat()}) is later than {today.isoformat()}")
    missed = max(since - 1, 0)
    out.update(last_post=newest.isoformat(), days_since_last_post=since,
               state="GAP" if since > threshold else "OK")
    out["missed"] = {"count": missed,
                     "first": (newest + dt.timedelta(days=1)).isoformat() if missed else None,
                     "last": (today - dt.timedelta(days=1)).isoformat() if missed else None}
    return out


def plan(*, order, vf, classify, doc: dict, today: str, threshold: int, per_day: int, days: int,
         db: str, out_root: str, live: dict | None = None) -> dict:
    """The catch-up plan as a JSON-ready dict. `classify(page)` returns ("ready"|"blocked"|"posted"|
    "withdrawn", blocker-or-None) as queue_runway.classify does; pages are taken in notebook order
    and classified only until the window is full. `live` is live_packages(): the packages a page already
    has, which the plan retires before it builds another. Raises Unsound."""
    if per_day not in posting_log.PACES:
        raise Unsound("--per-day is 1, 2 or 3 (the author's pace; 3 is one set of three)")
    if not 1 <= days <= MAX_DAYS:
        raise Unsound(f"--days is 1 to {MAX_DAYS}")
    if release_list.iso_day(today) is None:
        raise Unsound(f"--today {today!r} is not a date written YYYY-MM-DD")
    start = dt.date.fromisoformat(today)
    gap = gap_summary(doc, order, start, threshold)
    window = [start + dt.timedelta(days=i) for i in range(days)]
    capacity = [max(per_day - gap["posted_today"], 0) if i == 0 else per_day for i in range(days)]
    need = sum(capacity)

    ready, held = [], []
    for pid in order:
        if len(ready) >= need:
            break
        state, blocker = classify(pid)
        if state == "ready":
            ready.append({"page": pid, "id": vf(pid)})
        elif state == "blocked":
            held.append({"id": blocker["id"], "page": blocker["page"], "kind": blocker["kind"],
                         "reason": public_reason(blocker["reason"])})
    exhausted = len(ready) < need

    # an unfinished set of three is not slated (the last day, when the queue ran out part way through it)
    if per_day == SET_SIZE and exhausted:
        filled = 0
        for i, cap in enumerate(capacity):
            if len(ready) - filled >= cap:
                filled += cap
                continue
            rest = ready[filled:]
            if rest:
                # the day's set counts what is already recorded for it: today's remaining places finish a started set
                have = len(rest) + (gap["posted_today"] if i == 0 else 0)
                held.extend({"id": r["id"], "page": r["page"], "kind": "set",
                             "reason": f"set not finished: {have} of {SET_SIZE} ready"} for r in rest)
                ready = ready[:filled]
            break

    slots, n = [], 0
    for i, day in enumerate(window):
        for slot in range(1, capacity[i] + 1):
            if n >= len(ready):
                break
            r, iso = ready[n], day.isoformat()
            retire = [c for o in (live or {}).get(r["page"], []) if o["from"] != f"{iso}/{r['id']}"
                      for c in retire_commands(out_root, o["from"], o["to"])]   # the planned folder is rebuilt in place
            slots.append({"day": iso, "slot": slot, "id": r["id"], "page": r["page"], "retire": retire,
                          "build": build_command(r["page"], r["id"], iso, db, out_root),
                          "record": record_command(r["page"], iso, out_root)})
            n += 1
    return {"schema": SCHEMA, "today": today, "per_day": per_day, "window_days": days,
            "gap": gap, "ready": slots, "held": held,
            "runway": {"places": need, "filled": len(slots), "open": need - len(slots),
                       "exhausted": len(slots) < need}}


def render(p: dict, ascii_only: bool = False) -> list[str]:
    """The text form; with `ascii_only` the printed commands are re-quoted in ASCII (the same arguments)."""
    cmd = ascii_command if ascii_only else (lambda c: c)
    g, rw = p["gap"], p["runway"]
    out = [f"catch-up plan {p['today']}  pace {p['per_day']} a day  window {p['window_days']} days"
           "  (nothing is posted or recorded by this plan)"]
    if g["last_post"] is None:
        out.append(f"last post       none recorded  threshold {g['threshold_days']} days  {g['state']}")
        out.append("days missed     unknown (no post is recorded)")
    else:
        out.append(f"last post       {g['last_post']}  {g['days_since_last_post']} whole days ago  "
                   f"threshold {g['threshold_days']} days  {g['state']}")
        m = g["missed"]
        out.append(f"days missed     {m['count']}" + (f"  {m['first']} to {m['last']}" if m["count"] else ""))
    out.append(f"posted today    {g['posted_today']}")
    out.append(f"ready           {len(p['ready'])} of {rw['places']} places")
    day = None
    for s in p["ready"]:
        if s["day"] != day:
            day = s["day"]
            out.append(day)
        out.append(f"  slot {s['slot']}  {s['id']}  {s['page']}")
        for r in s["retire"]:
            out.append(f"    retire  {cmd(r)}")
        out.append(f"    build   {cmd(s['build'])}")
        out.append(f"    record  {cmd(s['record'])}   (after the author says it went up, with the day it went up)")
    out.append(f"held            {len(p['held'])}")
    for h in p["held"]:
        out.append(f"  {h['id']}  {h['page']}  {h['kind']}: {h['reason']}")
    out.append("runway          " + (f"EXHAUSTED: {rw['open']} of {rw['places']} places have no ready package"
                                     if rw["exhausted"] else "ok: every place in the window has a ready package"))
    return out


def make_plan(*, db: Path, out_root: Path | None, posted: Path, threshold: Path, today: str, per_day: int,
              days: int) -> dict:
    """Read the inputs and build the plan. Raises Unsound (exit 64) or OSError/ValueError/Refused (exit 2)."""
    try:
        doc = release_list.read(posted)
    except FileNotFoundError:
        raise Unsound(f"{posted}: not found; the record of what was posted is needed before any plan") from None
    except (OSError, ValueError) as e:
        raise Unsound(str(e)) from None
    try:
        limit = posting_gap.read_threshold(threshold)
    except FileNotFoundError:
        raise Unsound(f"{threshold}: not found") from None
    except (OSError, ValueError) as e:
        raise Unsound(str(e)) from None
    inp = fp.Inputs(ROOT, Path(db).resolve())
    marked = Path(out_root if out_root is not None else ROOT / DEFAULT_OUT_ROOT).resolve()
    try:
        recorded = release_list.recorded(doc)
    except (TypeError, ValueError, AttributeError) as e:
        raise Unsound(f"{posted}: {e}") from None
    with tempfile.TemporaryDirectory(prefix="catch-up-") as tmp:
        scratch = Path(tmp)
        return plan(order=inp.order, vf=inp.vf,
                    classify=lambda pid: queue_runway.classify(inp, pid, today, marked, recorded, scratch),
                    doc=doc, today=today, threshold=limit, per_day=per_day, days=days,
                    db=shown(db, "EXPORT_DIR"), out_root=shown(out_root, DEFAULT_OUT_ROOT),
                    live=live_packages(marked, today, recorded))


def plan_text(p: dict, as_json: bool, ascii_only: bool = False) -> str:
    return (json.dumps(p, indent=1, sort_keys=True) if as_json else "\n".join(render(p, ascii_only))) + "\n"


def emit(p: dict, as_json: bool, stream=None) -> None:
    stream = stream or sys.stdout
    text = plan_text(p, as_json)
    try:
        text.encode(getattr(stream, "encoding", None) or "utf-8")
    except UnicodeEncodeError:
        # a locale that cannot show a non-ASCII path: the commands are re-quoted so they still address the
        # same paths ($'\xNN'); only prose (never a command) is escaped. JSON escapes itself, losslessly.
        text = plan_text(p, as_json, ascii_only=True).encode("ascii", "backslashreplace").decode("ascii")
    stream.write(text)
    stream.flush()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", type=Path, help="Studio export (studio-cf/export_db.py); required")
    ap.add_argument("--per-day", type=int, default=DEFAULT_PER_DAY, help="posts a day: 1, 2 or 3 (default 2)")
    ap.add_argument("--days", type=int, default=DEFAULT_DAYS, help=f"days ahead to plan (default {DEFAULT_DAYS})")
    ap.add_argument("--today", help="the day the plan starts, YYYY-MM-DD (default: today, America/New_York)")
    ap.add_argument("--out-root", type=Path, help="package folders (POSTS); read for POSTED markers only")
    ap.add_argument("--posted", type=Path, default=posting_gap.POSTED, help="the posting record (read only)")
    ap.add_argument("--threshold", type=Path, default=posting_gap.THRESHOLD, help="the gap threshold file")
    ap.add_argument("--json", action="store_true", help="print one JSON document instead of text")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 64 if e.code else 0
    today = a.today or today_ny()
    problem = None
    if a.per_day not in posting_log.PACES:
        problem = "--per-day is 1, 2 or 3"
    elif not 1 <= a.days <= MAX_DAYS:
        problem = f"--days is 1 to {MAX_DAYS}"
    elif release_list.iso_day(today) is None:
        problem = f"--today {today!r} is not a date written YYYY-MM-DD"
    elif a.db is None:
        problem = "--db is required: without the Studio export the lighter gate cannot pass"
    elif not a.db.is_dir():
        problem = f"--db {a.db} is not a directory (a Studio export from studio-cf/export_db.py)"
    if problem:
        print(problem, file=sys.stderr)
        return 64
    p, code = try_plan(a.db, a.out_root, a.posted, a.threshold, today, a.per_day, a.days)
    if p is not None:
        emit(p, a.json)
    return code


def try_plan(db, out_root, posted, threshold, today, per_day, days):
    """(plan, 0), or (None, exit code) after printing why there is none."""
    try:
        return make_plan(db=db, out_root=out_root, posted=posted, threshold=threshold, today=today,
                         per_day=per_day, days=days), 0
    except Unsound as e:
        print(f"refused: {e}", file=sys.stderr)
        return None, 64
    except (OSError, ValueError, fp.Refused) as e:
        print(f"catch-up: the plan could not be made: {e}", file=sys.stderr)
        return None, 2


if __name__ == "__main__":
    sys.exit(main())
