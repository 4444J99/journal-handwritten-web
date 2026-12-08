"""Offline tests for the flaky-test ledger (#697)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import flake_ledger  # noqa: E402


class FlakeLedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads((ROOT / "tests/fixtures/flake-ledger-api.json").read_text())

    def test_pagination_is_flattened_and_flake_is_counted(self):
        runs = flake_ledger.flatten_pages(self.fixture["run_pages"])
        self.assertEqual([11, 21, 12, 31, 32], [run["id"] for run in runs])
        rows = flake_ledger.build_ledger(runs, self.fixture["jobs"], self.fixture["logs"])
        self.assertEqual(["Job", "Test"], [row["kind"] for row in rows])
        self.assertEqual("py-tests (2/6)", rows[0]["name"])
        self.assertEqual(1, rows[0]["count"])
        self.assertEqual("2026-12-01", rows[0]["first"])
        self.assertIn("test_synthetic_delay", rows[1]["name"])

    def test_real_failure_and_cancelled_run_are_not_flakes(self):
        rows = flake_ledger.build_ledger(
            flake_ledger.flatten_pages(self.fixture["run_pages"]),
            self.fixture["jobs"], self.fixture["logs"])
        names = {row["name"] for row in rows}
        self.assertNotIn("node-tests", names)
        self.assertNotIn("speed-budget", names)

    def test_render_has_required_columns_and_run_link(self):
        rows = flake_ledger.build_ledger(
            flake_ledger.flatten_pages(self.fixture["run_pages"]),
            self.fixture["jobs"], self.fixture["logs"])
        body = flake_ledger.render(rows)
        self.assertIn("Failures that later passed", body)
        self.assertIn("First seen", body)
        self.assertIn("Last seen", body)
        self.assertIn("https://example.invalid/runs/11", body)

    def test_timestamped_and_ci_local_log_lines_give_one_name(self):
        log = ("2026-12-01T10:00:00.1234567Z FAIL: test_a (mod.Cls)\n"
               "2026-12-01T10:00:01.0000000Z not ok 3 - tap name\n"
               "failed: FAIL: test_a (mod.Cls) -- boom\n"
               "failed: tap name -- error: x\n"
               "2026-12-01T10:00:02Z failed: other tap\n")
        self.assertEqual(["FAIL: test_a (mod.Cls)", "tap name", "other tap"],
                         flake_ledger.failed_test_names(log))

    def test_rerun_attempts_of_one_run_are_a_flake(self):
        run = {"id": 5, "head_sha": "s", "head_branch": "main", "event": "push", "status": "completed",
               "conclusion": "success", "created_at": "2026-12-04T10:00:00Z", "html_url": "https://example.invalid/runs/5"}
        jobs = {"5": [
            {"id": 51, "name": "j", "conclusion": "failure", "run_attempt": 1, "started_at": "2026-12-04T10:00:00Z"},
            {"id": 52, "name": "j", "conclusion": "success", "run_attempt": 2, "started_at": "2026-12-04T10:20:00Z"}]}
        logs = {"51": "2026-12-04T10:05:00.1Z FAIL: test_x (m.C)\n"}
        rows = flake_ledger.build_ledger([run], jobs, logs)
        self.assertEqual([("Job", "j"), ("Test", "FAIL: test_x (m.C)")], [(r["kind"], r["name"]) for r in rows])
        jobs["5"][1]["conclusion"] = "failure"
        self.assertEqual([], flake_ledger.build_ledger([run], jobs, logs))

    def test_pip_error_lines_are_not_test_names(self):
        log = ("2026-12-01T10:00:00.1Z ERROR: pip's dependency resolver does not currently take into account\n"
               "2026-12-01T10:00:01.1Z FAIL: test_x (mod.Cls)\n"
               "ERROR: test_y (pkg.mod.Cls)\n")
        self.assertEqual(["FAIL: test_x (mod.Cls)", "ERROR: test_y (pkg.mod.Cls)"],
                         flake_ledger.failed_test_names(log))

    def _run_main(self, rows, issues):
        writes = []
        saved = (flake_ledger.gh_run_pages, flake_ledger.gh_json, flake_ledger.build_ledger,
                 flake_ledger.subprocess.run)
        flake_ledger.gh_run_pages = lambda endpoint, limit: []
        flake_ledger.gh_json = lambda endpoint, *f: issues if "/issues?" in endpoint else []
        flake_ledger.build_ledger = lambda runs, jobs, logs: rows
        flake_ledger.subprocess.run = lambda cmd, **kw: writes.append(cmd)
        try:
            self.assertEqual(0, flake_ledger.main(["--repo", "o/r"]))
        finally:
            (flake_ledger.gh_run_pages, flake_ledger.gh_json, flake_ledger.build_ledger,
             flake_ledger.subprocess.run) = saved
        return writes

    def test_main_opens_nothing_when_there_is_nothing_to_report(self):
        self.assertEqual([], self._run_main([], []))

    def test_main_edits_the_existing_ledger_issue_instead_of_duplicating(self):
        writes = self._run_main(self._rows(), [{"number": 7, "title": flake_ledger.TITLE}])
        self.assertEqual(1, len(writes))
        self.assertIn("PATCH", writes[0])
        self.assertIn("repos/o/r/issues/7", writes[0])

    def test_main_creates_the_ledger_issue_when_none_exists(self):
        writes = self._run_main(self._rows(), [{"number": 9, "title": "other"}])
        self.assertEqual(1, len(writes))
        self.assertIn("POST", writes[0])

    def _rows(self):
        return flake_ledger.build_ledger(flake_ledger.flatten_pages(self.fixture["run_pages"]), self.fixture["jobs"], self.fixture["logs"])

    def test_run_listing_stops_at_the_limit(self):
        calls = []

        def fake(cmd, text):
            calls.append(cmd[-1])
            n = int(cmd[-1].rsplit("per_page=", 1)[1].split("&")[0])
            return json.dumps({"workflow_runs": [{"id": i} for i in range(n)]})  # a full page of n

        original = flake_ledger.subprocess.check_output
        flake_ledger.subprocess.check_output = fake
        try:
            runs = flake_ledger.gh_run_pages("repos/o/r/actions/workflows/suites.yml/runs?status=completed", 150)
        finally:
            flake_ledger.subprocess.check_output = original
        self.assertEqual(150, len(runs))
        self.assertEqual(2, len(calls))
        self.assertIn("per_page=100&page=1", calls[0])
        self.assertIn("per_page=100&page=2", calls[1])

    def test_jobs_request_includes_all_attempts_and_workflow_serialises(self):
        self.assertIn("filter=all", (ROOT / "tools/flake_ledger.py").read_text())
        self.assertIn("concurrency:", (ROOT / ".github/workflows/flake-ledger.yml").read_text())


if __name__ == "__main__":
    unittest.main()
