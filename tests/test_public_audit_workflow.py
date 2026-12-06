import pathlib
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "public-audit.yml"


class PublicAuditWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = WORKFLOW.read_text(encoding="utf-8")
        cls.workflow = yaml.load(cls.source, Loader=yaml.BaseLoader)
        cls.job = cls.workflow["jobs"]["public-audit"]
        cls.steps = cls.job["steps"]

    def step(self, name):
        return next(s for s in self.steps if s.get("name") == name)

    def test_daily_and_manual_triggers(self):
        t = self.workflow["on"]
        self.assertEqual(set(t), {"schedule", "workflow_dispatch"})
        self.assertRegex(t["schedule"][0]["cron"], r"^\d+ \d+ \* \* \*$")

    def test_permissions_minimal_and_serialized(self):
        self.assertEqual(self.workflow["permissions"], {"contents": "read", "issues": "write"})
        self.assertNotIn("permissions", self.job)
        self.assertEqual(self.job["concurrency"], {"group": "public-audit", "cancel-in-progress": "false"})

    def test_actions_are_pinned_to_versions(self):
        for s in self.steps:
            if "uses" in s:
                self.assertRegex(s["uses"], r"@v\d+$")

    def test_audit_runs_against_live_url_with_json_and_retries_once(self):
        run = self.step("Audit the live site")["run"]
        self.assertIn('tools/public_audit.py --db "$RUNNER_TEMP/export" --url "$PUBLIC_SITE_URL"', run)
        self.assertIn("--json report.json", run)
        self.assertIn('if [ "$status" -eq 3 ]', run)
        self.assertEqual(run.count("sleep 600"), 1)
        self.assertEqual(run.count("rm -f report.json"), 2)

    def test_export_failure_is_reported_as_checker_error(self):
        run = self.step("Audit the live site")["run"]
        self.assertIn("status=3", run)

    def test_missing_secrets_skip_without_failing(self):
        self.assertIn("::notice::Public audit skipped", self.step("Check that the Cloudflare secrets are present")["run"])
        for s in self.steps[1:]:
            self.assertIn("steps.secrets.outputs.present == 'true'", s["if"] if "if" in s else "")

    def test_export_is_never_uploaded(self):
        upload = self.step("Upload the audit report")
        self.assertEqual(upload["with"]["path"].split(), ["report.json", "audit.txt"])
        self.assertNotIn("RUNNER_TEMP", upload["with"]["path"])

    def test_issue_helper_and_final_status(self):
        run = self.step("Open, update or close the issue")["run"]
        self.assertIn("tools/public_audit_issue.py --report report.json", run)
        self.assertIn("!cancelled()", self.step("Open, update or close the issue")["if"])
        self.assertIn('exit "${AUDIT_STATUS:-3}"', self.step("Return the audit result")["run"])

    def test_documented(self):
        doc = (ROOT / "docs" / "public-audit-schedule.md").read_text(encoding="utf-8")
        for needle in ("public-audit.yml", "Public audit findings", "--dry-run", "public_audit_issue.py"):
            self.assertIn(needle, doc)


if __name__ == "__main__":
    unittest.main()
