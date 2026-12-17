#!/usr/bin/env python3
"""One generated page that shows where launch stands: docs/launch-status.md (issue #758).

Reads evidence that already exists and decides nothing, posts nothing, writes no creative text.

    python3 tools/launch_status.py --write            # regenerate docs/launch-status.md as of today
    python3 tools/launch_status.py --check            # exit 1 when the committed page differs from the generated one
    python3 tools/launch_status.py --stdout [--now YYYY-MM-DD]
    python3 tools/launch_status.py record KIND FILE   # keep a tool's JSON result as evidence (kinds below)

Evidence read (repository files only, never the network):
- release/facsimile/posted.json and release/facsimile/posting-gap-days.txt (what tools/posting_gap.py reads):
  the newest recorded post, whole days since it, the gap threshold and OK or GAP.
- docs/decisions.md "Left open": each owner-only item is listed with whether it is still listed there.
- release/profile/profile.json through tools/profile_check.py (absent: "no profile text yet"), and the
  press packet template (the private packet release/press/press-packet.json is git-ignored, so the page
  cannot read it and says so).
- docs/asks/ledgers.json: the number of owner asks that docs/asks.md shows as waiting.
- docs/launch-status/evidence/KIND.json, written by `record`, for results that need the Studio export or
  the network and so cannot be computed in CI: `runway` (tools/queue_runway.py --json), `audit`
  (tools/public_audit.py --json), `live` (tools/live_check.mjs --json-out), `gate` (tools/release_gate.py
  --json). Each is stored with the day it was recorded. A kind never recorded reads "no recorded result".

The page is a pure function of those files and the "as of" day written in its own first lines, so --check
regenerates it for that day and compares: the same inputs give the same bytes. --write uses today
(America/New_York) unless --now is given. Owner-only items are listed as open; the tool never marks one
done, because only the author's own record in docs/decisions.md can. No poem text is read or written.

Exit status: 0 fine; 1 --check found a difference or a bad evidence file; 2 bad arguments.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

PAGE_REL = "docs/launch-status.md"
EVIDENCE_REL = "docs/launch-status/evidence"
KINDS = ("runway", "audit", "live", "gate")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
AS_OF = re.compile(r"^As of (\d{4}-\d{2}-\d{2}) ", re.M)

# Owner-only items: (label, "Left open" item number or None, where the author acts). The author's own
# record in docs/decisions.md is the only thing that closes one; this tool never does.
OWNER_ITEMS = (
    ("Name, handles and domain beyond the account `vers.forms` and the title `versforms`", 22,
     "his own accounts and registrar; then have the choice recorded in `docs/decisions.md`"),
    ("GRUW policy (file a batch, or skip)", 18,
     "Studio, Decisions tab, button \"Record GRUW skip policy\" (or `docs/copyright-deposit.md` to file)"),
    ("The 32 flagged pages: whether any is removed from the public repository", 6,
     "`python3 tools/flagged_review.py sheet` writes the private review sheet"),
    ("Posting pace, cadence and first posting date", 7,
     "`docs/posting.md` and `docs/release-daily.md`; he states the pace, then `docs/decisions.md` records it"),
    ("Press packet: his own description, bio and contact route", None,
     "`python3 tools/press_readiness.py --template > release/press/press-packet.json`, fill it, then "
     "`python3 tools/press_readiness.py`"),
    ("Instagram profile name, bio and links", None,
     "copy `release/profile/profile.template.json` to `release/profile/profile.json`, fill it, then "
     "`python3 tools/profile_check.py` (`docs/profile.md`)"),
)


class EvidenceError(ValueError):
    """An evidence file that cannot be read as what it claims to be."""


def today_ny() -> str:
    return dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def evidence_path(root: Path, kind: str) -> Path:
    return Path(root) / EVIDENCE_REL / f"{kind}.json"


def load_evidence(root: Path, kind: str):
    """(recorded_on, result) for a kind, or None when never recorded. Raises EvidenceError."""
    p = evidence_path(root, kind)
    if not p.is_file():
        return None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise EvidenceError(f"{p.relative_to(root)}: unreadable ({e.__class__.__name__})") from None
    if not isinstance(doc, dict) or not isinstance(doc.get("result"), dict) or \
            not DAY.fullmatch(str(doc.get("recorded_on", ""))):
        raise EvidenceError(f"{p.relative_to(root)}: expected {{\"recorded_on\": YYYY-MM-DD, \"result\": {{...}}}}")
    return doc["recorded_on"], doc["result"]


def record(root: Path, kind: str, src: Path, today: str) -> Path:
    if kind not in KINDS:
        raise EvidenceError(f"unknown kind {kind!r}; one of {', '.join(KINDS)}")
    try:
        result = json.loads(Path(src).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise EvidenceError(f"{src}: unreadable ({e.__class__.__name__})") from None
    if not isinstance(result, dict):
        raise EvidenceError(f"{src}: expected a JSON object")
    out = evidence_path(root, kind)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"recorded_on": today, "result": result}, indent=1, sort_keys=True) + "\n",
                   encoding="utf-8")
    return out


# ---------------------------------------------------------------- collectors (each returns plain data)

def collect_posting(root: Path, today: str) -> dict:
    import posting_gap
    import release_list
    doc = release_list.load(root)
    threshold_file = Path(root) / "release" / "facsimile" / "posting-gap-days.txt"
    threshold = posting_gap.read_threshold(threshold_file) if threshold_file.is_file() else None
    days = [d for _p, d, _k in release_list.postings(doc)]
    out = {"count": len(days) + len(release_list.unresolved_ranges(doc)), "newest": max(days) if days else None, "threshold": threshold,
           "since": None, "state": None}
    if days:
        out["since"] = (dt.date.fromisoformat(today) - dt.date.fromisoformat(out["newest"])).days
        if threshold is not None:
            out["state"] = "GAP" if out["since"] > threshold else "OK"
    elif threshold is not None:
        out["state"] = "GAP"
    return out


def collect_left_open(root: Path) -> set[int]:
    p = Path(root) / "docs" / "decisions.md"
    if not p.is_file():
        return set()
    text = p.read_text(encoding="utf-8")
    m = re.search(r"^## Left open\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return set()
    return {int(n) for n in re.findall(r"^(\d+)\. ", m.group(1), re.M)}


def collect_profile(root: Path) -> dict:
    p = Path(root) / "release" / "profile" / "profile.json"
    if not p.is_file():
        return {"state": "no profile text yet"}
    import profile_check
    try:
        rep = profile_check.evaluate(p, Path(root))
    except profile_check.ProfileError:
        return {"state": "unreadable"}
    if rep["is_template"]:
        return {"state": "still the template"}
    return {"state": "passes the limits" if rep["ok"] else "fails a limit or the guard"}


def collect_press(root: Path) -> dict:
    return {"template": (Path(root) / "release" / "press" / "press-packet.template.json").is_file()}


def collect_waiting(root: Path):
    p = Path(root) / "docs" / "asks.md"
    if not p.is_file():
        return None
    m = re.search(r"waiting (\d+)", p.read_text(encoding="utf-8"))
    return int(m.group(1)) if m else None


def collect(root: Path, today: str) -> dict:
    root = Path(root)
    return {
        "today": today,
        "posting": collect_posting(root, today),
        "left_open": collect_left_open(root),
        "profile": collect_profile(root),
        "press": collect_press(root),
        "waiting": collect_waiting(root),
        "evidence": {k: load_evidence(root, k) for k in KINDS},
    }


# ---------------------------------------------------------------- the page (a pure function of `ev`)

def _age(recorded_on: str, today: str) -> str:
    n = (dt.date.fromisoformat(today) - dt.date.fromisoformat(recorded_on)).days
    return f"recorded {recorded_on}, {n} day{'s' if n != 1 else ''} ago"


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def runway_rows(rec, today: str) -> list[str]:
    if rec is None:
        return ["| Ready posts left | no recorded result | `python3 tools/queue_runway.py --db EXPORT --per-day 3 --json > OUT.json`, "
                "then `python3 tools/launch_status.py record runway OUT.json` |"]
    on, r = rec
    days = r.get("days") if isinstance(r.get("days"), dict) else {}
    cov = " / ".join(str(days.get(str(n), "?")) for n in (1, 2, 3))
    blocked = r.get("blocked") if isinstance(r.get("blocked"), list) else []
    low = " LOW" if r.get("low") is True else ""
    return [f"| Ready posts left | {r.get('ready', '?')} ready; days at 1 / 2 / 3 a day: {cov}; "
            f"{len(blocked)} blocked{low} ({_age(on, today)}) | `python3 tools/queue_runway.py --db EXPORT --per-day 3` |"]


def audit_row(rec, today: str) -> str:
    if rec is None:
        return ("| Public audit | no recorded result | `python3 tools/public_audit.py --url URL --workdir DIR --db EXPORT --json OUT.json`, "
                "then `record audit OUT.json` |")
    on, r = rec
    findings = r.get("findings") if isinstance(r.get("findings"), list) else []
    code = _int(r.get("exit"))
    state = "clean" if code == 0 and not findings else f"{len(findings)} finding(s), exit {code}"
    return f"| Public audit | {state} ({_age(on, today)}) | `python3 tools/public_audit.py --help` |"


def live_row(rec, today: str) -> str:
    if rec is None:
        return ("| Live-site check | no recorded result | `node tools/live_check.mjs --url https://versforms.pages.dev --json-out OUT.json`, "
                "then `record live OUT.json` |")
    on, r = rec
    code = _int(r.get("exit"))
    findings = r.get("findings") if isinstance(r.get("findings"), list) else []
    state = {0: "pass", 1: "something missing or wrong", 2: "site not reachable"}.get(code, "unknown")
    return f"| Live-site check | {state}, {len(findings)} finding(s) ({_age(on, today)}) | `node tools/live_check.mjs --url https://versforms.pages.dev` |"


def gate_row(rec, today: str) -> str:
    if rec is None:
        return ("| Release gate | no recorded result | `python3 tools/release_gate.py --db EXPORT --json OUT.json`, "
                "then `record gate OUT.json` |")
    on, r = rec
    summary = r.get("summary") if isinstance(r.get("summary"), dict) else r
    ready, pieces = _int(summary.get("ready")), _int(summary.get("pieces"))
    state = f"{ready} of {pieces} pieces ready" if ready is not None and pieces is not None else "result recorded"
    return f"| Release gate | {state} ({_age(on, today)}) | `python3 tools/release_gate.py --db EXPORT` |"


def render(ev: dict) -> str:
    today = ev["today"]
    p = ev["posting"]
    L = [
        "# Launch status",
        "",
        f"As of {today} (America/New_York). Generated by `python3 tools/launch_status.py --write` from files in",
        "this repository; do not edit it by hand. It reports and decides nothing: it posts nothing, it never marks",
        "an owner-only item done, and it holds no creative text. The 2026-11-10 ledger it replaces is",
        "`docs/launch-ledger-2026-11-10.md`.",
        "",
        "## Posting",
        "",
        "| What | State | Command or place |",
        "|---|---|---|",
    ]
    if p["newest"]:
        gap = f"{p['since']} whole day{'s' if p['since'] != 1 else ''} since the newest recorded post ({p['newest']}); {p['count']} recorded"
    else:
        gap = "no facsimile post is recorded"
    if p["threshold"] is not None:
        gap += f"; gap threshold {p['threshold']} days: {p['state']}"
    L.append(f"| Days since last post | {gap} | `python3 tools/posting_gap.py` |")
    L += runway_rows(ev["evidence"]["runway"], today)
    L += [
        "",
        "## Site and release checks",
        "",
        "Results that need the Studio export or the network are kept with `record`; the date shows how old each is.",
        "",
        "| What | State | Command or place |",
        "|---|---|---|",
        audit_row(ev["evidence"]["audit"], today),
        live_row(ev["evidence"]["live"], today),
        gate_row(ev["evidence"]["gate"], today),
        "",
        "## Press packet and profile",
        "",
        "| What | State | Command or place |",
        "|---|---|---|",
        "| Press packet | " + ("template present; the filled packet `release/press/press-packet.json` is private and git-ignored, "
                               "so this page cannot read it" if ev["press"]["template"] else "template missing")
        + " | `python3 tools/press_readiness.py` |",
        f"| Instagram profile text | {ev['profile']['state']} | `python3 tools/profile_check.py` |",
        "",
        "## Owner-only items",
        "",
        "Each is the author's alone. This page lists them as open and never marks one done: an item closes only when",
        "his own record in `docs/decisions.md` says so. \"Left open\" is the numbered list in that file.",
        "",
        "| Item | Left open | Where he acts |",
        "|---|---|---|",
    ]
    for label, num, where in OWNER_ITEMS:
        if num is None:
            state = "not a Left open item"
        else:
            state = f"item {num}, still listed" if num in ev["left_open"] else f"item {num}, no longer listed (check `docs/decisions.md`)"
        L.append(f"| {label} | {state} | {where} |")
    L.append("")
    if ev["waiting"] is not None:
        L += [f"`docs/asks.md` shows {ev['waiting']} ask(s) waiting on the author across all chat records.", ""]
    return "\n".join(L)


def as_of(page_text: str):
    m = AS_OF.search(page_text)
    return m.group(1) if m else None


def run_check(root: Path) -> list[str]:
    """Problems for tools/check.py: the committed page differs from the generated one."""
    root = Path(root)
    page = root / PAGE_REL
    if not page.is_file():
        return [f"{PAGE_REL} is missing (python3 tools/launch_status.py --write)"]
    committed = page.read_text(encoding="utf-8")
    day = as_of(committed)
    if day is None:
        return [f"{PAGE_REL} has no 'As of YYYY-MM-DD' line"]
    try:
        fresh = render(collect(root, day))
    except EvidenceError as e:
        return [str(e)]
    if fresh != committed:
        return [f"{PAGE_REL} is not what the evidence generates for {day} (python3 tools/launch_status.py --write)"]
    return []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", nargs="*", help="record KIND FILE")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--stdout", action="store_true")
    ap.add_argument("--now", help="the day to report as of, YYYY-MM-DD (default: today, America/New_York)")
    ap.add_argument("--root", type=Path, default=ROOT)
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    today = a.now or today_ny()
    if not DAY.fullmatch(today):
        print(f"--now {today!r} is not a date written YYYY-MM-DD", file=sys.stderr)
        return 2
    try:
        if a.command:
            if len(a.command) != 3 or a.command[0] != "record" or a.write or a.check or a.stdout:
                print("usage: launch_status.py record KIND FILE", file=sys.stderr)
                return 2
            out = record(a.root, a.command[1], Path(a.command[2]), today)
            print(f"recorded {a.command[1]} as of {today}: {out.relative_to(a.root)}")
            return 0
        if a.check:
            problems = run_check(a.root)
            for line in problems:
                print(line)
            return 1 if problems else 0
        text = render(collect(a.root, today))
    except EvidenceError as e:
        print(e, file=sys.stderr)
        return 1
    if a.stdout or not a.write:
        print(text, end="")
        return 0
    (a.root / PAGE_REL).write_text(text, encoding="utf-8")
    print(f"wrote {PAGE_REL} as of {today}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
