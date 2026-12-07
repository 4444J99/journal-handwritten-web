#!/usr/bin/env python3
"""Tool and test inventory: which tests import or run each script in tools/ (issue #680).

    python3 tools/test_inventory.py [--root DIR] [--list] [--json] [--check]

Default: print the inventory (every tool with the test files that cover it, then the tools with none).
--check exits 1 when a tool has no covering test and no entry in tools/test-inventory-allow.json, when
an entry is for a tool that is now covered or no longer exists, or when an entry has no reason. The
allow list can therefore only shrink: fix a gap by writing a test and deleting its entry.

A test file covers a tool when it imports the module (`import x`, `from x import`, `import_module("x")`,
a JavaScript `import ... 'x.mjs'`) or names its path or exact file name (`tools/x.py`, `"x.py"`, `'x.mjs'`);
a bare word in a comment does not count. tests/test_tool_coverage.py, the older name-mention check, is
not counted as covering anything. Stdlib only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOW = "tools/test-inventory-allow.json"
SUFFIXES = {".py", ".mjs", ".cjs", ".js"}
SKIP_TESTS = {"test_tool_coverage.py"}


def tool_names(root):
    return sorted(p.name for p in (Path(root) / "tools").iterdir() if p.is_file() and p.suffix in SUFFIXES)


def test_files(root):
    out = {}
    for p in sorted((Path(root) / "tests").rglob("*")):
        if p.is_file() and p.name not in SKIP_TESTS and "__pycache__" not in p.parts:
            try:
                out[p.relative_to(root).as_posix()] = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                pass
    return out


FILE = r"[\w.-]+\.(?:py|mjs|cjs|js)"
FILE_RES = (re.compile(r"tools/(" + FILE + ")"), re.compile(r"[\"'](" + FILE + r")[\"']"))
IMPORT_RE = re.compile(r"^[ \t]*import[ \t]+([\w., \t]+)", re.M)
FROM_RE = re.compile(r"^[ \t]*from[ \t]+(\w+)[ \t]+import\b", re.M)
MODULE_RE = re.compile(r"import_module\(\s*[\"'](\w+)[\"']")


def references(text):
    """(modules imported, tool file names named) in one test file, found in a single pass."""
    modules = set(FROM_RE.findall(text)) | set(MODULE_RE.findall(text))
    for group in IMPORT_RE.findall(text):
        for part in group.split(","):
            words = part.split()
            if words:
                modules.add(words[0].split(".")[0])
    names = set()
    for rx in FILE_RES:
        names.update(rx.findall(text))
    return modules, names


def covers(name, refs):
    modules, names = refs
    return name in names or Path(name).stem in modules


def inventory(root):
    """{tool: [test file, ...]} for every tool."""
    refs = {f: references(s) for f, s in test_files(root).items()}
    return {t: [f for f, r in refs.items() if covers(t, r)] for t in tool_names(root)}


def load_allow(root):
    p = Path(root) / ALLOW
    if not p.is_file():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{ALLOW} must be an object of tool name -> reason")
    return data


def problems(root):
    root = Path(root)
    try:
        allow = load_allow(root)
    except ValueError as e:
        return [str(e)]
    inv = inventory(root)
    out = []
    for t, tests in inv.items():
        if not tests and t not in allow:
            out.append(f"{t} has no test that imports or runs it: add a test, or an entry with a reason in {ALLOW}")
    for t, why in allow.items():
        if t not in inv:
            out.append(f"{ALLOW}: {t} is not a tool in tools/ (remove the entry)")
        elif inv[t]:
            out.append(f"{ALLOW}: {t} is now covered by {inv[t][0]} (remove the entry)")
        if not isinstance(why, str) or not why.strip():
            out.append(f"{ALLOW}: {t} has no reason")
    return out


def run_check(root):
    """Problems for tools/check.py."""
    return problems(root)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--list", action="store_true", help="list every tool with its tests")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root)
    if a.check:
        found = problems(root)
        for p in found:
            print(p)
        print(f"test inventory: {len(found)} problem(s)")
        return 1 if found else 0
    inv = inventory(root)
    try:
        allow = load_allow(root)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    gaps = sorted(t for t, v in inv.items() if not v)
    if a.json:
        print(json.dumps({"tools": inv, "gaps": gaps, "allowed": sorted(allow)}, indent=1, sort_keys=True))
        return 0
    print(f"tools: {len(inv)}; with a test: {len(inv) - len(gaps)}; without: {len(gaps)} ({len([g for g in gaps if g in allow])} allowed with a reason)")
    if a.list:
        for t, v in inv.items():
            print(f"  {t}: {', '.join(v) if v else '-'}")
    for t in gaps:
        print(f"  no test: {t}" + (f"  ({allow[t]})" if t in allow else "  (NOT ALLOWED)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
