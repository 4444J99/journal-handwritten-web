"""Scheduled queue-runway alert: LOW, OK and cannot-assess fixtures (#623)."""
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
                "private": "must not reach the issue"}

    def test_low_fixture(self):
        state, body = alert.issue(self.report(True))
        self.assertEqual(state, "LOW")
        self.assertIn("vf-0005 — diary3 — held: flagged page held", body)
        self.assertNotIn("private", body)

    def test_ok_fixture(self):
        state, body = alert.issue(self.report(False))
        self.assertEqual(state, "OK")
        self.assertIn("Ready pages: 12", body)

    def test_cannot_assess_fixture(self):
        state, body = alert.issue({"status": "cannot-assess", "reason": "committed export unavailable"})
        self.assertEqual(state, "CANNOT_ASSESS")
        self.assertEqual(body, "Status: cannot assess\n\nReason: committed runway inputs are unavailable or invalid.\n")


class Workflow(unittest.TestCase):
    def test_schedule_permissions_pins_and_issue_lifecycle(self):
        text = (ROOT / ".github/workflows/queue-runway.yml").read_text(encoding="utf-8")
        doc = yaml.load(text, Loader=yaml.BaseLoader)
        self.assertIn("schedule", doc["on"])
        self.assertEqual(doc["permissions"], {"contents": "read", "issues": "write"})
        self.assertIn("actions/checkout@v7", text)
        self.assertIn("actions/setup-python@v7", text)
        self.assertIn("--json", text)
        self.assertIn('title="Posting runway low"', text)
        self.assertIn('-f state=closed', text)
        self.assertIn("cannot-assess", text)


if __name__ == "__main__":
    unittest.main()
