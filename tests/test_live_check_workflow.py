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
        self.assertNotIn("permissions", self.workflow["jobs"]["live-check"])

    def test_overlapping_runs_are_serialized(self):
        self.assertEqual(
            self.workflow["jobs"]["live-check"]["concurrency"],
            {"group": "live-check", "cancel-in-progress": "false"},
        )

    def test_check_retry_report_and_issue_steps_are_present(self):
        steps = self.workflow["jobs"]["live-check"]["steps"]
        joined = "\n".join(step.get("run", "") + step.get("uses", "") + step.get("with", {}).get("script", "") for step in steps)
        self.assertIn("playwright@1.57.0 install --with-deps chromium", joined)
        self.assertIn('node tools/live_check.mjs --url "$PUBLIC_SITE_URL" --json-out report.json', joined)
        self.assertIn('if [ "$status" -eq 2 ]', joined)
        self.assertIn("sleep 600", joined)
        self.assertRegex(joined, r"actions/upload-artifact@v\d+\b")
        self.assertIn("Live check failing", joined)
        self.assertIn("github.rest.issues.createComment(", joined)
        self.assertIn("github.rest.issues.create(", joined)

    def test_chromium_sandbox_can_start_as_the_runner_user(self):
        # live_check.mjs adds --no-sandbox only as root; on ubuntu-24.04 the sandbox needs user namespaces.
        self.assertEqual(self.workflow["jobs"]["live-check"]["runs-on"], "ubuntu-24.04")
        install = next(step for step in self.workflow["jobs"]["live-check"]["steps"] if step.get("name") == "Install Chromium")
        self.assertIn("sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0", install["run"])

    def test_failure_issue_runs_after_upload_failure_for_both_failure_statuses(self):
        steps = self.workflow["jobs"]["live-check"]["steps"]
        issue = next(step for step in steps if step.get("name") == "Open or update failure issue")
        condition = " ".join(issue["if"].split())
        self.assertIn("!cancelled()", condition)
        self.assertIn(
            "(steps.check.outputs.status == '1' || steps.check.outputs.status == '2')",
            condition,
        )

    def test_missing_report_is_a_checker_error_and_stale_reports_are_cleared(self):
        steps = self.workflow["jobs"]["live-check"]["steps"]
        check = next(step for step in steps if step.get("id") == "check")
        self.assertEqual(check["run"].count("rm -f report.json"), 2)
        upload = next(step for step in steps if step.get("name") == "Upload live-check report")
        self.assertEqual(upload["with"]["if-no-files-found"], "warn")
        issue = next(step for step in steps if step.get("name") == "Open or update failure issue")
        script = issue["with"]["script"]
        self.assertIn("catch (error)", script)
        self.assertIn("wrote no readable report.json", script)

    def test_issue_distinguishes_checker_errors_and_final_status_uses_env(self):
        steps = self.workflow["jobs"]["live-check"]["steps"]
        issue = next(step for step in steps if step.get("name") == "Open or update failure issue")
        script = issue["with"]["script"]
        self.assertIn("Boolean(report.error)", script)
        self.assertIn("checker itself failed", script)
        result = next(step for step in steps if step.get("name") == "Return the live-check result")
        self.assertEqual(result["env"]["LIVE_CHECK_STATUS"], "${{ steps.check.outputs.status }}")
        self.assertEqual(result["run"], 'exit "${LIVE_CHECK_STATUS:-1}"')

    def test_no_secret_is_referenced_or_echoed(self):
        folded = self.source.casefold()
        self.assertNotIn("secrets.", folded)
        self.assertNotRegex(folded, r"echo[^\n]*(token|secret|password)")


if __name__ == "__main__":
    unittest.main()
