#!/usr/bin/env python3
"""Restore and verify a private archive bundle in a clean directory (#695).

    python3 tools/restore_drill.py
    python3 tools/restore_drill.py --bundle PATH

Without --bundle, the tool runs archive_bundle.py to make a fresh bundle in a temporary
directory.  In both modes it copies that bundle into a second, initially empty directory,
then follows the steps recorded in the bundle README.  --bundle reads but never writes PATH.
Exit status: 0 restored and verified; 1 the bundle failed verification; 2 bad input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
STEPS = (
    "Copy the bundle into a new empty directory; do not restore in place.",
    "Verify every file against MANIFEST.sha256.",
    "Load journal.json and resolve every page-to-scan reference.",
    "Verify every referenced scan exists and matches its journal.json SHA-256.",
)
HEADING = "Restore steps (tools/restore_drill.py performs these in this order):"


class RestoreError(Exception):
    """A bundle cannot be restored or does not meet its contract."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def documented_steps(readme: str) -> tuple[str, ...]:
    lines = readme.splitlines()
    try:
        start = lines.index(HEADING) + 1
    except ValueError as exc:
        raise RestoreError("README.txt does not contain the restore-steps heading") from exc
    found = []
    for number, line in enumerate(lines[start:], 1):
        prefix = f"{number}. "
        if not line.startswith(prefix):
            break
        found.append(line[len(prefix):])
    return tuple(found)


def _safe_file(restored: Path, rel: object, label: str) -> Path:
    if not isinstance(rel, str) or not rel:
        raise RestoreError(f"{label}: missing file path")
    pure = PurePosixPath(rel)
    if pure.is_absolute() or ".." in pure.parts or pure.as_posix() != rel:
        raise RestoreError(f"{label}: unsafe file path {rel!r}")
    path = restored.joinpath(*pure.parts)
    if not path.is_file():
        raise RestoreError(f"{label}: referenced scan is missing: {rel}")
    return path


def verify_restored(restored: Path) -> dict[str, int]:
    """Verify checksums, README contract, JSON and all scan references."""
    try:
        readme = (restored / "README.txt").read_text(encoding="utf-8")
    except OSError as exc:
        raise RestoreError(f"README.txt: {exc}") from exc
    if documented_steps(readme) != STEPS:
        raise RestoreError("README.txt restore steps differ from the drill")

    manifest = restored / "MANIFEST.sha256"
    try:
        rows = manifest.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise RestoreError(f"MANIFEST.sha256: {exc}") from exc
    recorded: dict[str, str] = {}
    for number, row in enumerate(rows, 1):
        digest, sep, rel = row.partition("  ")
        if not sep or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise RestoreError(f"MANIFEST.sha256 line {number}: invalid record")
        path = _safe_file(restored, rel, f"MANIFEST.sha256 line {number}")
        if rel in recorded:
            raise RestoreError(f"MANIFEST.sha256: duplicate path: {rel}")
        recorded[rel] = digest
        if sha256_file(path) != digest:
            raise RestoreError(f"checksum mismatch: {rel}")
    actual = {p.relative_to(restored).as_posix() for p in restored.rglob("*")
              if p.is_file() and p != manifest}
    if actual != set(recorded):
        missing = sorted(set(recorded) - actual)
        extra = sorted(actual - set(recorded))
        raise RestoreError(f"manifest file set differs (missing={missing}, extra={extra})")

    try:
        journal = json.loads((restored / "journal.json").read_text(encoding="utf-8"))
        pages = journal["pages"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RestoreError(f"journal.json cannot be loaded: {exc}") from exc
    references: list[tuple[str, str | None]] = []
    try:
        for page in pages:
            for tier, scan in page["images"].items():
                if scan.get("file") is not None:
                    references.append((scan["file"], scan["sha256"]))
            spread = page.get("spread") or {}
            scan = spread.get("image") or {}
            if scan.get("file") is not None:
                references.append((scan["file"], scan.get("sha256")))
    except (KeyError, TypeError) as exc:
        raise RestoreError(f"journal.json page-to-scan map is invalid: {exc}") from exc
    for rel, digest in references:
        path = _safe_file(restored, rel, "journal.json")
        if digest is not None and sha256_file(path) != digest:
            raise RestoreError(f"journal.json scan checksum mismatch: {rel}")
    return {"bytes": sum(p.stat().st_size for p in restored.rglob("*") if p.is_file()),
            "files": sum(1 for p in restored.rglob("*") if p.is_file())}


def restore(bundle: Path, destination: Path) -> dict[str, int]:
    if not bundle.is_dir():
        raise RestoreError(f"bundle is not a directory: {bundle}")
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise RestoreError(f"restore destination is not an empty directory: {destination}")
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copytree(bundle, destination, dirs_exist_ok=True)
    return verify_restored(destination)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, help="verify an existing bundle without writing to it")
    args = parser.parse_args(argv)
    try:
        if args.bundle is not None and not args.bundle.is_dir():
            print(f"restore drill: bad input: --bundle is not a directory: {args.bundle}", file=sys.stderr)
            return 2
        with tempfile.TemporaryDirectory(prefix="archive-restore-drill-") as work:
            work = Path(work)
            bundle = args.bundle.resolve() if args.bundle else work / "bundle"
            if args.bundle is None:
                command = [sys.executable, str(ROOT / "tools/archive_bundle.py"), "build", "--out", str(bundle)]
                result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
                if result.returncode:
                    raise RestoreError(f"archive_bundle.py build failed: {result.stderr.strip() or result.stdout.strip()}")
            counts = restore(bundle, work / "restored")
        print(f"restored {counts['files']} files, {counts['bytes']} bytes")
        return 0
    except RestoreError as exc:
        print(f"restore drill: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
