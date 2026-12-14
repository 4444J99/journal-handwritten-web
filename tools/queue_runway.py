#!/usr/bin/env python3
"""How many days of ready posts are left in the daily facsimile queue (journal-handwritten-web #520).

    python3 tools/queue_runway.py --db EXPORT --per-day N [--out-root POSTS] [--warn-days D] [--today D] [--json]

Walks the notebook order the daily release walks (tools/facsimile_post.py queue; docs/decisions.md,
#207) over every page not yet posted, and sorts each into READY (its package builds and the
lighter gate and the platform limits pass, no hold applies) or BLOCKED (a flagged page or a copied
passage held by a choice the Studio records, a failing gate check, failing platform limits, a missing Studio
verification, or a refused build). Packages are built into a scratch folder that is removed at
the end: the tool reports only, changes no file and decides no cadence ("Left open" 7 in
docs/decisions.md).

Printed: the ready count, the days it covers at 1, 2 and 3 a day, the ready pages before the
first blocker, the first blocker with its reason, and every blocked page. `--per-day` (1 to 3) is
the pace the LOW marker is judged at: LOW appears when the days left at that pace are below
`--warn-days` (default 5). `--json` prints the same as one JSON document.

Output names ids, pages, days and reasons only; it carries no poem text.

Exit codes: 0 runway at or above --warn-days; 3 below it (LOW); 64 usage (a bad pace, day,
threshold, or a missing --db: without the Studio export the lighter gate cannot pass).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_gate as gate  # noqa: E402
import facsimile_post as fp  # noqa: E402

PACES = (1, 2, 3)
DEFAULT_WARN_DAYS = 5
LOW_EXIT = 3


def days_at(ready: int, per_day: int) -> int:
    """Whole days of posts `ready` pages cover at `per_day` a day (a last short day counts)."""
    return -(-ready // per_day)


def blocker(kind: str, page: str, vf: str, reason: str) -> dict:
    return {"page": page, "id": vf, "kind": kind, "reason": reason}


def classify(inp, pid: str, day: str, out_root: Path, posted: dict, scratch: Path):
    """("posted"|"withdrawn", None), ("ready", None) or ("blocked", blocker) for one page."""
    over = fp.before_gate(inp, pid, posted, out_root)
    if over is not None:
        kind, why = over
        if kind == "posted":
            return ("withdrawn" if str(why).startswith("withdrawn ") else "posted"), None
        if kind == "marked":
            return "posted", None
        return "blocked", blocker("held", pid, inp.vf(pid), why)
    try:
        res = fp.build(inp, pid, day, scratch / inp.vf(pid))
    except (fp.Refused, ValueError) as e:
        return "blocked", blocker("refused", pid, inp.vf(pid), f"build refused: {e}")
    if not gate.passed(res["gate"]):
        failed = {k: v[1] for k, v in res["gate"].items() if not v[0]}
        kind = "verification" if "exposure" in failed else "gate"
        return "blocked", blocker(kind, pid, res["id"], "lighter gate failed: "
                                  + "; ".join(f"{k}: {v}" for k, v in failed.items()))
    if not gate.limits_passed(res["limits"]):
        return "blocked", blocker("limits", pid, res["id"],
                                  "platform limits failed: " + "; ".join(gate.limits_failures(res["limits"])))
    return "ready", None


def runway(inp, out_root: Path, day: str, per_day: int, warn_days: int, scratch: Path) -> dict:
    """The runway of the queue as it stands. Writes only under `scratch`."""
    posted = fp.posted_pages(inp.root)
    ready, blocked, n_posted, n_withdrawn = [], [], 0, 0
    first, ahead = None, 0
    for pid in inp.order:
        state, b = classify(inp, pid, day, Path(out_root), posted, scratch)
        if state == "ready":
            ready.append({"page": pid, "id": inp.vf(pid)})
            if first is None:
                ahead += 1
        elif state == "blocked":
            blocked.append(b)
            if first is None:
                first = b
        elif state == "withdrawn":
            n_withdrawn += 1
        else:
            n_posted += 1
    days = {str(n): days_at(len(ready), n) for n in PACES}
    low = days[str(per_day)] < warn_days
    return {"day": day, "per_day": per_day, "warn_days": warn_days, "ready": len(ready),
            "days": days, "ready_before_first_block": ahead,
            "days_before_first_block": {str(n): days_at(ahead, n) for n in PACES},
            "first_block": first, "blocked": blocked, "posted": n_posted, "withdrawn": n_withdrawn,
            "low": low, "ready_pages": ready}


def line(r: dict) -> str:
    """The one-line form release_day.py's summary carries."""
    s = (f"{r['ready']} ready, {r['days']['1']}/{r['days']['2']}/{r['days']['3']} days at 1/2/3 a day"
         f" (pace {r['per_day']}: {r['days'][str(r['per_day'])]})")
    fb = r["first_block"]
    s += f"; first block {fb['id']} {fb['page']} after {r['ready_before_first_block']} ready ({fb['kind']})" if fb \
        else "; nothing blocked"
    return s + ("  LOW" if r["low"] else "")


def render(r: dict) -> list[str]:
    out = [f"queue runway {r['day']}  pace {r['per_day']}  warn below {r['warn_days']} days",
           f"  ready          {r['ready']}",
           "  days covered   " + "   ".join(f"{n} a day: {r['days'][str(n)]}" for n in PACES),
           f"  before block   {r['ready_before_first_block']} ready ("
           + ", ".join(f"{r['days_before_first_block'][str(n)]} days at {n}" for n in PACES) + ")"]
    fb = r["first_block"]
    out.append("  first block    " + (f"{fb['id']}  {fb['page']}  {fb['reason']}" if fb else "none"))
    out.append(f"  blocked        {len(r['blocked'])}" + "".join(
        f"\n    {b['id']}  {b['page']}  {b['kind']}: {b['reason']}" for b in r["blocked"]))
    out.append(f"  posted         {r['posted']}   withdrawn {r['withdrawn']}")
    out.append("  runway         " + (f"LOW: {r['days'][str(r['per_day'])]} days at {r['per_day']} a day, below {r['warn_days']}"
                                       if r["low"] else f"ok: {r['days'][str(r['per_day'])]} days at {r['per_day']} a day"))
    return out


def is_day(s) -> bool:
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return False
    try:
        dt.date.fromisoformat(s)
    except ValueError:
        return False
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", type=Path, help="Studio export (studio-cf/export_db.py); required")
    ap.add_argument("--per-day", type=int, required=True, help="the pace the LOW marker is judged at: 1, 2 or 3")
    ap.add_argument("--warn-days", type=int, default=DEFAULT_WARN_DAYS, help="LOW below this many days (default 5)")
    ap.add_argument("--out-root", type=Path, default=ROOT / "release" / "posts",
                    help="package folders (POSTS); read for POSTED markers only")
    ap.add_argument("--today", help="the day the cards are dated, YYYY-MM-DD (default: today, America/New_York)")
    ap.add_argument("--json", action="store_true", help="print one JSON document instead of text")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 64 if e.code else 0
    day = a.today or dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    problem = None
    if a.per_day not in PACES:
        problem = "--per-day is 1, 2 or 3"
    elif a.warn_days < 0:
        problem = "--warn-days is not negative"
    elif not is_day(day):
        problem = f"--today {day!r} is not a date written YYYY-MM-DD"
    elif a.db is None:
        problem = "--db is required: without the Studio export the lighter gate cannot pass"
    elif not a.db.is_dir():
        problem = f"--db {a.db} is not a directory (a Studio export from studio-cf/export_db.py)"
    if problem:
        print(problem, file=sys.stderr)
        return 64
    inp = fp.Inputs(ROOT, a.db.resolve())
    with tempfile.TemporaryDirectory(prefix="queue-runway-") as tmp:
        r = runway(inp, a.out_root.resolve(), day, a.per_day, a.warn_days, Path(tmp))
    if a.json:
        print(json.dumps(r, indent=1, sort_keys=True))
    else:
        print("\n".join(render(r)))
    return LOW_EXIT if r["low"] else 0


if __name__ == "__main__":
    sys.exit(main())
