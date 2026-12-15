"""Scheduled queue-runway alert command path and workflow contract (#623)."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import queue_runway_alert as alert  # noqa: E402


class AlertFixtures(unittest.TestCase):
    def report(self, low):
        return {"ready": 4 if low else 12, "days": {"1": 4, "2": 2, "3": 2},
                "per_day": 2, "warn_days": 5, "low": low,
                "blocked": [{"id": "vf-0005", "page": "diary3", "kind": "held",
                             "reason": "flagged page held"}],
                "private": "SENTINEL-MUST-NOT-REACH-THE-ISSUE"}

    def test_low_fixture(self):
        state, body = alert.issue(self.report(True))
        self.assertEqual(state, "LOW")
        self.assertIn("vf-0005 — diary3 — held: flagged page held", body)
        self.assertNotIn("SENTINEL-MUST-NOT-REACH-THE-ISSUE", body)

    def test_ok_fixture(self):
        state, body = alert.issue(self.report(False))
        self.assertEqual(state, "OK")
        self.assertIn("Ready pages: 12", body)

    def test_cannot_assess_fixture(self):
        state, body = alert.issue({"status": "cannot-assess", "reason": "committed export unavailable"})
        self.assertEqual(state, "CANNOT_ASSESS")
        self.assertEqual(body, "Status: cannot assess\n\nReason: committed runway inputs are unavailable or invalid.\n")


class Workflow(unittest.TestCase):
    def setUp(self):
        self.path = ROOT / ".github/workflows/queue-runway.yml"
        self.text = self.path.read_text(encoding="utf-8")
        self.doc = yaml.load(self.text, Loader=yaml.BaseLoader)

    def assess_like_workflow(self, db, warn_days):
        """Run the assessment and apply the workflow's exit-code mapping before formatting."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            report = tmp / "runway.json"
            body = tmp / "body.md"
            output = tmp / "output"
            command = [sys.executable, str(ROOT / "tools/queue_runway.py"), "--db", str(db),
                       "--per-day", "2", "--warn-days", str(warn_days), "--today", "2026-12-01", "--json"]
            assessed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            if assessed.returncode in (0, 3):
                report.write_text(assessed.stdout, encoding="utf-8")
            else:
                report.write_text(json.dumps({"status": "cannot-assess",
                                              "reason": "assessment failed"}), encoding="utf-8")
            formatted = subprocess.run(
                [sys.executable, str(ROOT / "tools/queue_runway_alert.py"), str(report),
                 "--github-output", str(output), "--body", str(body)],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(formatted.returncode, 0, formatted.stderr)
            return assessed.returncode, output.read_text(encoding="utf-8"), body.read_text(encoding="utf-8")

    def test_low_and_missing_export_follow_the_workflow_command_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "studio-db-delta-2099-01-01"
            shutil.copytree(ROOT / "exports/studio-db-delta-2026-11-14", db)
            code, output, body = self.assess_like_workflow(db, 100000)
        self.assertEqual(code, 3)
        self.assertEqual(output, "state=LOW\n")
        self.assertIn("Status: LOW", body)

        code, output, body = self.assess_like_workflow(ROOT / "no-such-export", 5)
        self.assertEqual(code, 64)
        self.assertEqual(output, "state=CANNOT_ASSESS\n")
        self.assertEqual(body, "Status: cannot assess\n\nReason: committed runway inputs are unavailable or invalid.\n")

    def test_schedule_dependencies_concurrency_and_issue_lifecycle(self):
        self.assertIn("schedule", self.doc["on"])
        self.assertEqual(self.doc["permissions"], {"contents": "read", "issues": "write"})
        self.assertEqual(self.doc["concurrency"], {"group": "queue-runway-issue", "cancel-in-progress": "false"})
        self.assertIn("actions/checkout@v7", self.text)
        self.assertIn("actions/setup-python@v7", self.text)
        self.assertLess(self.text.index('pip install "Pillow>=13.0.0"'),
                        self.text.index("Assess the committed queue state"))
        self.assertIn("--json", self.text)
        self.assertIn('title="Posting runway low"', self.text)
        self.assertIn('-f state=closed', self.text)
        self.assertIn("cannot-assess", self.text)
        self.assertIn('elif [ "$STATE" = LOW ]; then', self.text)
        self.assertNotRegex(self.text, r'(?m)^\s*else\n\s*gh api -X POST .*issues')

    def test_export_pin_is_the_newest_committed_runway_export(self):
        candidates = [
            path for path in (ROOT / "exports").iterdir()
            if path.is_dir() and re.fullmatch(r"studio-db-(?:delta-)?\d{4}-\d{2}-\d{2}", path.name)
        ]
        self.assertTrue(candidates)
        newest = max(candidates, key=lambda path: re.search(r"\d{4}-\d{2}-\d{2}$", path.name).group())
        pins = re.findall(r"--db (exports/studio-db-(?:delta-)?\d{4}-\d{2}-\d{2})", self.text)
        self.assertEqual(pins, [str(newest.relative_to(ROOT))])


if __name__ == "__main__":
    unittest.main()
