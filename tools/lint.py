#!/usr/bin/env python3
"""Static lint for the repository's own code, standard library only (JHW #641).

Python (every tools/**/*.py, tests/**/*.py and studio*/**/*.py) is parsed with ``ast`` and ``symtable``:

    syntax             the file does not parse
    unused-import      an imported name is never used (imports in a ``try`` that catches ImportError are
                       availability probes, a line marked ``# noqa`` or ``# noqa: F401`` is a declared re-export,
                       and ``__init__.py`` is not checked)
    undefined-name     a name is read but bound nowhere it can be seen (builtins excepted; a file with
                       ``from x import *`` is not checked for this rule)
    duplicate-def      two top-level functions or classes of one file share a name (``@overload`` excepted)
    bare-except        ``except:`` that does not re-raise

JavaScript (every .mjs/.js/.cjs under tools/, tests/, site/, studio/, studio-cf/) is run through ``node --check``
(rule ``js-syntax``).

Exceptions live in tools/lint_allow.txt, one per line: ``path | rule | subject | reason``. ``subject`` is the
imported or defined name (``*`` for any); ``reason`` is required. An entry that matches nothing is itself a
problem (rule ``stale-allow``), so the list cannot outlive the code it excuses.

    python3 tools/lint.py            # exit 1 and name every problem
"""
from __future__ import annotations

import ast
import builtins
import re
import subprocess
import symtable
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOW_FILE = "tools/lint_allow.txt"
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "var"}
PY_ROOTS = ("tools", "tests")
JS_ROOTS = ("tools", "tests", "site", "studio", "studio-cf")
JS_SUFFIXES = {".mjs", ".js", ".cjs"}
MODULE_NAMES = {"__file__", "__name__", "__doc__", "__package__", "__spec__", "__loader__", "__builtins__",
                "__path__", "__cached__", "__annotations__", "__qualname__", "__module__", "__class__", "__debug__",
                # names the interpreter itself introduces (symtable shows some of them as referenced globals,
                # e.g. __conditional_annotations__ for a module-level annotated assignment on Python 3.14)
                "__conditional_annotations__", "__classdict__", "__classdictcell__", "__classcell__",
                "__type_params__", "__static_attributes__", "__firstlineno__"}
BUILTINS = set(dir(builtins)) | MODULE_NAMES
RULES = ("syntax", "unused-import", "undefined-name", "duplicate-def", "bare-except", "js-syntax", "stale-allow")


def _walk_files(root: Path, top: str, suffixes: set[str]) -> list[Path]:
    base = root / top
    found: list[Path] = []
    if not base.is_dir():
        return found
    for path in sorted(base.rglob("*")):
        rel_parts = path.relative_to(root).parts
        if any(part in SKIP_DIRS for part in rel_parts[:-1]):
            continue
        if path.is_file() and path.suffix in suffixes:
            found.append(path)
    return found


def python_files(root: Path) -> list[Path]:
    seen: dict[Path, None] = {}
    tops = list(PY_ROOTS) + sorted(p.name for p in root.iterdir() if p.is_dir() and p.name.startswith("studio"))
    for top in tops:
        for path in _walk_files(root, top, {".py"}):
            seen[path] = None
    return sorted(seen)


def js_files(root: Path) -> list[Path]:
    seen: dict[Path, None] = {}
    for top in JS_ROOTS:
        for path in _walk_files(root, top, JS_SUFFIXES):
            seen[path] = None
    return sorted(seen)


# ---------------------------------------------------------------------------------------------- allow file

def load_allow(root: Path) -> tuple[list[tuple[str, str, str, str, int]], list[str]]:
    """Return (entries, problems). An entry is (path, rule, subject, reason, line number)."""
    entries: list[tuple[str, str, str, str, int]] = []
    problems: list[str] = []
    path = root / ALLOW_FILE
    if not path.is_file():
        return entries, problems
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 4 or not all(parts[:3]) or not "|".join(parts[3:]).strip():
            problems.append(f"{ALLOW_FILE}:{number}: allow entry needs 'path | rule | subject | reason' with a reason")
            continue
        if parts[1] not in RULES:
            problems.append(f"{ALLOW_FILE}:{number}: unknown rule {parts[1]!r} (rules: {', '.join(RULES)})")
            continue
        entries.append((parts[0], parts[1], parts[2], " | ".join(parts[3:]), number))
    return entries, problems


# ----------------------------------------------------------------------------------------------- python

class Finding:
    __slots__ = ("path", "line", "rule", "subject", "text")

    def __init__(self, path: str, line: int, rule: str, subject: str, text: str):
        self.path, self.line, self.rule, self.subject, self.text = path, line, rule, subject, text

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.rule}: {self.text}"


def _catches_import_error(handler: ast.ExceptHandler) -> bool:
    kinds = []
    if isinstance(handler.type, ast.Tuple):
        kinds = list(handler.type.elts)
    elif handler.type is not None:
        kinds = [handler.type]
    for kind in kinds:
        name = kind.attr if isinstance(kind, ast.Attribute) else getattr(kind, "id", "")
        if name in {"ImportError", "ModuleNotFoundError", "Exception", "BaseException"}:
            return True
    return handler.type is None


def _probe_import_nodes(tree: ast.AST) -> set[int]:
    """ids of Import nodes sitting in the body of a ``try`` that has an ImportError handler."""
    probes: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and any(_catches_import_error(h) for h in node.handlers):
            for stmt in node.body:
                for inner in ast.walk(stmt):
                    if isinstance(inner, (ast.Import, ast.ImportFrom)):
                        probes.add(id(inner))
    return probes


def _string_annotation_names(tree: ast.AST) -> set[str]:
    """Names used inside string annotations ("Foo | None") and in ``__all__``."""
    names: set[str] = set()

    def from_text(text: str) -> None:
        try:
            parsed = ast.parse(text, mode="eval")
        except SyntaxError:
            return
        names.update(n.id for n in ast.walk(parsed) if isinstance(n, ast.Name))

    def from_annotation(node: ast.AST | None) -> None:
        if node is None:
            return
        for inner in ast.walk(node):
            if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                from_text(inner.value)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            from_annotation(node.returns)
            args = node.args
            for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]:
                if arg is not None:
                    from_annotation(arg.annotation)
        elif isinstance(node, ast.AnnAssign):
            from_annotation(node.annotation)
        elif isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
                for inner in ast.walk(node.value):
                    if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                        names.add(inner.value)
    return names


def _noqa_f401(line: str) -> bool:
    """True when the line carries ``# noqa`` (bare) or ``# noqa: ... F401 ...``."""
    match = re.search(r"#\s*noqa\b(?::\s*([A-Za-z0-9, ]+))?", line)
    if not match:
        return False
    codes = match.group(1)
    return codes is None or "F401" in {c.strip() for c in codes.split(",")}


def _unused_imports(tree: ast.AST, rel: str, lines: list[str]) -> list[Finding]:
    if Path(rel).name == "__init__.py":
        return []
    probes = _probe_import_nodes(tree)
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Store)}
    used |= _string_annotation_names(tree)
    found: list[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)) or id(node) in probes:
            continue
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            continue
        if any(_noqa_f401(lines[n - 1]) for n in range(node.lineno, (node.end_lineno or node.lineno) + 1)
               if n <= len(lines)):
            continue
        for alias in node.names:
            if alias.name == "*":
                continue
            bound = alias.asname or alias.name.split(".")[0]
            if alias.asname and alias.asname == alias.name:  # ``import x as x``: an explicit re-export
                continue
            if bound not in used:
                found.append(Finding(rel, node.lineno, "unused-import", bound, f"{bound!r} is imported but never used"))
    return found


def _module_bound_names(table: symtable.SymbolTable) -> set[str]:
    """Names bound at module level, plus names bound by ``global`` declarations inside functions."""
    bound = {s.get_name() for s in table.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}

    def descend(sub: symtable.SymbolTable) -> None:
        for child in sub.get_children():
            for sym in child.get_symbols():
                if sym.is_declared_global() and (sym.is_assigned() or sym.is_imported() or sym.is_namespace()):
                    bound.add(sym.get_name())
            descend(child)

    descend(table)
    return bound


def _undefined_names(tree: ast.AST, source: str, rel: str) -> list[Finding]:
    if any(isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names) for n in ast.walk(tree)):
        return []
    try:
        top = symtable.symtable(source, rel, "exec")
    except SyntaxError:
        return []
    bound = _module_bound_names(top)
    missing: set[str] = set()

    def visit(table: symtable.SymbolTable) -> None:
        for sym in table.get_symbols():
            name = sym.get_name()
            if not sym.is_referenced() or name in bound or name in BUILTINS or name.startswith("."):
                continue
            if table.get_type() == "module" or sym.is_global():
                missing.add(name)
        for child in table.get_children():
            visit(child)

    visit(top)
    if not missing:
        return []
    first: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in missing:
            first[node.id] = min(first.get(node.id, node.lineno), node.lineno)
    return [Finding(rel, first.get(name, 1), "undefined-name", name, f"{name!r} is read but never bound")
            for name in sorted(missing, key=lambda n: (first.get(n, 1), n))]


def _is_overload(node: ast.AST) -> bool:
    for deco in getattr(node, "decorator_list", []):
        name = deco.attr if isinstance(deco, ast.Attribute) else getattr(deco, "id", "")
        if name == "overload":
            return True
    return False


def _duplicate_defs(tree: ast.Module, rel: str) -> list[Finding]:
    seen: dict[str, int] = {}
    found: list[Finding] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not _is_overload(node):
            if node.name in seen:
                found.append(Finding(rel, node.lineno, "duplicate-def", node.name,
                                     f"{node.name!r} is defined again (first on line {seen[node.name]})"))
            else:
                seen[node.name] = node.lineno
    return found


def _bare_excepts(tree: ast.AST, rel: str) -> list[Finding]:
    found: list[Finding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            if not any(isinstance(n, ast.Raise) for stmt in node.body for n in ast.walk(stmt)):
                found.append(Finding(rel, node.lineno, "bare-except", "*",
                                     "bare 'except:' swallows everything, KeyboardInterrupt included"))
    return found


def lint_python_source(source: str, rel: str) -> list[Finding]:
    try:
        tree = ast.parse(source, filename=rel)
    except SyntaxError as err:
        return [Finding(rel, err.lineno or 1, "syntax", "*", f"does not parse: {err.msg}")]
    return (_unused_imports(tree, rel, source.splitlines()) + _undefined_names(tree, source, rel)
            + _duplicate_defs(tree, rel) + _bare_excepts(tree, rel))


# ----------------------------------------------------------------------------------------------- javascript

def _node_check(path: Path) -> str | None:
    try:
        run = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "node --check timed out"
    if run.returncode == 0:
        return None
    lines = [ln for ln in run.stderr.splitlines() if ln.strip()]
    for ln in lines:
        if "Error" in ln:
            return ln.strip()
    return lines[0].strip() if lines else f"node --check exited {run.returncode}"


def lint_js(root: Path, files: list[Path]) -> tuple[list[Finding], str | None]:
    if not files:
        return [], None
    try:
        subprocess.run(["node", "--version"], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return [], "node not found: JavaScript syntax was not checked"
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_node_check, files))
    found = [Finding(path.relative_to(root).as_posix(), 1, "js-syntax", "*", message)
             for path, message in zip(files, results) if message]
    return found, None


# -------------------------------------------------------------------------------------------------- driver

def apply_allow(findings: list[Finding], entries: list[tuple[str, str, str, str, int]]) -> tuple[list[Finding], list[Finding]]:
    """Drop allowed findings; return (remaining findings, stale-allow findings)."""
    used: set[int] = set()
    remaining: list[Finding] = []
    for finding in findings:
        hit = False
        for index, (path, rule, subject, _reason, _line) in enumerate(entries):
            if path == finding.path and rule == finding.rule and subject in ("*", finding.subject):
                used.add(index)
                hit = True
        if not hit:
            remaining.append(finding)
    stale = [Finding(ALLOW_FILE, entries[i][4], "stale-allow", entries[i][2],
                     f"allow entry for {entries[i][0]} ({entries[i][1]}, {entries[i][2]}) matches nothing; remove it")
             for i in range(len(entries)) if i not in used]
    return remaining, stale


def run(root: Path = ROOT) -> tuple[list[str], list[str]]:
    """Return (problem lines, notes)."""
    entries, problems = load_allow(root)
    findings: list[Finding] = []
    for path in python_files(root):
        rel = path.relative_to(root).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as err:
            findings.append(Finding(rel, 1, "syntax", "*", f"cannot be read: {err}"))
            continue
        findings.extend(lint_python_source(source, rel))
    js_found, note = lint_js(root, js_files(root))
    findings.extend(js_found)
    remaining, stale = apply_allow(findings, entries)
    lines = problems + [str(f) for f in remaining + stale]
    return lines, ([note] if note else [])


def main() -> int:
    lines, notes = run(ROOT)
    for note in notes:
        print(f"note: {note}")
    for line in lines:
        print(line)
    print(f"lint: {len(lines)} problem(s)")
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
