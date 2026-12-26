#!/usr/bin/env python3
"""Rollback drill: rebuild the public site at each release tag and verify it (#696).

    python3 tools/rollback_drill.py [--last N] [--root PATH] [--python PATH] [--timeout SECS] [--json]

For each release tag matching `v*` (or the last N tags in version order), this tool checks the tag
out into a temporary detached git worktree, runs that tag's own `tools/build_public.py` inside the
worktree, checks that the output built cleanly and is non-empty where the tag declared released
pieces, runs that tag's `tools/public_guard.py --base HEAD` over the built tree, and computes the
output file count and a SHA-256 content digest. Every temporary worktree is removed afterwards, even
on failure. The drill itself never pushes, deploys, or fetches. A tag's scripts get only the variables
named in TAG_ENV_KEEP from the caller's environment; their network access is not blocked.

Exit status: 0 all checked tags passed; 1 a tag failed or no tags matched; 2 could not run; 64 usage.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

EXIT_OK, EXIT_FAIL, EXIT_ERROR, EXIT_USAGE = 0, 1, 2, 64
ROOT = Path(__file__).resolve().parent.parent
BUILD_SUBDIR = "_rollback_drill_build"
# What a tag's own scripts inherit: enough to find programs, the home and temp folders, the locale and
# the font interpreter. Tokens, proxies and GIT_* overrides in the caller's shell are not passed on.
TAG_ENV_KEEP = ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "LC_CTYPE", "VERSFORMS_FONT_PYTHON", "SYSTEMROOT")


class DrillError(Exception):
    """Repository or runtime error preventing the drill from running."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
    )
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        raise DrillError(f"git {' '.join(args[:2])} failed: {detail}")
    return proc


def list_release_tags(root: Path, last: int | None = None) -> list[str]:
    """Return `v*` tags in version order, optionally limited to the last `last` tags."""
    if not root.exists():
        raise DrillError(f"repository path does not exist: {root.name}")
    probe = _git(root, "rev-parse", "--git-dir", check=False)
    if probe.returncode != 0:
        raise DrillError("target path is not a git repository")
    out = _git(root, "tag", "-l", "v*", "--sort=v:refname").stdout
    tags = [line.strip() for line in out.splitlines() if line.strip()]
    if last is not None:
        return tags[-last:]
    return tags


def digest_directory(out_dir: Path) -> tuple[int, int, str | None]:
    """Return `(file_count, total_bytes, sha256_hex)` over all files under `out_dir`."""
    if not out_dir.is_dir():
        return 0, 0, None
    files = sorted(
        (p for p in out_dir.rglob("*") if p.is_file() and not p.is_symlink()),
        key=lambda p: p.relative_to(out_dir).as_posix(),
    )
    if not files:
        return 0, 0, None
    overall = hashlib.sha256()
    total_bytes = 0
    for path in files:
        rel = path.relative_to(out_dir).as_posix()
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 16), b""):
                h.update(chunk)
                total_bytes += len(chunk)
        overall.update(f"{h.hexdigest()}  {rel}\n".encode("utf-8"))
    return len(files), total_bytes, overall.hexdigest()


def read_release_pieces(wt: Path) -> tuple[int, str | None]:
    """Read `release/public.json` in `wt`, returning `(piece_count, error_or_none)`."""
    rel_path = wt / "release" / "public.json"
    if not rel_path.is_file():
        return 0, None
    try:
        doc = json.loads(rel_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return 0, f"invalid release/public.json: {exc}"
    if not isinstance(doc, dict):
        return 0, "invalid release/public.json: expected JSON object"
    pieces = doc.get("pieces")
    if pieces is None:
        return 0, None
    if not isinstance(pieces, list) or not all(isinstance(item, str) for item in pieces):
        return 0, "invalid release/public.json: pieces must be a list of strings"
    return len(list(dict.fromkeys(pieces))), None


def check_non_empty(
    out_dir: Path, release_pieces: int, file_count: int, total_bytes: int
) -> tuple[bool, str | None]:
    """Verify the built output is non-empty and carries pieces when declared."""
    index_file = out_dir / "index.html"
    if file_count <= 0 or not index_file.is_file() or index_file.stat().st_size <= 0:
        return False, "built output has no non-empty index.html"
    if release_pieces > 0:
        if total_bytes <= 0:
            return False, "built output has zero total bytes"
        data_file = out_dir / "data" / "j.json"
        if not data_file.is_file():
            return False, "release declares pieces but built output lacks data/j.json"
        try:
            doc = json.loads(data_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return False, f"built data/j.json is unreadable: {exc}"
        if not isinstance(doc, dict) or not (doc.get("pieces") or []):
            return False, "release declares pieces but built data/j.json has no pieces"
    return True, None


def remove_worktree(root: Path, wt: Path) -> None:
    """Force-remove a temporary worktree directory and prune git worktree metadata."""
    _git(root, "worktree", "remove", "--force", str(wt), check=False)
    if wt.exists():
        shutil.rmtree(wt, ignore_errors=True)
    _git(root, "worktree", "prune", check=False)


def _python_has_font_deps(python: str) -> bool:
    try:
        same_exe = Path(python).resolve() == Path(sys.executable).resolve()
    except OSError:
        same_exe = False
    if same_exe:
        return (
            importlib.util.find_spec("fontTools") is not None
            and importlib.util.find_spec("brotli") is not None
        )
    try:
        probe = subprocess.run(
            [python, "-c", "import fontTools, brotli"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return probe.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _sanitize_lines(text: str, wt: Path, limit: int = 5) -> list[str]:
    wt_str = str(wt)
    wt_resolved = str(wt.resolve())
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        line = line.replace(wt_resolved + os.sep, "").replace(wt_str + os.sep, "")
        line = line.replace(wt_resolved, "<worktree>").replace(wt_str, "<worktree>")
        lines.append(line)
        if len(lines) >= limit:
            break
    return lines


def _pick_build_subdir(wt: Path) -> str | None:
    candidate = BUILD_SUBDIR
    for idx in range(10):
        name = candidate if idx == 0 else f"{candidate}_{idx}"
        ignored = _git(wt, "check-ignore", "-q", name, check=False)
        if ignored.returncode != 0:
            return name
    return None


def _resolve_python(python: str) -> str:
    """Anchor a relative interpreter path (one with a separator) to the invoking directory.

    The build and guard run with cwd set to a temporary worktree, so a path like
    `.venv/bin/python` would otherwise be looked up there.  Bare names keep PATH lookup.
    """
    if os.sep in python or (os.altsep and os.altsep in python):
        return os.path.abspath(python)
    return python


def drill_tag(
    root: Path, tag: str, *, python: str = sys.executable, timeout: int = 300
) -> dict:
    """Check out `tag` into a temporary worktree, build, check non-empty, run public_guard, and clean up."""
    python = _resolve_python(python)
    rev = _git(root, "rev-parse", "--verify", "--quiet", f"{tag}^{{commit}}", check=False)
    commit = rev.stdout.strip()
    if rev.returncode != 0 or not commit:
        return {
            "tag": tag,
            "commit": "",
            "ok": False,
            "release_pieces": 0,
            "build_ok": False,
            "non_empty_ok": False,
            "guard_ok": False,
            "file_count": 0,
            "total_bytes": 0,
            "digest": None,
            "errors": [f"cannot resolve tag {tag!r}"],
        }

    errors: list[str] = []
    release_pieces = 0
    build_ok = False
    non_empty_ok = False
    guard_ok = False
    file_count = 0
    total_bytes = 0
    digest: str | None = None

    with tempfile.TemporaryDirectory(prefix="rollback-drill-") as tmpdir:
        wt = Path(tmpdir) / "worktree"
        try:
            add_proc = _git(root, "worktree", "add", "--detach", str(wt), tag, check=False)
            if add_proc.returncode != 0:
                detail = (add_proc.stderr or add_proc.stdout).strip() or f"exit {add_proc.returncode}"
                errors.append(f"git worktree add failed: {detail}")
                return {
                    "tag": tag,
                    "commit": commit[:12],
                    "ok": False,
                    "release_pieces": 0,
                    "build_ok": False,
                    "non_empty_ok": False,
                    "guard_ok": False,
                    "file_count": 0,
                    "total_bytes": 0,
                    "digest": None,
                    "errors": errors,
                }

            release_pieces, rel_err = read_release_pieces(wt)
            if rel_err:
                errors.append(rel_err)

            builder = wt / "tools" / "build_public.py"
            guard_tool = wt / "tools" / "public_guard.py"
            if not builder.is_file():
                errors.append("tools/build_public.py not present at tag")
            else:
                env = {key: os.environ[key] for key in TAG_ENV_KEEP if key in os.environ}
                env["PYTHONDONTWRITEBYTECODE"] = "1"
                if not env.get("VERSFORMS_FONT_PYTHON") and _python_has_font_deps(python):
                    env["VERSFORMS_FONT_PYTHON"] = python

                build_subdir = _pick_build_subdir(wt)
                if build_subdir is None:
                    errors.append("build output directory is ignored by git; public_guard would skip it")
                else:
                    out_dir = wt / build_subdir
                    try:
                        build_proc = subprocess.run(
                            [python, str(builder), str(out_dir)],
                            cwd=wt,
                            env=env,
                            capture_output=True,
                            text=True,
                            timeout=timeout,
                        )
                    except subprocess.TimeoutExpired:
                        errors.append(f"tools/build_public.py timed out after {timeout}s")
                    except OSError as exc:
                        errors.append(f"tools/build_public.py could not run: {exc}")
                    else:
                        if build_proc.returncode != 0:
                            errors.append(f"tools/build_public.py exited {build_proc.returncode}")
                            combined = "\n".join(p for p in (build_proc.stderr, build_proc.stdout) if p)
                            errors.extend(_sanitize_lines(combined, wt, limit=3))
                        else:
                            build_ok = True
                            file_count, total_bytes, digest = digest_directory(out_dir)
                            non_empty_ok, empty_err = check_non_empty(
                                out_dir, release_pieces, file_count, total_bytes
                            )
                            if not non_empty_ok and empty_err:
                                errors.append(empty_err)

                            if not guard_tool.is_file():
                                errors.append("tools/public_guard.py not present at tag")
                            else:
                                try:
                                    guard_proc = subprocess.run(
                                        [python, str(guard_tool), "--root", str(wt), "--base", "HEAD"],
                                        cwd=wt,
                                        env=env,
                                        capture_output=True,
                                        text=True,
                                        timeout=timeout,
                                    )
                                except subprocess.TimeoutExpired:
                                    errors.append(f"tools/public_guard.py timed out after {timeout}s")
                                except OSError as exc:
                                    errors.append(f"tools/public_guard.py could not run: {exc}")
                                else:
                                    if guard_proc.returncode == 0:
                                        guard_ok = True
                                    else:
                                        errors.append(f"tools/public_guard.py exited {guard_proc.returncode}")
                                        combined = "\n".join(
                                            p for p in (guard_proc.stdout, guard_proc.stderr) if p
                                        )
                                        errors.extend(_sanitize_lines(combined, wt, limit=5))
        finally:
            remove_worktree(root, wt)

    ok = not errors and build_ok and non_empty_ok and guard_ok
    return {
        "tag": tag,
        "commit": commit[:12],
        "ok": ok,
        "release_pieces": release_pieces,
        "build_ok": build_ok,
        "non_empty_ok": non_empty_ok,
        "guard_ok": guard_ok,
        "file_count": file_count,
        "total_bytes": total_bytes,
        "digest": digest,
        "errors": errors,
    }


def drill(
    root: Path, *, last: int | None = None, python: str = sys.executable, timeout: int = 300
) -> dict:
    """Run the rollback drill sequentially across `v*` release tags in `root`."""
    tags = list_release_tags(root, last=last)
    results = [drill_tag(root, tag, python=python, timeout=timeout) for tag in tags]
    passed = sum(1 for item in results if item["ok"])
    failed = len(results) - passed
    return {
        "tags": results,
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "ok": bool(results) and failed == 0,
    }


def render_text(report: dict) -> str:
    """Render a human-readable summary with no local filesystem paths."""
    lines: list[str] = []
    if report["total"] == 0:
        lines.append("rollback drill: 0 tags matched v*")
        return "\n".join(lines) + "\n"
    for item in report["tags"]:
        status = "PASS" if item["ok"] else "FAIL"
        digest = item["digest"] or "-"
        commit = item["commit"] or "-"
        lines.append(
            f"{item['tag']} ({commit}) {status}  "
            f"pieces={item['release_pieces']} files={item['file_count']} "
            f"bytes={item['total_bytes']} sha256={digest}"
        )
        for err in item["errors"]:
            lines.append(f"  {err}")
    lines.append(f"rollback drill: {report['passed']}/{report['total']} tag(s) passed")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = _Parser(description=__doc__.splitlines()[0])
    ap.add_argument("--last", type=int, default=None, help="check only the last N release tags (default: all)")
    ap.add_argument("--root", type=Path, default=ROOT, help="git repository root (default: this repository)")
    ap.add_argument("--python", default=sys.executable, help="python interpreter for tag tools")
    ap.add_argument("--timeout", type=int, default=300, help="per-step timeout in seconds (default: 300)")
    ap.add_argument("--json", action="store_true", help="print machine-readable JSON output")
    args = ap.parse_args(argv)
    if args.last is not None and args.last < 1:
        print("rollback_drill.py: error: --last must be >= 1", file=sys.stderr)
        return EXIT_USAGE
    if args.timeout < 1:
        print("rollback_drill.py: error: --timeout must be >= 1", file=sys.stderr)
        return EXIT_USAGE
    try:
        report = drill(args.root, last=args.last, python=args.python, timeout=args.timeout)
    except DrillError as exc:
        print(f"ERROR  {exc}", file=sys.stderr)
        return EXIT_ERROR
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        sys.stdout.write(render_text(report))
    return EXIT_OK if report["ok"] else EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
