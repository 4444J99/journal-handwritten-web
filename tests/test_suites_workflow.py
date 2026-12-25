"""The suites workflow runs every ci_local suite that the check workflow does not (#503)."""
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import ci_local  # noqa: E402
import suites_report  # noqa: E402

WORKFLOW = ROOT / ".github" / "workflows" / "suites.yml"
# Suites the `check` workflow already covers (check.py) or that tools/check.py runs itself.
NOT_IN_SUITES = {"check", "public-guard", "site-addresses"}
AUXILIARY_JOBS = {"skip-budget"}


class SuitesWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wf = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)

    def test_runs_on_pull_requests_with_read_only_permissions(self):
        self.assertIn("pull_request", self.wf["on"])
        self.assertEqual(self.wf["permissions"], {"contents": "read"})

    def test_runs_on_main_and_daily_without_cancelling_main(self):
        self.assertEqual(self.wf["on"]["push"]["branches"], ["main"])
        self.assertTrue(self.wf["on"]["schedule"][0]["cron"])
        self.assertIn("workflow_dispatch", self.wf["on"])
        self.assertEqual(self.wf["concurrency"]["group"], "suites-${{ github.ref }}")
        self.assertEqual(
            self.wf["concurrency"]["cancel-in-progress"], "${{ github.event_name == 'pull_request' }}"
        )

    def test_report_job_has_issues_write_only_on_itself(self):
        job = self.wf["jobs"]["report-main"]
        self.assertEqual(job["permissions"], {"actions": "read", "contents": "read", "issues": "write"})
        self.assertEqual(self.wf["permissions"], {"contents": "read"})
        for name, other in self.wf["jobs"].items():
            if name != "report-main":
                self.assertNotIn("permissions", other, name)
        self.assertIn("always()", job["if"])
        self.assertIn("refs/heads/main", job["if"])
        self.assertIn("!= 'pull_request'", job["if"])
        self.assertEqual(sorted(job["needs"]), sorted(n for n in self.wf["jobs"] if n != "report-main"))
        run = self._job_runs(job)
        # the issue text, the single-issue rule and the close are in tools/suites_report.py (tests/test_suites_report.py)
        self.assertIn("tools/suites_report.py", run)
        self.assertIn("RUN_URL", run)
        self.assertEqual(job["env"]["NEEDS_JSON"], "${{ toJSON(needs) }}")
        self.assertIn("actions/checkout@", " ".join(s.get("uses", "") for s in job["steps"]))
        self.assertEqual(suites_report.TITLE, "Main is red: suites")

    def _job_runs(self, job):
        return "\n".join(s.get("run", "") for s in job["steps"])

    def test_each_ci_local_suite_has_its_own_job(self):
        wanted = [s for s in ci_local.SUITES if s not in NOT_IN_SUITES]
        suite_jobs = {n: j for n, j in self.wf["jobs"].items() if n != "report-main" and n not in AUXILIARY_JOBS}
        self.assertEqual(sorted(wanted), sorted(suite_jobs))
        for name, job in suite_jobs.items():
            runs = self._job_runs(job)
            self.assertRegex(runs, rf"tools/ci_local\.py --only {re.escape(name)}\b", name)
            self.assertEqual(len(re.findall(r"ci_local\.py --only", runs)), 1, name)

    def test_jobs_run_on_a_runner_playwright_supports(self):
        # ubuntu-latest moved to 26.04, where Playwright 1.57 cannot install Chromium
        for name, job in self.wf["jobs"].items():
            self.assertEqual(job["runs-on"], "ubuntu-24.04", name)

    def test_check_workflow_is_left_as_it_was(self):
        text = (ROOT / ".github" / "workflows" / "check.yml").read_text(encoding="utf-8")
        self.assertIn("run: python3 tools/check.py", text)
        self.assertNotIn("ci_local", text)

    def test_jobs_set_up_what_their_suite_needs(self):
        jobs = {n: j for n, j in self.wf["jobs"].items() if n != "report-main" and n not in AUXILIARY_JOBS}
        for name, job in jobs.items():
            uses = " ".join(s.get("uses", "") for s in job["steps"])
            self.assertIn("actions/setup-python@", uses, name)
            self.assertIn("actions/setup-node@", uses, name)
            self.assertIn("pip install", self._job_runs(job), name)
        self.assertIn("wrangler", self._job_runs(jobs["studio-cf-node"]))
        # node-tests and studio-cf-node also launch Chrome (reader-*.test.mjs, browser-smoke.test.mjs)
        for name in ("node-tests", "studio-cf-node", "phone-viewports", "speed-budget", "reader-a11y"):
            runs = self._job_runs(jobs[name])
            self.assertIn("playwright@1.57.0 install --with-deps chromium", runs, name)
            self.assertIn("CHROME_BIN", runs, name)
            self.assertIn("apparmor_restrict_unprivileged_userns=0", runs, name)
            # the tests require('playwright') and skip without the package
            self.assertIn("npm install --no-save --no-package-lock playwright@1.57.0", runs, name)

    def test_pip_packages_cover_ci_local_preflight(self):
        pkgs = self.wf["env"]["PIP_PACKAGES"].lower()
        for pip_name in ci_local.REQUIRED_MODULES.values():
            self.assertIn(pip_name.lower(), pkgs)

    def test_python_shards_install_media_tools_and_feed_one_global_skip_budget(self):
        py_runs = self._job_runs(self.wf["jobs"]["py-tests"])
        self.assertIn("apt-get install -y ffmpeg", py_runs)
        self.assertIn("--suite-output test-output", py_runs)
        self.assertIn("actions/upload-artifact@", " ".join(s.get("uses", "") for s in self.wf["jobs"]["py-tests"]["steps"]))
        budget = self.wf["jobs"]["skip-budget"]
        self.assertEqual(budget["needs"], "py-tests")
        self.assertIn("tools/skip_budget.py --input test-output/*/*.txt", self._job_runs(budget))

    def test_webkit_install_step_has_timeout_and_retry(self):
        job = self.wf["jobs"]["webkit"]
        install_steps = [s for s in job["steps"] if s.get("name") == "Install WebKit"]
        self.assertEqual(len(install_steps), 1)
        step = install_steps[0]
        step_timeout = int(step["timeout-minutes"])
        job_timeout = int(job["timeout-minutes"])
        self.assertGreater(step_timeout, 0)
        self.assertLess(step_timeout, job_timeout)
        run = step["run"]
        self.assertIn('Acquire::http::Timeout "30";', run)
        self.assertIn("playwright@1.57.0 install-deps webkit", run)
        self.assertIn("playwright@1.57.0 install webkit", run)
        self.assertIn("for attempt in 1 2 3; do", run)
        self.assertIn("timeout --kill-after=30s", run)
        self.assertIn("dpkg --configure -a", run)


if __name__ == "__main__":
    unittest.main()
