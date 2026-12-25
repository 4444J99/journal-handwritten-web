#!/usr/bin/env python3
"""Run this repository's checks locally and, optionally, post the result as a commit status.

When a hosted job cannot run, its cause must be established separately from local results.
This script runs the same check plus every test suite it can find, prints a receipt, and
with --status posts one commit status (context "local-ci") on the exact commit that was tested,
so a pull request shows a real result instead of a failed, step-less job.

    python3 tools/bootstrap_env.py                 # once per checkout: .venv with the Python packages (needs Node and wrangler too)
    python3 tools/ci_local.py                      # run everything, print the receipt
    python3 tools/ci_local.py --status             # also post the status (clean tree, pushed HEAD)
    python3 tools/ci_local.py --timings            # also print each suite's time against its budget (tools/gate-time-budget.json)
    python3 tools/ci_local.py --root PATH          # run against another checkout or worktree
    python3 tools/ci_local.py --skip studio-cf-node --json receipt.json

Suites (each runs only if its files exist):
    check           python3 tools/check.py
    public-guard    python3 tools/public_guard.py (what the change adds: image metadata, raw photos, notes/OCR
                    exports, local paths, unreleased or flagged poem text, personal names; issue #299)
    site-addresses  python3 tools/check_site_addresses.py (links and stable addresses of the built site, issue #286)
    py-tests        python3 -m unittest discover -s tests -p "test_*.py"
                    (--shard K/N runs the K-th of N slices of the test modules, balanced by tools/py-test-weights.json;
                    CI runs six, so each job ends well inside the 900 s suite limit; issue #585)
    node-tests      node --test --test-concurrency=1 tests/*.mjs (including the Chromium offline-reader reload at desktop and 390 px; #645)
                    (except the phone-viewports and speed-budget files; serial to limit browser/process load)
    phone-viewports node --test tests/reader-phone-viewports.test.mjs: the reader in headless Chrome as a touch phone at
                    360, 390 and 430 px wide, portrait and landscape, with notch and home-bar safe areas
                    (no sideways scroll, 44 px tap targets, scan zoom capped at true size, thumb reach; #315)
    speed-budget    node --test tests/speed-budget.test.mjs: the reader and a public build in headless Chrome on a throttled
                    phone profile against tools/speed-budget.json (first paint, time to readable, bytes, requests,
                    largest image, layout shift, failed requests; #391). docs/performance.md
    reader-a11y     node --test tests/reader-a11y.test.mjs (optional): numeric reader menu contrast, focus, targets and motion (#588)
    webkit          node --test tests/webkit-reader.test.mjs (optional: only with --only webkit): the reader in Playwright WebKit as a
                    touch phone, six viewports, light and dark (tools/verify_webkit.mjs; a stand-in for Safari, not an iPhone; #555).
                    Skips with a reason when WebKit is not installed
    studio-cf-py    python3 -m unittest discover -s studio-cf/tests -p "test_*.py"
    studio-cf-node  node --test --test-concurrency=1 studio-cf/tests/*.test.mjs   (starts wrangler dev)

After the suites, `tools/changelog.py --check` runs when present (issue #425). A CHANGELOG.md whose
hand-written sections were altered fails the run (issue #552); one that only lacks merged subjects older than
the newest CHANGELOG_LAG merges is a warning (issue #784): run `python3 tools/changelog.py --write`. The newest merges are
tolerated, because every merge to main adds a subject the changelog cannot hold yet and that must not
break the next worker's gate. When the history cannot be read (a shallow clone, exit 2) the check cannot
judge and the receipt carries a warning note instead.
The check reads history only up to the commit the branch was cut from (`--merge-base`, issue #586), so a
merge to main after the branch was cut never turns it red; `.github/workflows/changelog.yml` keeps main's
CHANGELOG.md current (docs/changelog-freshness.md).

Skipped tests are listed after the receipt, grouped by the reason each test gave, so a pass with
skips says what it did not cover and why (for example: wrangler or a browser is not installed).
The complete py-tests run also enforces tools/skip-budget.json. Sharded CI saves each shard's raw
output with --suite-output and checks the combined output after all shards finish (issue #647).

The font step of the build tools runs under VERSFORMS_FONT_PYTHON (default: the author's font venv,
see FONT_PYTHON_DEFAULT in tools/build_public.py). When that variable is unset and the default does
not exist on this machine, the suites get VERSFORMS_FONT_PYTHON set to their own interpreter if it
imports fontTools and brotli (both are in requirements.txt), and the receipt says so.

Exit status: 0 every suite passed, 1 a suite failed, 2 refused (bad arguments, dirty tree,
HEAD not pushed). Nothing is written to the repository. A status is only ever posted for a
clean tree whose HEAD exists on the remote, because a status on a commit you did not test would
be a false claim.
"""
import argparse
import contextlib
import glob
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import gate_timing
import skip_budget

SUITES = ["check", "public-guard", "site-addresses", "py-tests", "node-tests", "phone-viewports", "speed-budget", "reader-a11y", "webkit", "studio-cf-py", "studio-cf-node", "release-gate", "fresh-build", "image-metadata", "origin-audit", "feed-validate"]
# The headless phone-viewport tests (issue #315) run as their own suite, so the receipt names them.
PHONE_TESTS = "reader-phone-viewports.test.mjs"
# The speed budget (issue #391) measures the reader and a public build on a throttled phone profile; its own suite.
SPEED_TESTS = "speed-budget.test.mjs"
# The WebKit pass (issue #555) is optional: it runs only when asked for with --only webkit.
WEBKIT_TESTS = "webkit-reader.test.mjs"
READER_A11Y_TESTS = "reader-a11y.test.mjs"
OPTIONAL_SUITES = ("reader-a11y", "webkit")
# import name -> pip name; keep in step with requirements.txt and tools/bootstrap_env.py.
# The variorum NLP stack (spacy, morphseg, pronouncing, pyphen) is deliberately
# NOT preflighted here: tools/variorum_ast.py degrades gracefully without it
# (JHW #198), so the gate must run on a bare checkout. bootstrap_env.py
# verifies that stack instead.
REQUIRED_MODULES = {"PIL": "Pillow", "fontTools": "fonttools", "brotli": "brotli", "markdown": "Markdown", "numpy": "numpy", "rapidfuzz": "rapidfuzz", "cryptography": "cryptography"}
INFO = chr(0x2139)  # the information mark node's test reporter prints before counts


def kill_group(p):
    """Stop a suite and everything it started (a dev server, a browser), not only its first process."""
    # macOS answers EPERM, not ESRCH, when the only member left in a group is an unreaped zombie.
    gone = (ProcessLookupError, PermissionError)
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except gone:
        pass
    try:
        p.wait(timeout=1.0)  # reap the leader so only real stragglers remain in the group
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(p.pid, signal.SIGKILL)  # whatever ignored SIGTERM
    except gone:
        pass
    try:
        p.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def run(cmd, cwd, timeout, env):
    """Run one suite in its own process group; on timeout kill the whole group."""
    start = time.monotonic()
    try:
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    except FileNotFoundError as e:
        return 127, f"[command not found: {e.filename}]", time.monotonic() - start
    try:
        out, _ = p.communicate(timeout=timeout)
        return p.returncode, out or "", time.monotonic() - start
    except subprocess.TimeoutExpired:
        kill_group(p)
        try:
            out, _ = p.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            out = ""
        return 124, (out or "") + "\n[timed out]", time.monotonic() - start


def count_unittest(out):
    m = re.search(r"Ran (\d+) tests?", out)
    return int(m.group(1)) if m else None


# A test file frame in a stack trace, then the values that are safe to print: booleans, numbers and
# single tokens. Anything with a space is left out, so no page text reaches the summary.
_TEST_FRAME = re.compile(r"\b((?:studio-cf/)?tests/[\w./-]+?\.(?:mjs|cjs|js)):(\d+):\d+")
_SAFE_VALUE = re.compile(r"(actual|expected): ('[\w.#/-]{0,40}'|true|false|null|-?\d+(?:\.\d+)?)\s*$")


def _failure_site(block):
    """' [at tests/x.test.mjs:12, actual 'a', expected 'b']' from the TAP diagnostic block that opens
    `block`, or ''. Only the block's own keys are read: a multi-line value can hold lines like them."""
    if not block or block[0].strip() != "---":
        return ""
    indent = block[0][:len(block[0]) - len(block[0].lstrip())]
    values, frame, key = {}, "", ""
    for line in block[1:]:
        if line.strip() == "..." and line.startswith(indent + "."):
            break
        own = line.startswith(indent) and line[len(indent):len(indent) + 1].strip()
        if own:
            key = line[len(indent):].split(":", 1)[0]
            v = _SAFE_VALUE.match(line[len(indent):])
            if v:
                values[v.group(1)] = v.group(2)
        hit = key == "stack" and not frame and _TEST_FRAME.search(line)
        if hit:
            frame = f"{hit.group(1)}:{hit.group(2)}"
    parts = ([f"at {frame}"] if frame else []) + [f"{k} {values[k]}" for k in ("actual", "expected") if k in values]
    return f" [{', '.join(parts)}]" if parts else ""


def failed_tests(out, limit=30):
    """Names of the failing tests: TAP `not ok N - name` lines (node) and unittest FAIL:/ERROR: lines,
    each followed by the first `error:` line of its TAP diagnostic block when there is one, and by the
    failing line and short values, which tell apart two assertions that have no message."""
    names, lines = [], out.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"\s*not ok \d+ - (.*)", line) or re.match(r"((?:FAIL|ERROR): .*)", line)
        if not m or any(n[0] == m.group(1) for n in names):
            continue
        reason = ""
        for nxt in lines[i + 1:i + 40]:
            if re.match(r"\s*(not )?ok \d+ - ", nxt):
                break
            e = re.match(r"\s*error: (.*)", nxt)
            if e:
                reason = e.group(1).strip()
                if reason in ("|-", "|", ">-", ">"):  # YAML block scalar: the message starts on the next line
                    body = lines[lines.index(nxt, i) + 1:i + 40]
                    reason = next((b.strip() for b in body if b.strip()), "")
                reason = reason[:300]
                break
        names.append((m.group(1), reason + ("" if m.group(1).startswith(("FAIL: ", "ERROR: ")) else _failure_site(lines[i + 1:i + 80]))))
    return [f"failed: {n}" + (f" -- {r.strip()}" if r else "") for n, r in names[:limit]]


def count_node(out):
    ok = re.search(r"(?:%s|#)\s+pass\s+(\d+)" % INFO, out)
    bad = re.search(r"(?:%s|#)\s+fail\s+(\d+)" % INFO, out)
    return (int(ok.group(1)) if ok else None), (int(bad.group(1)) if bad else None)


SKIP_UNITTEST_RE = re.compile(r"\.\.\. skipped '(.*)'$", re.M)
SKIP_NODE_RE = re.compile(r"^\s*ok \d+ - .*? # SKIP\b ?(.*)$", re.M)
FONT_DEFAULT_RE = re.compile(r'^FONT_PYTHON_DEFAULT\s*=\s*"([^"]+)"', re.M)


def skip_reasons(out, counter):
    """{reason: count} for the tests a suite skipped, read from unittest -v or node's TAP output."""
    rx = SKIP_UNITTEST_RE if counter == "unittest" else SKIP_NODE_RE if counter == "node" else None
    reasons = {}
    for m in (rx.finditer(out) if rx else ()):
        why = m.group(1).strip() or "(no reason given)"
        reasons[why] = reasons.get(why, 0) + 1
    return reasons


def font_python_fallback(root, python, env):
    """The interpreter to export as VERSFORMS_FONT_PYTHON, or None to leave the environment alone: only when
    the variable is unset, the root's FONT_PYTHON_DEFAULT is not an executable here, and `python` has fontTools
    and brotli."""
    if env.get("VERSFORMS_FONT_PYTHON"):
        return None
    try:
        m = FONT_DEFAULT_RE.search((root / "tools" / "build_public.py").read_text())
    except OSError:
        return None
    if not m or (os.path.isfile(m.group(1)) and os.access(m.group(1), os.X_OK)):
        return None
    p = subprocess.run([python, "-I", "-c", "import fontTools, brotli"], capture_output=True)
    return python if p.returncode == 0 else None


def pick_python(root, override=None):
    """The interpreter the suites run under: --python, else <root>/.venv, else the one running this script."""
    if override:
        return os.path.abspath(override)  # not resolve(): a venv python is a symlink and must stay one
    for sub in ("bin/python", "Scripts/python.exe"):
        cand = root / ".venv" / sub
        if cand.exists():
            return str(cand)
    return sys.executable


def preflight(root, python):
    """Names of required Python packages `python` lacks. Only roots that carry requirements.txt are
    checked, so a bare checkout of something else is not refused for packages it never needs."""
    if not (root / "requirements.txt").exists():
        return []
    code = ("import importlib.util, sys\n"
            "print(' '.join(n for n in sys.argv[1:] if importlib.util.find_spec(n) is None))")
    p = subprocess.run([python, "-I", "-c", code, *REQUIRED_MODULES], capture_output=True, text=True)
    if p.returncode:
        return [f"(interpreter {python} failed: {p.stderr.strip().splitlines()[-1] if p.stderr.strip() else p.returncode})"]
    return [REQUIRED_MODULES[m] for m in p.stdout.split()]


PY_SHARDS = 6  # parallel `py-tests` jobs in .github/workflows/suites.yml (issue #585)
WEIGHTS_FILE = "py-test-weights.json"  # tools/: seconds per tests/test_*.py module, from a measured run
SHARD_RUNNER = ("import sys, unittest; sys.path.insert(0, sys.argv[1]); "
                "unittest.main(module=None, argv=['unittest', '-v', *sys.argv[2:]])")


def py_modules(root):
    """Dotted names (relative to tests/) of every test_*.py that `unittest discover -s tests` finds:
    tests/test_x.py is `test_x`, and a file inside a package (a folder with __init__.py, at any depth,
    such as tests/e2e_witness/) is `e2e_witness.test_e2e_witness`. Sorted."""
    base = root / "tests"
    found = []
    for dirpath, dirs, files in os.walk(base):
        here = Path(dirpath)
        if here != base and not (here / "__init__.py").exists():
            dirs[:] = []  # discover does not descend into a folder that is not a package
            continue
        rel = here.relative_to(base).parts
        found += [".".join(rel + (Path(f).stem,)) for f in files if re.fullmatch(r"test_.*\.py", f)]
    return sorted(found)


def module_weights(root, modules):
    """{module: weight}. Measured seconds from tools/py-test-weights.json; a module it does not list
    weighs the median measured weight (or 1), so a new test file lands in a shard without a re-measure."""
    try:
        measured = json.loads((root / "tools" / WEIGHTS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        measured = {}
    return module_weights_from(measured, modules)


def module_weights_from(measured, modules):
    """module_weights for an already loaded weights mapping."""
    if not isinstance(measured, dict):
        measured = {}
    known = sorted(float(v) for v in measured.values() if isinstance(v, (int, float)))
    fallback = known[len(known) // 2] if known else 1.0
    return {m: float(measured[m]) if isinstance(measured.get(m), (int, float)) else fallback for m in modules}


def shard_modules(modules, weights, count):
    """Split `modules` into `count` shards: heaviest first onto the lightest shard (ties: lowest index).
    Deterministic, and every module lands in exactly one shard. Returns a list of sorted lists."""
    shards = [[] for _ in range(count)]
    loads = [0.0] * count
    for m in sorted(modules, key=lambda m: (-weights.get(m, 1.0), m)):
        i = min(range(count), key=lambda k: (loads[k], k))
        shards[i].append(m)
        loads[i] += weights.get(m, 1.0)
    return [sorted(s) for s in shards]


def parse_shard(text):
    """'K/N' -> (K, N) with 1 <= K <= N <= 64; raises ValueError otherwise."""
    m = re.fullmatch(r"(\d+)/(\d+)", text or "")
    if not m or not 1 <= int(m.group(1)) <= int(m.group(2)) <= 64:
        raise ValueError(f"bad shard {text!r}: write K/N with 1 <= K <= N <= 64, for example 2/{PY_SHARDS}")
    return int(m.group(1)), int(m.group(2))


def plan(root, python=None, shard=None):
    """Return [(name, cmd, counter)] for the suites whose files exist under root.
    `shard` = (K, N) limits py-tests to the K-th of N balanced slices of tests/test_*.py."""
    python = python or sys.executable
    out = [("check", [python, str(root / "tools" / "check.py")], None)]
    if (root / "tools" / "public_guard.py").exists():
        out.append(("public-guard", [python, str(root / "tools" / "public_guard.py"), "--root", str(root)], None))
    if (root / "tools" / "check_site_addresses.py").exists():
        out.append(("site-addresses", [python, str(root / "tools" / "check_site_addresses.py")], None))
    if py_modules(root):
        if shard:
            mods = py_modules(root)
            mine = shard_modules(mods, module_weights(root, mods), shard[1])[shard[0] - 1]
            out.append(("py-tests", [python, "-c", SHARD_RUNNER, str(root / "tests"), *mine], "unittest"))
        else:
            out.append(("py-tests", [python, "-m", "unittest", "discover", "-v", "-s", str(root / "tests"), "-p", "test_*.py"], "unittest"))
    node_files = sorted(f for f in glob.glob(str(root / "tests" / "*.mjs")) if Path(f).name not in (PHONE_TESTS, SPEED_TESTS, WEBKIT_TESTS, READER_A11Y_TESTS))
    if node_files:
        out.append(("node-tests", ["node", "--test", "--test-reporter=tap", "--test-concurrency=1", *node_files], "node"))
    if (root / "tests" / PHONE_TESTS).exists():
        out.append(("phone-viewports", ["node", "--test", "--test-reporter=tap", str(root / "tests" / PHONE_TESTS)], "node"))
    if (root / "tests" / SPEED_TESTS).exists():
        out.append(("speed-budget", ["node", "--test", "--test-reporter=tap", str(root / "tests" / SPEED_TESTS)], "node"))
    if (root / "tests" / READER_A11Y_TESTS).exists():
        out.append(("reader-a11y", ["node", "--test", "--test-reporter=tap", str(root / "tests" / READER_A11Y_TESTS)], "node"))
    if (root / "tests" / WEBKIT_TESTS).exists():
        out.append(("webkit", ["node", "--test", "--test-reporter=tap", str(root / "tests" / WEBKIT_TESTS)], "node"))
    if glob.glob(str(root / "studio-cf" / "tests" / "test_*.py")):
        out.append(("studio-cf-py", [python, "-m", "unittest", "discover", "-v", "-s", str(root / "studio-cf" / "tests"), "-p", "test_*.py"], "unittest"))
    cf_node = sorted(glob.glob(str(root / "studio-cf" / "tests" / "*.test.mjs")))
    if cf_node:
        out.append(("studio-cf-node", ["node", "--test", "--test-reporter=tap", "--test-concurrency=1", *cf_node], "node"))
    if (root / "tools" / "release_gate.py").exists():
        out.append(("release-gate", [python, str(root / "tools" / "release_gate.py")], None))
    if (root / "tools" / "fresh_build_check.py").exists():
        out.append(("fresh-build", [python, str(root / "tools" / "fresh_build_check.py"), "--root", str(root)], None))
    if (root / "tools" / "image_metadata_audit.py").exists():
        out.append(("image-metadata", [python, str(root / "tools" / "image_metadata_audit.py"), "--fixture"], None))
    if (root / "tools" / "origin_audit.py").exists():
        out.append(("origin-audit", [python, str(root / "tools" / "origin_audit.py"), "--fixture"], None))
    if (root / "tools" / "feed_validate.py").exists():
        out.append(("feed-validate", [python, str(root / "tools" / "feed_validate.py"), "--fixture"], None))
    return out


def select_suites(planned, only, skip):
    """The planned suites to run: those named by --only, else every one except the optional ones; never a skipped one."""
    return [s for s in planned if (s[0] in only if only else s[0] not in OPTIONAL_SUITES) and s[0] not in skip]


def git(root, *args):
    p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


CHANGELOG_LAG = 5


def changelog_status(root, python, env, timeout=120):
    """(failed, note) for `tools/changelog.py --check --lag CHANGELOG_LAG`; (False, None) when it passes or
    the tool is absent. Exit 1 with an altered hand-written section is a failure (issue #552); a behind generated
    block (only `missing:` problems; the file is generated from git history, so nothing is lost) is a warning
    (issue #784), as is a refusal (exit 2)."""
    tool = root / "tools" / "changelog.py"
    if not tool.exists():
        return False, None
    code, out, _ = run([python, str(tool), "--check", "--lag", str(CHANGELOG_LAG), "--merge-base", "--root", str(root)],
                       str(root), timeout, env)
    if code == 0:
        return False, None
    last = out.strip().splitlines()[-1] if out.strip() else f"exit {code}"
    if code == 1:
        if any("hand-written sections" in line for line in out.splitlines()):
            return True, f"FAIL changelog --check exit 1: {last}"
        missing = sum(1 for line in out.splitlines() if line.startswith("missing:"))
        return False, (f"warning (not a failure): CHANGELOG.md is behind main by {missing} subject(s); "
                       "run python3 tools/changelog.py --write")
    return False, f"warning (not a failure): changelog --check exit {code}: {last}"


def suite_timing_problems(root, results, budget_data=None):
    """Suites over their tools/gate-time-budget.json budget, or with none (issue #760). `results` as in the receipt.
    A checkout without tools/gate_timing.py (a synthetic tree) is not compared; a real checkout that has lost
    its budget file reports that as a problem."""
    if budget_data is None:
        if not (Path(root) / "tools" / "gate_timing.py").exists():
            return []
        try:
            budget_data = gate_timing.load(root)
        except ValueError as e:
            return [str(e)]
    return gate_timing.assess("suites", [(r["suite"], r["seconds"]) for r in results], budget_data)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent), help="checkout or worktree to test")
    ap.add_argument("--skip", action="append", default=[], choices=SUITES, help="suite to skip (repeatable)")
    ap.add_argument("--only", action="append", default=[], choices=SUITES, help="run only these suites (repeatable)")
    ap.add_argument("--shard", metavar="K/N", help=f"run only the K-th of N balanced slices of py-tests (CI uses 1/{PY_SHARDS} .. {PY_SHARDS}/{PY_SHARDS}); the other suites are unaffected")
    ap.add_argument("--timeout", type=int, default=900, help="seconds per suite (default 900)")
    ap.add_argument("--python", help="interpreter for the Python suites (default <root>/.venv if present, else this one)")
    ap.add_argument("--no-preflight", action="store_true", help="do not refuse when required Python packages are missing")
    ap.add_argument("--tmpdir", help="directory for TMPDIR while tests run (keeps scratch off the system disk)")
    ap.add_argument("--json", dest="json_out", help="write the receipt as JSON to this path")
    ap.add_argument("--suite-output", help="directory in which to save each suite's complete output")
    ap.add_argument("--timings", action="store_true", help="print each suite's seconds and its share of tools/gate-time-budget.json after the receipt")
    ap.add_argument("--status", action="store_true", help='post one commit status, context "local-ci", on HEAD')
    a = ap.parse_args()

    root = Path(a.root).resolve()
    if not (root / "tools" / "check.py").exists():
        print(f"refused: {root} has no tools/check.py", file=sys.stderr)
        return 2

    rc, sha, _ = git(root, "rev-parse", "HEAD")
    if rc:
        print("refused: not a git checkout", file=sys.stderr)
        return 2
    _, branch, _ = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    _, dirty, _ = git(root, "status", "--porcelain")

    if a.status:
        if dirty:
            print("refused: the working tree is not clean, so the result would not describe the commit:\n" + dirty, file=sys.stderr)
            return 2
        _, contained, _ = git(root, "branch", "-r", "--contains", sha)
        if not contained:
            print(f"refused: HEAD {sha[:8]} is not on any remote branch; push it first", file=sys.stderr)
            return 2
        if not shutil.which("gh"):
            print("refused: gh is not installed", file=sys.stderr)
            return 2

    env = dict(os.environ)
    if a.tmpdir:
        tmpdir = Path(a.tmpdir).resolve()  # suites run with cwd=root, so a relative TMPDIR would point elsewhere
        tmpdir.mkdir(parents=True, exist_ok=True)
        env["TMPDIR"] = str(tmpdir)

    python = pick_python(root, a.python)
    bin_dir = str(Path(python).parent)
    if python != sys.executable or (Path(python).parent.parent / "pyvenv.cfg").exists():
        # Suites also spawn a bare `python3` (build_dist.py, build_reader.py, ...); it must be the same environment.
        path_parts = env.get("PATH", "").split(os.pathsep) if env.get("PATH") else []
        if not path_parts or path_parts[0] != bin_dir:
            env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")
        env["VIRTUAL_ENV"] = str(Path(python).parent.parent)
    if not a.no_preflight:
        miss = preflight(root, python)
        if miss:
            print(f"refused: {python} lacks {', '.join(miss)}.\nSet up the environment once with:  python3 tools/bootstrap_env.py\n(or pass --python PATH, or --no-preflight to run anyway)", file=sys.stderr)
            return 2

    notes = []
    font_py = font_python_fallback(root, python, env)
    if font_py:
        env["VERSFORMS_FONT_PYTHON"] = font_py
        notes.append(f"VERSFORMS_FONT_PYTHON unset and the default font venv is absent here; using {font_py} (has fontTools and brotli)")

    shard = None
    if a.shard:
        try:
            shard = parse_shard(a.shard)
        except ValueError as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2
    selected = select_suites(plan(root, python, shard), a.only, a.skip)
    output_dir = Path(a.suite_output).resolve() if a.suite_output else None
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for name, cmd, counter in selected:
        code, out, secs = run(cmd, str(root), a.timeout, env)
        if output_dir:
            (output_dir / f"{name}.txt").write_text(out, encoding="utf-8")
        # A complete local run can enforce the global ceiling here. Sharded CI checks the saved
        # outputs together after every shard, rather than incorrectly applying a global count to
        # each slice independently.
        if name == "py-tests" and not shard and (root / "tools" / "skip-budget.json").exists():
            report = io.StringIO()
            try:
                budget, allowed = skip_budget.load_budget(root / "tools" / "skip-budget.json")
                with contextlib.redirect_stdout(report):
                    budget_ok = skip_budget.assess(skip_budget.parse_output(out), budget, allowed)
            except ValueError as exc:
                budget_ok = False
                report.write(f"skip-budget: refused: {exc}\n")
            out += "\n" + report.getvalue()
            if not budget_ok:
                code = code or 1
        detail = ""
        skipped = 0
        if counter == "unittest":
            n = count_unittest(out)
            detail = f"{n} tests" if n is not None else ""
            skip_match = re.search(r"\bskipped=(\d+)", out)
            skipped = int(skip_match.group(1)) if skip_match else 0
        elif counter == "node":
            ok, bad = count_node(out)
            detail = f"{ok} pass, {bad} fail" if ok is not None else ""
            skip_match = re.search(r"(?:%s|#)\s+skipped\s+(\d+)" % INFO, out)
            skipped = int(skip_match.group(1)) if skip_match else 0
            if bad:
                code = code or 1
        elif name == "check":
            detail = out.strip().splitlines()[-1] if out.strip() else ""
        elif name in ("release-gate", "public-guard", "fresh-build", "image-metadata", "origin-audit", "feed-validate"):
            detail = out.strip().splitlines()[-1] if out.strip() else ""
        if skipped:
            detail += f", {skipped} skipped"
        results.append({"suite": name, "ok": code == 0, "exit": code, "seconds": round(secs, 1), "detail": detail,
                        "skipped": skipped, "skip_reasons": skip_reasons(out, counter),
                        "failed": failed_tests(out) if code else [],
                        "tail": out.strip().splitlines()[-12:] if code else []})

    if not results:
        print("refused: no suite selected", file=sys.stderr)
        return 2
    changelog_failed, changelog_note = changelog_status(root, python, env)
    if changelog_note:
        notes.append(changelog_note)
    timing_problems = suite_timing_problems(root, results)
    passed = all(r["ok"] for r in results) and not changelog_failed and not timing_problems

    print(f"local-ci  {branch}@{sha[:8]}  root={root}  tree={'dirty' if dirty else 'clean'}")
    for r in results:
        print(f"  {'PASS' if r['ok'] else 'FAIL'}  {r['suite']:<15} {r['detail']:<28} {r['seconds']:>6.1f}s")
        for line in r["failed"]:
            print("        " + line)
        for line in r["tail"]:
            print("        " + line)
    total_skipped = sum(r["skipped"] for r in results)
    for r in results:
        if r["skipped"] or r["skip_reasons"]:
            print(f"  skipped in {r['suite']}:")
            for why, n in sorted(r["skip_reasons"].items(), key=lambda kv: (-kv[1], kv[0])):
                print(f"    {n:>4} x {why}")
            listed = sum(r["skip_reasons"].values())
            if listed < r["skipped"]:
                print(f"    {r['skipped'] - listed:>4} x (reason not printed by the runner)")
    if a.timings:
        print("  timings (largest share of budget first):")
        try:
            budget = gate_timing.load(root)
        except ValueError:
            budget = {}
        for line in gate_timing.table("suites", [(r["suite"], r["seconds"]) for r in results], budget):
            print("  " + line)
    for line in timing_problems:
        print("  GATE-TIMING " + line)
    for note in notes:
        print("  note: " + note)
    print("RESULT:", ("PASS" if passed else "FAIL") + (f" ({total_skipped} skipped)" if total_skipped else ""))

    receipt = {"sha": sha, "branch": branch, "tree": "dirty" if dirty else "clean", "passed": passed, "notes": notes, "timing_problems": timing_problems, "suites": results}
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(receipt, indent=2) + "\n")

    if a.status:
        # The suites can run for minutes and may edit files or switch commits. Posting a result for
        # the SHA read before they ran would then describe a commit that was not what got tested.
        _, sha_after, _ = git(root, "rev-parse", "HEAD")
        _, dirty_after, _ = git(root, "status", "--porcelain")
        if sha_after != sha or dirty_after:
            what = dirty_after or f"HEAD {sha[:8]} -> {sha_after[:8]}"
            print("refused: the checkout changed while the suites ran, so the result would not describe a commit:\n" + what, file=sys.stderr)
            return 2
        rc, url, _ = git(root, "remote", "get-url", "origin")
        m = re.search(r"github\.com[:/]+([^/]+)/([^/]+?)(?:\.git)?$", url or "")
        if not m:
            print(f"refused: cannot read owner/repo from origin {url!r}", file=sys.stderr)
            return 2
        desc = "; ".join(f"{r['suite']} {'ok' if r['ok'] else 'FAILED'}" + (f" ({r['detail']})" if r["detail"] and r["ok"] else "") for r in results)
        coverage = f" ({total_skipped} skipped)" if total_skipped else ""
        desc = (f"run locally{coverage}, not by GitHub Actions: " + desc)[:140]
        p = subprocess.run(["gh", "api", "-X", "POST", f"repos/{m.group(1)}/{m.group(2)}/statuses/{sha}", "-f", f"state={'success' if passed else 'failure'}", "-f", "context=local-ci", "-f", f"description={desc}", "--jq", ".url"], capture_output=True, text=True)
        if p.returncode:
            print("status NOT posted: " + (p.stderr or p.stdout).strip(), file=sys.stderr)
            return 2
        print("status posted:", p.stdout.strip())

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
