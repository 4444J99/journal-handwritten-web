#!/usr/bin/env python3
"""Gate timing budgets: compare each gate step's wall time with tools/gate-time-budget.json (issue #760).

    python3 tools/gate_timing.py --check     # the budget file is well formed; every check.py step and ci_local suite has an entry and no entry is stale
    python3 tools/gate_timing.py --weights   # the heaviest py-tests shard (from tools/py-test-weights.json) is within its budget

tools/check.py and tools/ci_local.py import this module: every check.py step and every ci_local suite
is timed and compared with its budget. A step over budget fails, naming the step and both numbers; a step
with no entry in the budget file also fails, naming the step. A step that takes exactly its budget passes.
The budget file holds, per step, a generous ceiling (`budget_s`) and the last measured time
(`measured_s`, null when never measured). Only an author-run flag rewrites measurements
(`python3 tools/check.py --write-timings`); nothing rewrites a budget. The `py_shards` entry watches the
heaviest of the six py-tests shards, from the measured module weights, against the 900 s runner limit
(issues #585, #626).

Exit status: 0 fine; 1 a problem was found; 2 the budget file cannot be read.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUDGET_FILE = "gate-time-budget.json"
SECTIONS = ("checks", "suites", "py_shards")


def budget_path(root):
    return Path(root) / "tools" / BUDGET_FILE


def load(root):
    """The budget file as a dict; raises ValueError (with the reason) when it cannot be used."""
    path = budget_path(root)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise ValueError(f"cannot read tools/{BUDGET_FILE}: {e}")
    except ValueError as e:
        raise ValueError(f"tools/{BUDGET_FILE} is not valid JSON: {e}")
    if not isinstance(data, dict):
        raise ValueError(f"tools/{BUDGET_FILE} is not a JSON object")
    return data


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def validate(data):
    """Problems in the shape of the budget file: sections, positive budgets, a reason-free measured value."""
    out = []
    for section in SECTIONS:
        if not isinstance(data.get(section), dict):
            out.append(f"tools/{BUDGET_FILE}: section {section!r} is missing or not an object")
    for section in ("checks", "suites"):
        for name, entry in sorted((data.get(section) or {}).items()):
            if not isinstance(entry, dict) or not _number(entry.get("budget_s")) or entry["budget_s"] <= 0:
                out.append(f"{section} {name}: budget_s must be a positive number")
            elif "measured_s" in entry and entry["measured_s"] is not None and not _number(entry["measured_s"]):
                out.append(f"{section} {name}: measured_s must be a number or null")
    shards = data.get("py_shards")
    if isinstance(shards, dict) and (not _number(shards.get("budget_s")) or shards["budget_s"] <= 0):
        out.append("py_shards: budget_s must be a positive number")
    return out


def assess(section, timings, data):
    """Compare {step: seconds} with data[section]. Returns problem strings (empty when all are within budget).
    Over budget: the step name, the seconds taken and the budget. A step with no entry: its name."""
    entries = data.get(section)
    if not isinstance(entries, dict):
        return [f"tools/{BUDGET_FILE} has no {section!r} section"]
    out = []
    for name, secs in timings:
        entry = entries.get(name)
        if not isinstance(entry, dict) or not _number(entry.get("budget_s")):
            out.append(f"{name} has no entry in tools/{BUDGET_FILE} ({section}); add one with a budget_s and a reason in review")
        elif secs > entry["budget_s"]:
            out.append(f"{name} took {secs:.1f}s, over its budget of {entry['budget_s']}s (tools/{BUDGET_FILE}, {section})")
    return out


def stale(section, names, data):
    """Entries in data[section] for a step that does not exist any more."""
    known = set(names)
    return [f"{name} is in tools/{BUDGET_FILE} ({section}) but is not a step any more"
            for name in sorted(data.get(section) or {}) if name not in known]


def shard_problem(totals, data):
    """The heaviest py-tests shard (seconds, from the weights) against py_shards.budget_s."""
    entry = data.get("py_shards")
    if not isinstance(entry, dict) or not _number(entry.get("budget_s")):
        return [f"tools/{BUDGET_FILE} has no py_shards budget_s"]
    heaviest = max(totals) if totals else 0
    if heaviest > entry["budget_s"]:
        return [f"heaviest py-tests shard is {heaviest:.1f}s of measured weight, over its budget of {entry['budget_s']}s"]
    return []


def table(section, timings, data):
    """Lines for a budget table, largest share of the budget first: seconds, share used, budget, name."""
    entries = data.get(section) or {}
    rows = []
    for name, secs in timings:
        entry = entries.get(name)
        budget = entry.get("budget_s") if isinstance(entry, dict) and _number(entry.get("budget_s")) else None
        rows.append((secs / budget if budget else float("inf"), name, secs, budget))
    rows.sort(key=lambda r: (-r[0], r[1]))
    return [f"  {secs:7.3f}s  {('%3.0f%% of %gs' % (share * 100, budget)) if budget else 'no budget':<14} {name}"
            for share, name, secs, budget in rows]


def write_measured(root, section, timings):
    """Refresh measured_s for steps that already have an entry. Budgets and unknown steps are untouched.
    Returns how many entries changed."""
    data = load(root)
    entries = data.get(section)
    changed = 0
    if isinstance(entries, dict):
        for name, secs in timings:
            entry = entries.get(name)
            if isinstance(entry, dict):
                value = round(secs, 1)
                if entry.get("measured_s") != value:
                    entry["measured_s"] = value
                    changed += 1
    if changed:
        budget_path(root).write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="the budget file is well formed and matches the real steps and suites")
    g.add_argument("--weights", action="store_true", help="the heaviest py-tests shard is within py_shards.budget_s")
    ap.add_argument("--root", type=Path, default=ROOT)
    a = ap.parse_args(argv)
    try:
        data = load(a.root)
    except ValueError as e:
        print(f"GATE-TIMING {e}", file=sys.stderr)
        return 2
    found = validate(data)
    if a.check and not found:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import check
        import ci_local
        names = [c.name for c in check.CHECKS]
        found = (assess("checks", [(n, 0) for n in names], data) + stale("checks", names, data)
                 + assess("suites", [(n, 0) for n in ci_local.SUITES], data) + stale("suites", ci_local.SUITES, data))
    if a.weights and not found:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import py_test_weights
        import ci_local
        totals = py_test_weights.shard_totals(ci_local.py_modules(a.root), py_test_weights.load_weights(a.root), ci_local.PY_SHARDS)
        found = shard_problem(totals, data)
    for p in found:
        print(f"GATE-TIMING {p}")
    print(f"gate-timing: {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
