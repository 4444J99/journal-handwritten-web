#!/usr/bin/env python3
"""Weight budget for the repository: totals, the largest files and a per-file cap (issue #643).

    python3 tools/size_budget.py            # check against tools/size-budget.json; exit 1 on a breach
    python3 tools/size_budget.py --report   # print the table (totals, largest 20), never fails
    python3 tools/size_budget.py --write [--reason TEXT]   # rewrite the baseline from the tree

Offline: sizes come from `git ls-files` and file stats. The baseline `tools/size-budget.json` holds
  * `cap_bytes`: no tracked file may be larger, unless it is listed under `large` with a reason;
  * `large`: file -> {bytes, reason}; a listed file that grows past its recorded bytes fails;
  * `totals`: bytes under site/, studio/, site/img/ and all tracked files, with `headroom_pct`
    of room before a total fails;
  * `largest`: the 20 largest tracked files (informational, refreshed by --write).
Breaches: a new file above the cap, a listed file that grew, a total above baseline plus headroom.
--write keeps existing reasons and refuses to list a new file above the cap without --reason
(it names them); raising a cap or a total is a reviewed change to the baseline. See docs/performance.md.
Exit codes: 0 pass; 1 breach; 2 the tree or baseline cannot be read.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = "tools/size-budget.json"
DEFAULT_CAP = 1024 * 1024
DEFAULT_HEADROOM = 5
TOTAL_KEYS = ("site", "studio", "site/img", "tracked")
TOP_N = 20


class Stop(Exception):
    pass


def tracked_sizes(root):
    """-> {path: bytes} for every tracked regular file present in the working tree."""
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        raise Stop(f"git ls-files failed in {root}: {e}")
    sizes = {}
    for raw in out.split(b"\0"):
        if not raw:
            continue
        rel = os.fsdecode(raw)
        p = Path(root) / rel
        try:
            if p.is_symlink() or not p.is_file():
                continue
            sizes[rel] = p.stat().st_size
        except OSError:
            continue
    return sizes


def totals_of(sizes):
    def under(prefix):
        return sum(n for p, n in sizes.items() if p.startswith(prefix))
    return {"site": under("site/"), "studio": under("studio/"), "site/img": under("site/img/"), "tracked": sum(sizes.values())}


def largest(sizes, n=TOP_N):
    return [{"path": p, "bytes": b} for p, b in sorted(sizes.items(), key=lambda kv: (-kv[1], kv[0]))[:n]]


def load_baseline(root):
    path = Path(root) / BASELINE
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Stop(f"cannot read {BASELINE}: {e}")
    if not isinstance(doc, dict) or not isinstance(doc.get("cap_bytes"), int) or not isinstance(doc.get("large"), dict) \
            or not isinstance(doc.get("totals"), dict):
        raise Stop(f"{BASELINE}: not a size baseline (cap_bytes, large, totals)")
    return doc


def check(sizes, base):
    """-> (problems, notes)."""
    cap = base["cap_bytes"]
    large = base["large"]
    problems, notes = [], []
    for path, n in sorted(sizes.items()):
        entry = large.get(path)
        if n > cap and entry is None:
            problems.append(f"{path}: {n} bytes is above the {cap}-byte cap and is not listed (new large file); "
                            "shrink it, or list it with a reason via --write --reason")
        elif entry is not None and n > int(entry.get("bytes", 0)):
            problems.append(f"{path}: grew from {entry.get('bytes')} to {n} bytes (listed exception)")
    for path, entry in sorted(large.items()):
        if not str(entry.get("reason", "")).strip():
            problems.append(f"{path}: listed above the cap without a reason")
        if path not in sizes:
            notes.append(f"{path}: listed but no longer tracked (--write drops it)")
        elif sizes[path] <= cap:
            notes.append(f"{path}: listed but now within the cap (--write drops it)")
    room = 1 + float(base.get("headroom_pct", DEFAULT_HEADROOM)) / 100
    now = totals_of(sizes)
    for key in TOTAL_KEYS:
        limit = base["totals"].get(key)
        if isinstance(limit, int) and now[key] > limit * room:
            problems.append(f"total {key}: {now[key]} bytes is above the baseline {limit} plus "
                            f"{base.get('headroom_pct', DEFAULT_HEADROOM)}% headroom")
    return problems, notes


def new_baseline(sizes, old, reason):
    """-> (baseline dict, [new large files left without a reason])."""
    cap = (old or {}).get("cap_bytes", DEFAULT_CAP)
    prior = (old or {}).get("large", {})
    large, missing = {}, []
    for path, n in sorted(sizes.items()):
        if n <= cap:
            continue
        why = (prior.get(path) or {}).get("reason", "").strip() or (reason or "").strip()
        if not why:
            missing.append(path)
        large[path] = {"bytes": n, "reason": why}
    doc = {"cap_bytes": cap, "headroom_pct": (old or {}).get("headroom_pct", DEFAULT_HEADROOM),
           "totals": totals_of(sizes), "large": large, "largest": largest(sizes)}
    return doc, missing


def report(sizes, base):
    now = totals_of(sizes)
    lines = ["size budget (tools/size_budget.py)", "", f"{'total':<12}{'now':>14}{'baseline':>14}"]
    for key in TOTAL_KEYS:
        b = (base or {}).get("totals", {}).get(key)
        lines.append(f"{key:<12}{now[key]:>14}{(b if b is not None else '-'):>14}")
    cap = (base or {}).get("cap_bytes", DEFAULT_CAP)
    lines += ["", f"per-file cap: {cap} bytes; largest {TOP_N} tracked files:"]
    for e in largest(sizes):
        flag = "" if e["bytes"] <= cap else (" (listed)" if e["path"] in (base or {}).get("large", {}) else " (NOT LISTED)")
        lines.append(f"{e['bytes']:>12}  {e['path']}{flag}")
    return "\n".join(lines) + "\n"


def main(argv=None, root=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--report", action="store_true", help="print the table; never fails on a breach")
    ap.add_argument("--write", action="store_true", help="rewrite the baseline from the tree")
    ap.add_argument("--reason", help="reason recorded for new files listed above the cap by --write")
    ap.add_argument("--root", default=str(root or ROOT), help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    root = Path(a.root)
    try:
        sizes = tracked_sizes(root)
        if a.write:
            try:
                old = load_baseline(root)
            except Stop:
                old = None
            doc, missing = new_baseline(sizes, old, a.reason)
            if missing:
                print("not written: files above the cap need --reason:", file=sys.stderr)
                for p in missing:
                    print(f"  {p}", file=sys.stderr)
                return 1
            (root / BASELINE).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
            print(f"wrote {BASELINE}: {len(doc['large'])} listed file(s) above the cap")
            return 0
        if a.report:
            try:
                base = load_baseline(root)
            except Stop:
                base = None
            sys.stdout.write(report(sizes, base))
            return 0
        base = load_baseline(root)
    except Stop as e:
        print(f"STOP  {e}", file=sys.stderr)
        return 2
    problems, notes = check(sizes, base)
    for n in notes:
        print(f"note: {n}")
    for p in problems:
        print(f"SIZE  {p}")
    print(f"size budget: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
