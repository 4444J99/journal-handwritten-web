"""The flaky-test ledger workflow is scheduled, narrow, and secret-free (#697)."""
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github/workflows/flake-ledger.yml"


class FlakeLedgerWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = WORKFLOW.read_text(encoding="utf-8")
        cls.workflow = yaml.load(cls.text, Loader=yaml.BaseLoader)

    def test_is_scheduled_with_exactly_one_job(self):
        self.assertTrue(self.workflow["on"]["schedule"][0]["cron"])
        self.assertEqual(["ledger"], list(self.workflow["jobs"]))

    def test_permissions_are_read_only_except_issues(self):
        self.assertEqual({"contents": "read", "actions": "read", "issues": "write"},
                         self.workflow["permissions"])
        self.assertNotIn("permissions", self.workflow["jobs"]["ledger"])

    def test_uses_github_token_not_secrets_and_never_reruns(self):
        self.assertIn("github.token", self.text)
        self.assertNotIn("secrets.", self.text)
        self.assertNotIn("rerun", self.text.lower())
        run = "\n".join(step.get("run", "") for step in self.workflow["jobs"]["ledger"]["steps"])
        self.assertIn("tools/flake_ledger.py", run)


if __name__ == "__main__":
    unittest.main()
