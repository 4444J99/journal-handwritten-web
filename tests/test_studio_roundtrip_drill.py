"""tools/studio_roundtrip_drill.py (#737): Access gate + Studio backup/restore offline drill.

Synthetic fixtures only. Offline.
    python3 -m unittest tests.test_studio_roundtrip_drill -v
"""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "studio-cf"))

import backup as bk  # noqa: E402
import studio_roundtrip_drill as drill  # noqa: E402


class StudioRoundtripDrillTests(unittest.TestCase):
    def test_passing_drill(self):
        report = drill.drill()
        self.assertEqual(report["failures"], [])
        self.assertTrue(report["ok"])
        self.assertTrue(report["auth"]["ok"])
        names = [c["name"] for c in report["auth"]["cases"]]
        self.assertIn("middleware-unauthenticated", names)
        self.assertIn("middleware-mismatched-email", names)
        self.assertIn("middleware-authorized", names)
        self.assertTrue(report["backup"]["documents_byte_identical"])
        self.assertTrue(report["backup"]["sql_byte_identical"])
        self.assertTrue(report["backup"]["reexport_byte_identical"])
        self.assertTrue(report["backup"]["tampered_refused"])
        for coll in ("reviews", "decisions", "release", "versions"):
            self.assertGreater(report["backup"]["counts"][coll], 0, coll)

    def test_auth_failure_is_detected(self):
        bad = {
            "ok": False,
            "cases": [
                {"name": "middleware-authorized", "status": 403, "expected": 200, "pass": False},
            ],
        }
        found = drill.auth_failures(bad)
        self.assertTrue(any("middleware-authorized" in f for f in found))

    def test_restore_parity_failure_is_detected(self):
        stage = {
            "counts": {"reviews": 1, "decisions": 1, "release": 1, "versions": 1},
            "tampered_refused": True,
            "documents_byte_identical": False,
            "sql_byte_identical": True,
            "reexport_byte_identical": True,
        }
        found = drill.backup_failures(stage)
        self.assertTrue(any("documents differ" in f for f in found))

    def test_tampered_backup_is_refused_inside_roundtrip(self):
        work = Path(tempfile.mkdtemp(prefix="studio-roundtrip-unit-"))
        try:
            stage = drill.backup_roundtrip(work)
            self.assertTrue(stage["tampered_refused"])
            # Direct confirmation: a forged checksum file never restores.
            backup_file = work / "backups" / bk.file_name(drill.DATE)
            forged = json.loads(backup_file.read_text(encoding="utf-8"))
            first = next(iter(forged["documents"]["reviews"]))
            forged["documents"]["reviews"][first] = dict(forged["documents"]["reviews"][first])
            forged["documents"]["reviews"][first]["status"] = "corrected"
            path = work / "forged.json"
            path.write_text(json.dumps(forged, indent=2) + "\n", encoding="utf-8")
            out = work / "nope"
            self.assertEqual(bk.main(["restore", str(path), "--out", str(out)]), 1)
            self.assertFalse(out.exists())
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def test_fixture_documents_are_neutral(self):
        blob = json.dumps(drill.fixture_documents())
        for banned in ("The walls", "poem", "ETCETER4", "etceter4"):
            self.assertNotIn(banned, blob)

    def test_main_json_is_deterministic_and_exits_zero(self):
        runs = []
        for _ in range(2):
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(drill.main(["--json"]), 0)
            runs.append(buf.getvalue())
        self.assertEqual(runs[0], runs[1])
        payload = json.loads(runs[0])
        self.assertTrue(payload["ok"])
        self.assertNotIn("/tmp", runs[0])
        self.assertNotIn("var/folders", runs[0])

    def test_main_reports_auth_failure(self):
        bad = {
            "ok": False,
            "cases": [{"name": "middleware-authorized", "status": 403, "expected": 200, "pass": False}],
        }
        with mock.patch.object(drill, "run_auth_probe", return_value=bad):
            with mock.patch.object(drill, "backup_roundtrip", return_value={
                "counts": {c: 1 for c in ("reviews", "decisions", "release", "versions")},
                "tampered_refused": True,
                "documents_byte_identical": True,
                "sql_byte_identical": True,
                "reexport_byte_identical": True,
                "identity": {"studio": "x", "database": "y"},
            }):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    code = drill.main(["--json"])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(buf.getvalue())["ok"])

    def test_auth_probe_script_is_named(self):
        self.assertTrue(drill.AUTH_PROBE.is_file())
        self.assertEqual(drill.AUTH_PROBE.name, "studio_roundtrip_auth_probe.mjs")

    def test_auth_probe_runs_offline(self):
        proc = subprocess.run(
            ["node", str(drill.AUTH_PROBE)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])


class FallbackTomlParserTests(unittest.TestCase):
    def _identity(self, text, env=None):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "wrangler.toml"
            f.write_text(text, encoding="utf-8")
            with mock.patch.dict(sys.modules, {"tomllib": None}):
                return bk.studio_identity(env, toml_path=f)

    def test_key_order_independent(self):
        got = self._identity('name = "s"\n[[d1_databases]]\ndatabase_id = "i"\ndatabase_name = "n"\nbinding = "DB"\n')
        self.assertEqual(got, {"studio": "s", "database": "n", "databaseId": "i"})

    def test_does_not_cross_into_other_tables(self):
        text = ('name = "s"\n[[d1_databases]]\nbinding = "OTHER"\ndatabase_name = "a"\n'
                '[vars]\nbinding = "DB"\ndatabase_name = "n"\ndatabase_id = "i"\n')
        with self.assertRaises(bk.BackupError):
            self._identity(text)


if __name__ == "__main__":
    unittest.main()
