import pathlib
import unittest

import yaml


ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "live-check.yml"


class LiveCheckWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = WORKFLOW.read_text(encoding="utf-8")
        cls.workflow = yaml.load(cls.source, Loader=yaml.BaseLoader)

    def test_daily_and_manual_triggers(self):
        triggers = self.workflow["on"]
        self.assertEqual(set(triggers), {"schedule", "workflow_dispatch"})
        self.assertRegex(triggers["schedule"][0]["cron"], r"^\d+ \d+ \* \* \*$")

    def test_permissions_are_minimal(self):
        self.assertEqual(self.workflow["permissions"], {"contents": "read", "issues": "write"})

    def test_check_retry_report_and_issue_steps_are_present(self):
        steps = self.workflow["jobs"]["live-check"]["steps"]
        joined = "\n".join(step.get("run", "") + step.get("uses", "") + step.get("with", {}).get("script", "") for step in steps)
        self.assertIn("playwright@1.57.0 install --with-deps chromium", joined)
        self.assertIn('node tools/live_check.mjs --url "$PUBLIC_SITE_URL" --json-out report.json', joined)
        self.assertIn('if [ "$status" -eq 2 ]', joined)
        self.assertIn("sleep 600", joined)
        self.assertIn("actions/upload-artifact@v4", joined)
        self.assertIn("Live check failing", joined)
        self.assertIn("issues.createComment", joined)
        self.assertIn("issues.create", joined)

    def test_no_secret_is_referenced_or_echoed(self):
        folded = self.source.casefold()
        self.assertNotIn("secrets.", folded)
        self.assertNotRegex(folded, r"echo[^\n]*(token|secret|password)")


if __name__ == "__main__":
    unittest.main()
