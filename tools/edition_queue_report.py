#!/usr/bin/env python3
"""Edition readiness for the pages behind the facsimile queue.

Runs `tools/post_poem.py --dry-run` for each piece (or for the pieces that own
the given notebook pages) and writes a plain report: gate and hard-stop lines
only. Poem text is never printed; `post_poem.py` already redacts it.

    python3 tools/edition_queue_report.py --db EXPORT --pieces p001 p002 \\
        --workdir OUTSIDE_REPO/edition-dry --out REPORT.txt
    python3 tools/edition_queue_report.py --db EXPORT --pages diary1 diary2 \\
        --workdir OUTSIDE_REPO/edition-dry --out REPORT.txt

`--python` selects the interpreter that has Pillow (the same one
`tools/ci_local.py` would pick). Default: `<repo>/.venv/bin/python` when it
exists, else the interpreter running this script.

Exit codes: 0 report written (every piece may still be refused by a gate),
64 usage error, 1 a dry-run subprocess crashed.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEEP_PREFIXES = (
    "PASS",
    "FAIL",
    "SKIP",
    "REFUSED",
    "Posting",
    "export",
    "versions",
    "WARNING",
    "WARN",
    "DRY RUN",
    "would write",
    "build:",
)


def default_python() -> str:
    for sub in (("bin", "python"), ("Scripts", "python.exe")):
        cand = ROOT / ".venv" / Path(*sub)
        if cand.is_file():
            return str(cand)
    return sys.executable


def pages_to_pieces(root: Path, pages: list[str]) -> list[str]:
    j = json.loads((root / "site" / "data" / "j.json").read_text(encoding="utf-8"))
    want = set(pages)
    found = []
    seen = set()
    for piece in j["pieces"]:
        used = {pg for v in piece.get("V", []) for pg, _ in v.get("P", [])}
        hit = sorted(used & want)
        if not hit:
            continue
        pid = piece["id"]
        if pid not in seen:
            seen.add(pid)
            found.append(pid)
    missing = want - {pg for piece in j["pieces"] for v in piece.get("V", []) for pg, _ in v.get("P", [])}
    if missing:
        raise SystemExit(f"page id(s) not in site/data/j.json: {', '.join(sorted(missing))}")
    return found


def keep_lines(text: str) -> list[str]:
    out = []
    for ln in text.splitlines():
        if ln.startswith(KEEP_PREFIXES) or ln.startswith("  published") or ln.startswith("  WARNING"):
            out.append(ln)
    return out


def run_one(python: str, pid: str, db: Path, workdir: Path) -> tuple[int, list[str]]:
    workdir.mkdir(parents=True, exist_ok=True)
    cmd = [
        python,
        str(ROOT / "tools" / "post_poem.py"),
        pid,
        "--db",
        str(db),
        "--dry-run",
        "--workdir",
        str(workdir / pid),
    ]
    env = dict(os.environ)
    env.setdefault("TMPDIR", str(workdir / "tmp"))
    Path(env["TMPDIR"]).mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT), env=env)
    combined = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
    return proc.returncode, keep_lines(combined)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", type=Path, required=True, help="Studio export directory")
    ap.add_argument("--pieces", nargs="+", help="piece ids (p001 …)")
    ap.add_argument("--pages", nargs="+", help="notebook page ids; mapped to owning pieces")
    ap.add_argument("--workdir", type=Path, required=True, help="scratch root outside the repository")
    ap.add_argument("--out", type=Path, required=True, help="report path")
    ap.add_argument("--python", default=default_python(), help="interpreter with Pillow")
    a = ap.parse_args(argv)

    if bool(a.pieces) == bool(a.pages):
        print("give exactly one of --pieces or --pages", file=sys.stderr)
        return 64
    # Resolve before the child runs with cwd=ROOT, so relative paths keep the caller's meaning.
    db = a.db.expanduser().resolve()
    workdir = a.workdir.expanduser().resolve()
    out = a.out.expanduser().resolve()
    python = str(Path(a.python).expanduser().resolve()) if a.python != sys.executable else a.python

    pieces = list(a.pieces) if a.pieces else pages_to_pieces(ROOT, list(a.pages))
    if not pieces:
        print("no pieces to report", file=sys.stderr)
        return 64

    lines = [
        f"Edition dry-run report",
        f"export: {db}",
        f"pieces: {', '.join(pieces)}",
        "",
    ]
    crashed = False
    for pid in pieces:
        code, kept = run_one(python, pid, db, workdir)
        lines.append(f"=== {pid} exit={code} ===")
        lines.extend(kept if kept else ["(no gate lines captured)"])
        lines.append("")
        if code not in (0, 2, 3):
            crashed = True

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"wrote {out}", file=sys.stderr)
    return 1 if crashed else 0


if __name__ == "__main__":
    sys.exit(main())
