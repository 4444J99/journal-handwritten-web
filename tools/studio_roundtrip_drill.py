#!/usr/bin/env python3
"""Offline Studio Access + D1 backup/restore round-trip drill (#737).

    python3 tools/studio_roundtrip_drill.py [--json]

Verifies the private Studio security and backup chain together, using only temporary
directories and synthetic fixture documents (no network Cloudflare calls, no poem text):

  1. Access gate: runs tools/studio_roundtrip_auth_probe.mjs against
     studio-cf/lib/auth.js and studio-cf/functions/_middleware.js for unauthenticated,
     mismatched-email and authorized Cloudflare Access identity headers.
  2. D1 backup round-trip: writes a synthetic per-document export covering the Studio
     collections (reviews, decisions, release, versions, plus the remaining empty-or-
     fixture collections), exports via studio-cf/backup.py, checks integrity, refuses a
     tampered checksum, restores via backup.py restore --out, and asserts byte-for-byte
     identity of every document file and of the generated restore SQL.

Exit 0 on a full pass; 1 when a stage fails; 2 when the drill cannot run. --json prints
one deterministic structured summary (no temp paths).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STUDIO_CF = ROOT / "studio-cf"
AUTH_PROBE = ROOT / "tools" / "studio_roundtrip_auth_probe.mjs"
DATE = "2026-12-08"
EXIT_OK, EXIT_FAIL, EXIT_ERROR = 0, 1, 2

sys.path.insert(0, str(STUDIO_CF))
import backup as bk  # noqa: E402
import export_db as ed  # noqa: E402
import import_export as ie  # noqa: E402


class DrillError(Exception):
    """The drill cannot run."""


def revision(family: str, rev_id: str, record_id: str, parents: list, body: dict) -> dict:
    return {
        "schemaVersion": 1,
        "family": family,
        "revisionId": rev_id,
        "recordId": record_id,
        "parents": parents,
        **body,
    }


def fixture_documents() -> dict:
    """Neutral synthetic Studio documents. No poem text."""
    docs = {c: {} for c in ie.COLLECTIONS}
    docs["reviews"]["fixture-r1"] = {
        "at": "2026-12-01T12:00:00.000Z",
        "original": "fixture-placeholder-line",
        "status": "ok",
    }
    docs["decisions"]["fixture-d1"] = {
        "at": "2026-12-01T12:00:00.000Z",
        "choice": "fixture-choice",
        "note": "synthetic drill metadata only",
    }
    docs["versions"]["fixture-v1"] = {
        "pieceId": "fixture-piece",
        "assetId": "0" * 32,
        "assetUrl": "/_blob/" + ("0" * 32),
        "note": "",
        "at": "2026-12-01T12:00:00.000Z",
        "status": "new",
    }
    docs["release"]["fixture-piece"] = {
        "pool": "fixture",
        "order": 0,
        "at": "2026-12-01T12:00:00.000Z",
        "exposures": [],
    }
    docs["batches"]["fixture-batch"] = {
        "ids": ["fixture-piece"],
        "state": "draft",
        "at": "2026-12-01T12:00:00.000Z",
    }
    docs["rconfig"]["main"] = {"perDay": 1, "order": "fixture"}
    docs["notes"]["fixture-n.r1"] = revision(
        "note", "fixture-n.r1", "fixture-n.1", [],
        {"at": "2026-12-01T12:00:00.000Z", "text": "synthetic note placeholder"},
    )
    docs["contributions"]["fixture-c.r1"] = revision(
        "contribution", "fixture-c.r1", "fixture-c.1", [],
        {"at": "2026-12-01T12:00:00.000Z", "kind": "fixture", "lang": "und"},
    )
    docs["artifacts"]["fixture-a.r1"] = revision(
        "artifact", "fixture-a.r1", "fixture-a.1", [],
        {"at": "2026-12-01T12:00:00.000Z", "asset": "0" * 64, "role": "preview"},
    )
    docs["publish"]["fixture-pub.1"] = {
        "piece": "fixture-piece",
        "at": "2026-12-01T12:00:00.000Z",
        "nested": {"a": [1, True, None]},
    }
    docs["parts"]["h.fixture-part"] = {"head": "r.fixture-part"}
    docs["parts"]["r.fixture-part"] = {"text": "fixture-part-body"}
    docs["composites"]["h.fixture-comp"] = {"head": "r.fixture-comp"}
    docs["composites"]["r.fixture-comp"] = {"parts": ["h.fixture-part"]}
    return docs


def write_export(root: Path, docs: dict) -> None:
    for collection, items in docs.items():
        if not items:
            continue
        folder = root / collection
        folder.mkdir(parents=True, exist_ok=True)
        for doc_id, data in items.items():
            (folder / f"{doc_id}.json").write_bytes(ed.render(data).encode("utf-8"))


def tree_bytes(root: Path) -> dict[str, bytes]:
    root = Path(root)
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def run_backup(argv: list[str]) -> int:
    """Call backup.main with its chatter swallowed so --json stays clean."""
    sink = io.StringIO()
    with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        return bk.main(argv)


def run_auth_probe() -> dict:
    if not AUTH_PROBE.is_file():
        raise DrillError(f"missing auth probe: {AUTH_PROBE.name}")
    try:
        proc = subprocess.run(
            ["node", str(AUTH_PROBE)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except FileNotFoundError as exc:
        raise DrillError("node is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise DrillError("auth probe timed out") from exc
    if proc.returncode not in (0, 1):
        detail = (proc.stderr or proc.stdout or "").strip() or f"exit {proc.returncode}"
        raise DrillError(f"auth probe could not run: {detail}")
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise DrillError(f"auth probe did not print JSON: {exc}") from exc
    if not isinstance(report, dict) or "ok" not in report or "cases" not in report:
        raise DrillError("auth probe JSON is missing ok/cases")
    return report


def auth_failures(report: dict) -> list[str]:
    bad = []
    if not report.get("ok"):
        bad.append("auth: probe reported failure")
    for case in report.get("cases") or []:
        if not case.get("pass"):
            bad.append(
                f"auth: {case.get('name')}: got {case.get('status')}, "
                f"expected {case.get('expected')}"
            )
    return bad


def backup_roundtrip(work: Path) -> dict:
    """Export -> check -> refuse tamper -> restore; return a structured stage report."""
    work.mkdir(parents=True, exist_ok=True)
    src = work / "export"
    backups = work / "backups"
    restored = work / "restored"
    sql_path = work / "restore.sql"
    src.mkdir(parents=True, exist_ok=True)
    backups.mkdir(parents=True, exist_ok=True)
    docs = fixture_documents()
    write_export(src, docs)

    identity = bk.studio_identity()
    code = run_backup(["export", "--dir", str(src), "--out-dir", str(backups), "--date", DATE])
    if code != 0:
        raise DrillError("backup export failed")
    backup_file = backups / bk.file_name(DATE)
    if not backup_file.is_file():
        raise DrillError("backup export wrote no file")

    check_code = run_backup(["restore", str(backup_file), "--check"])
    if check_code != 0:
        raise DrillError("backup --check failed on a fresh export")

    payload = json.loads(backup_file.read_text(encoding="utf-8"))
    for coll in ("reviews", "decisions", "release", "versions"):
        if not payload["documents"].get(coll):
            raise DrillError(f"backup is missing fixture collection {coll}")

    # Tamper: change a document body but leave the recorded checksum.
    tampered = work / "tampered.json"
    damaged = json.loads(backup_file.read_text(encoding="utf-8"))
    first = next(iter(damaged["documents"]["reviews"]))
    damaged["documents"]["reviews"][first] = dict(damaged["documents"]["reviews"][first])
    damaged["documents"]["reviews"][first]["status"] = "corrected"
    tampered.write_text(json.dumps(damaged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    refuse = run_backup(["restore", str(tampered), "--out", str(work / "should-not-exist")])
    if refuse == 0 or (work / "should-not-exist").exists():
        raise DrillError("tampered checksum was accepted")

    restore_code = run_backup([
        "restore", str(backup_file),
        "--out", str(restored),
        "--sql-out", str(sql_path),
        "--now", "2026-12-08T00:00:00Z",
    ])
    if restore_code != 0:
        raise DrillError("backup restore failed")

    original = {k: v for k, v in tree_bytes(src).items()}
    got = {k: v for k, v in tree_bytes(restored).items() if k != "README.md"}
    docs_match = got == original

    scanned, rejects = ie.scan(restored)
    if rejects:
        raise DrillError(f"restored export has rejects: {rejects[:3]}")
    expected_sql = bk.restore_sql(bk.ordered(scanned), "2026-12-08T00:00:00Z")
    sql_match = sql_path.read_text(encoding="ascii") == expected_sql

    # Second export of the restore must match the first backup bytes.
    again = work / "again.json"
    again_code = run_backup(["export", "--dir", str(restored), "--out", str(again), "--date", DATE])
    reexport_match = again_code == 0 and again.read_bytes() == backup_file.read_bytes()

    return {
        "identity": {
            "studio": identity["studio"],
            "database": identity["database"],
        },
        "counts": {c: len(docs[c]) for c in ie.COLLECTIONS},
        "backup_sha256_prefix": hashlib.sha256(backup_file.read_bytes()).hexdigest()[:16],
        "tampered_refused": True,
        "documents_byte_identical": docs_match,
        "sql_byte_identical": sql_match,
        "reexport_byte_identical": reexport_match,
    }


def backup_failures(stage: dict) -> list[str]:
    bad = []
    if not stage.get("tampered_refused"):
        bad.append("backup: tampered checksum was not refused")
    if not stage.get("documents_byte_identical"):
        bad.append("backup: restored documents differ from the source export")
    if not stage.get("sql_byte_identical"):
        bad.append("backup: restore SQL differs from import_export output")
    if not stage.get("reexport_byte_identical"):
        bad.append("backup: re-export of the restore differs from the original backup")
    for coll in ("reviews", "decisions", "release", "versions"):
        if not stage.get("counts", {}).get(coll):
            bad.append(f"backup: fixture collection {coll} is empty")
    return bad


def drill(work: Path | None = None) -> dict:
    """Run both stages. Caller owns `work` when provided."""
    own = work is None
    if own:
        work = Path(tempfile.mkdtemp(prefix="jhw-studio-roundtrip-"))
    report: dict = {"auth": {}, "backup": {}, "failures": [], "ok": False}
    try:
        report["auth"] = run_auth_probe()
        report["backup"] = backup_roundtrip(Path(work) / "backup")
        report["failures"] = auth_failures(report["auth"]) + backup_failures(report["backup"])
        report["ok"] = not report["failures"]
        return report
    finally:
        if own:
            shutil.rmtree(work, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="print the structured pass/fail summary")
    args = ap.parse_args(argv)
    try:
        report = drill()
    except DrillError as exc:
        print(f"studio-roundtrip-drill: could not run: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        print(f"studio-roundtrip-drill: could not run: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.json:
        # Deterministic: drop volatile prefixes that still encode content.
        stable = {
            "ok": report["ok"],
            "failures": report["failures"],
            "auth": {
                "ok": report["auth"].get("ok"),
                "cases": [
                    {
                        "name": c.get("name"),
                        "status": c.get("status"),
                        "expected": c.get("expected"),
                        "pass": c.get("pass"),
                    }
                    for c in report["auth"].get("cases") or []
                ],
            },
            "backup": {
                "counts": report["backup"].get("counts"),
                "tampered_refused": report["backup"].get("tampered_refused"),
                "documents_byte_identical": report["backup"].get("documents_byte_identical"),
                "sql_byte_identical": report["backup"].get("sql_byte_identical"),
                "reexport_byte_identical": report["backup"].get("reexport_byte_identical"),
                "identity": report["backup"].get("identity"),
            },
        }
        print(json.dumps(stable, indent=2, sort_keys=True))
    else:
        auth_ok = "ok" if report["auth"].get("ok") else "FAIL"
        print(f"studio-roundtrip-drill: auth {auth_ok} ({len(report['auth'].get('cases') or [])} cases)")
        b = report["backup"]
        print(
            "studio-roundtrip-drill: backup "
            + ("ok" if not backup_failures(b) else "FAIL")
            + f" (docs={sum(b.get('counts', {}).values())})"
        )
        for item in report["failures"]:
            print("STUDIO-ROUNDTRIP " + item)
        print("studio-roundtrip-drill: " + ("ok" if report["ok"] else f"FAIL ({len(report['failures'])})"))
    return EXIT_OK if report["ok"] else EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
