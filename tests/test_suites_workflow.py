"""The suites workflow runs every ci_local suite that the check workflow does not (#503)."""
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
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
            self.assertIn("bash tools/install_ci_browser.sh chromium", runs, name)
            self.assertIn("CHROME_BIN", runs, name)
            self.assertIn("apparmor_restrict_unprivileged_userns=0", runs, name)
            # the tests require('playwright') and skip without the package
            self.assertIn("npm install --no-save --no-package-lock playwright@1.57.0", runs, name)

    def test_browser_installer_matches_workflow_playwright_version(self):
        runs = self._job_runs(self.wf["jobs"]["node-tests"])
        pin = re.search(r"playwright@[^\s]+", runs)
        self.assertIsNotNone(pin)
        installer = (ROOT / "tools/install_ci_browser.sh").read_text()
        self.assertEqual(re.findall(r"playwright@[^\s]+", installer), [pin.group()] * 2)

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

    def test_ffmpeg_install_step_has_timeout_and_retry(self):
        job = self.wf["jobs"]["py-tests"]
        steps = [s for s in job["steps"] if s.get("name") == "Install ffmpeg for media tests"]
        self.assertEqual(len(steps), 1)
        step = steps[0]
        step_seconds = int(step["timeout-minutes"]) * 60
        self.assertLess(step_seconds, int(job["timeout-minutes"]) * 60)
        run = step["run"]
        limits = [int(n) for n in re.findall(r"timeout --kill-after=\d+s (\d+)s ", run)]
        self.assertEqual(limits, [60, 420, 50])
        # three attempts, two recoveries and two sleeps all fit inside the step limit
        self.assertLess(3 * (60 + 420) + 2 * (50 + 10), step_seconds)

        def run_script(update_codes: list[int], install_codes: list[int]):
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                log = root / "calls.log"

                def write_stub(name: str, body: str) -> None:
                    p = root / name
                    p.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
                    p.chmod(p.stat().st_mode | stat.S_IXUSR)

                write_stub(
                    "sudo",
                    'if [ "$1" = "tee" ]; then cat >/dev/null; exit 0; fi\n'
                    'while [[ "$1" == *=* ]]; do export "$1"; shift; done\n'
                    'exec "$@"\n',
                )
                write_stub("timeout", 'while [[ "$1" == -* ]]; do shift; done\nshift\nexec "$@"\n')
                for name in ("dpkg", "sleep"):
                    write_stub(name, f'echo "{name} $*" >> "{log}"\n')
                for verb, codes in (("update", update_codes), ("install", install_codes)):
                    (root / verb).write_text("".join(f"{c}\n" for c in codes), encoding="utf-8")
                # each call takes the next code for its verb; the last code repeats
                write_stub(
                    "apt-get",
                    f'echo "apt-get $*" >> "{log}"\n'
                    f'f="{root}/$1"\n'
                    'code="$(head -n1 "$f")"\n'
                    'if [ "$(wc -l < "$f")" -gt 1 ]; then tail -n +2 "$f" > "$f.next"; mv "$f.next" "$f"; fi\n'
                    'exit "$code"\n',
                )
                env = os.environ.copy()
                env["PATH"] = f"{root}:{env['PATH']}"
                proc = subprocess.run(["bash", "-e", "-c", run], env=env, capture_output=True, text=True, check=False)
                return proc, log.read_text(encoding="utf-8").splitlines()

        # a stalled install is retried after dpkg is repaired
        proc, calls = run_script([0], [124, 0])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(calls.count("apt-get install -y ffmpeg"), 2)
        self.assertEqual(calls.count("dpkg --configure -a"), 1)

        # an update that never succeeds keeps its status and never installs
        proc, calls = run_script([124], [0])
        self.assertEqual(proc.returncode, 124, proc.stderr)
        self.assertEqual(calls.count("apt-get update"), 3)
        self.assertNotIn("apt-get install -y ffmpeg", calls)

        # an install that never succeeds fails the step with the last status
        proc, calls = run_script([0], [124, 124, 100])
        self.assertEqual(proc.returncode, 100, proc.stderr)
        self.assertEqual(calls.count("apt-get install -y ffmpeg"), 3)
        self.assertEqual(calls.count("dpkg --configure -a"), 2)

    def test_webkit_install_step_has_timeout_and_retry(self):
        job = self.wf["jobs"]["webkit"]
        install_steps = [s for s in job["steps"] if s.get("name") == "Install WebKit"]
        self.assertEqual(len(install_steps), 1)
        step = install_steps[0]
        step_timeout = int(step["timeout-minutes"])
        job_timeout = int(job["timeout-minutes"])
        self.assertGreater(step_timeout, 0)
        self.assertLess(step_timeout, job_timeout)
        self.assertEqual(step["run"].strip(), "bash tools/install_ci_browser.sh webkit")
        for job_name, suite in self.wf["jobs"].items():
            for setup in suite.get("steps", []):
                if setup.get("name") == "Install Chromium":
                    self.assertEqual(int(setup["timeout-minutes"]), step_timeout, job_name)
        run = (Path(__file__).resolve().parents[1] / "tools/install_ci_browser.sh").read_text()
        run = "set -- webkit\n" + run

        def run_script(deps_codes: list[int], bin_codes: list[int]):
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                bin_dir = root / "bin"
                bin_dir.mkdir()
                log = root / "calls.log"
                apt_conf = root / "apt.conf"

                def write_stub(name: str, body: str) -> None:
                    p = bin_dir / name
                    p.write_text("#!/usr/bin/env bash\nset -e\n" + body, encoding="utf-8")
                    p.chmod(p.stat().st_mode | stat.S_IXUSR)

                write_stub(
                    "sudo",
                    f'if [ "$1" = "tee" ]; then cat > "{apt_conf}"; exit 0; fi\n'
                    'if [ "$1" = "env" ]; then shift; while [[ "$1" == *=* ]]; do export "$1"; shift; done; exec "$@"; fi\n'
                    'while [[ "$1" == *=* ]]; do export "$1"; shift; done\n'
                    'exec "$@"\n',
                )
                write_stub(
                    "timeout",
                    f'args=()\n'
                    'while [[ "$1" == -* ]]; do args+=("$1"); shift; done\n'
                    'dur="$1"; shift\n'
                    f'echo "timeout ${{args[*]}} $dur $1" >> "{log}"\n'
                    'exec "$@"\n',
                )
                write_stub(
                    "dpkg",
                    f'echo "dpkg $*" >> "{log}"\n',
                )
                write_stub(
                    "sleep",
                    f'echo "sleep $*" >> "{log}"\n',
                )
                write_stub(
                    "npx",
                    f"""{shlex.quote(sys.executable)} - "$*" <<'PY'
import sys
from pathlib import Path
args = sys.argv[1]
log = Path({str(log)!r})
with log.open("a", encoding="utf-8") as fh:
    fh.write(f"npx {{args}}\\n")
if "install-deps webkit" in args:
    state = Path({str(root / "deps.idx")!r})
    codes = {deps_codes!r}
elif "install webkit" in args:
    state = Path({str(root / "bin.idx")!r})
    codes = {bin_codes!r}
else:
    sys.exit(99)
idx = int(state.read_text()) if state.exists() else 0
state.write_text(str(idx + 1))
sys.exit(codes[min(idx, len(codes) - 1)])
PY
""",
                )
                env = os.environ.copy()
                env["PATH"] = f"{bin_dir}:{env['PATH']}"
                proc = subprocess.run(
                    ["bash", "-e", "-c", run],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
                return proc, calls, apt_conf.read_text(encoding="utf-8")

        # 1. Both phases recover on retry and configure APT timeouts.
        proc, calls, apt_text = run_script([124, 0], [137, 0])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('Acquire::http::Timeout "30";', apt_text)
        self.assertIn('DPkg::Lock::Timeout "60";', apt_text)
        self.assertIn("Install webkit deps attempt 1 failed (exit 124)", proc.stderr)
        self.assertIn("Install webkit binary attempt 1 failed (exit 137)", proc.stderr)
        self.assertEqual(sum("install-deps webkit" in c for c in calls), 2)
        self.assertEqual(sum(c == "dpkg --configure -a" for c in calls), 1)
        self.assertEqual(sum("install webkit" in c for c in calls), 2)
        self.assertEqual(sum(c.startswith("timeout --kill-after=30s 330s ") for c in calls), 2)
        self.assertEqual(sum(c == "timeout --kill-after=10s 50s dpkg" for c in calls), 1)
        self.assertEqual(sum(c == "timeout --kill-after=30s 120s npx" for c in calls), 2)

        # 2. Persistent deps failure exits non-zero with the real status and skips binary install.
        proc, calls, _ = run_script([124, 124, 124], [0])
        self.assertEqual(proc.returncode, 124, proc.stderr)
        self.assertEqual(sum("install-deps webkit" in c for c in calls), 3)
        self.assertEqual(sum(c == "dpkg --configure -a" for c in calls), 2)
        self.assertEqual(sum("install webkit" in c for c in calls), 0)

        # 3. Persistent binary failure exits non-zero with the real status.
        proc, calls, _ = run_script([0], [124, 124, 137])
        self.assertEqual(proc.returncode, 137, proc.stderr)
        self.assertEqual(sum("install-deps webkit" in c for c in calls), 1)
        self.assertEqual(sum("install webkit" in c for c in calls), 3)


if __name__ == "__main__":
    unittest.main()
