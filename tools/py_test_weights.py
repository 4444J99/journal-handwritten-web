#!/usr/bin/env python3
"""Shard weights for the py-tests suite, measured and checked (issue #626, from #585).

    python3 tools/py_test_weights.py --measure   # time each tests/test_*.py module, write tools/py-test-weights.json
    python3 tools/py_test_weights.py --check     # every module has a weight, none is stale, the shards are balanced

tools/py-test-weights.json gives the seconds each test module takes; tools/ci_local.py splits the modules
into six shards from it (`--shard K/6`). --measure runs every module with unittest, one after another, in
the same runner the shards use, and rewrites the file (a module that fails still has a time, which is
recorded). --check fails when a module found by `unittest discover -s tests` has no weight, when a weight
names a module that no longer exists, or when the heaviest of the six shards is more than 25% heavier than
the lightest, unless that heaviest shard holds a single module (one test file cannot be split, so
no re-balancing helps). Both modes print the per-shard totals. The module list and the split are those of
tools/ci_local.py. --root DIR and --shards N are for tests with a synthetic tree.

Exit status: 0 fine; 1 --check found a problem.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_local  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TOLERANCE = 0.25  # heaviest shard at most this much above the lightest


def load_weights(root):
    return json.loads((root / "tools" / ci_local.WEIGHTS_FILE).read_text(encoding="utf-8"))


def shard_totals(modules, weights, count):
    """Per-shard seconds of the split ci_local makes; a module without a weight counts as the fallback."""
    shards = ci_local.shard_modules(modules, ci_local.module_weights_from(weights, modules), count)
    return [round(sum(float(ci_local.module_weights_from(weights, modules)[m]) for m in s), 1) for s in shards]


def problems(root, count=ci_local.PY_SHARDS):
    """List of problem strings for --check; empty when the weights are complete, current and balanced."""
    modules = ci_local.py_modules(root)
    try:
        weights = load_weights(root)
    except (OSError, ValueError) as e:
        return [f"cannot read tools/{ci_local.WEIGHTS_FILE}: {e}"]
    if not isinstance(weights, dict):
        return [f"tools/{ci_local.WEIGHTS_FILE} is not a JSON object"]
    out = []
    for m in modules:
        if not isinstance(weights.get(m), (int, float)) or isinstance(weights.get(m), bool):
            out.append(f"no weight for tests/{m.replace('.', '/')}.py (python3 tools/py_test_weights.py --measure)")
    for m in sorted(weights):
        if m not in modules:
            out.append(f"weight for {m}, which is not a test module any more")
    if out:
        return out
    shards = ci_local.shard_modules(modules, ci_local.module_weights_from(weights, modules), count)
    totals = shard_totals(modules, weights, count)
    lo, hi = min(totals), max(totals)
    heaviest = shards[totals.index(hi)]
    if hi > lo * (1 + TOLERANCE) and len(heaviest) > 1:  # a shard of one module cannot be split further
        out.append(f"shards unbalanced: heaviest {hi}s, lightest {lo}s (more than {int(TOLERANCE * 100)}% apart)")
    return out


def measure(root, count=ci_local.PY_SHARDS, python=sys.executable):
    modules = ci_local.py_modules(root)
    weights = {}
    for m in modules:
        t0 = time.monotonic()
        subprocess.run([python, "-c", ci_local.SHARD_RUNNER, str(root / "tests"), m],
                       cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        weights[m] = max(1, round(time.monotonic() - t0))
        print(f"{m}: {weights[m]}s", flush=True)
    (root / "tools" / ci_local.WEIGHTS_FILE).write_text(json.dumps(weights, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return weights


def print_totals(root, count):
    modules = ci_local.py_modules(root)
    totals = shard_totals(modules, load_weights(root), count)
    for i, t in enumerate(totals, 1):
        print(f"shard {i}/{count}: {t}s")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--measure", action="store_true", help="time each test module and write the weights file")
    g.add_argument("--check", action="store_true", help="exit 1 when weights are missing, stale or unbalanced")
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--shards", type=int, default=ci_local.PY_SHARDS)
    a = ap.parse_args(argv)
    if a.measure:
        measure(a.root, a.shards)
        print_totals(a.root, a.shards)
        return 0
    found = problems(a.root, a.shards)
    for p in found:
        print(f"PY-TEST-WEIGHTS {p}")
    try:
        print_totals(a.root, a.shards)
    except (OSError, ValueError):
        pass
    print(f"py-test-weights: {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
