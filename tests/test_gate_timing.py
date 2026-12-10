"""Tests for tools/gate_timing.py and its use by tools/check.py and tools/ci_local.py (issue #760)."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check  # noqa: E402
import ci_local  # noqa: E402
import gate_timing  # noqa: E402

BUDGET = {
    "checks": {"fast": {"budget_s": 10, "measured_s": 1.0}, "other": {"budget_s": 5, "measured_s": None}},
    "suites": {"check": {"budget_s": 300, "measured_s": None}, "py-tests": {"budget_s": 850, "measured_s": None}},
    "py_shards": {"budget_s": 600, "measured_s": 223.0},
}


class FakeClock:
    def __init__(self, *ticks):
        self.ticks = list(ticks)

    def __call__(self):
        return self.ticks.pop(0)


class AssessTest(unittest.TestCase):
    def test_under_budget_passes(self):
        self.assertEqual(gate_timing.assess("checks", [("fast", 9.9)], BUDGET), [])

    def test_exactly_at_budget_passes(self):
        self.assertEqual(gate_timing.assess("checks", [("fast", 10)], BUDGET), [])

    def test_over_budget_fails_naming_step_and_both_numbers(self):
        out = gate_timing.assess("checks", [("fast", 10.5)], BUDGET)
        self.assertEqual(len(out), 1)
        self.assertIn("fast", out[0])
        self.assertIn("10.5s", out[0])
        self.assertIn("10s", out[0])

    def test_step_missing_from_budget_fails_naming_it(self):
        out = gate_timing.assess("checks", [("brand-new", 0.1)], BUDGET)
        self.assertEqual(len(out), 1)
        self.assertIn("brand-new", out[0])
        self.assertIn("no entry", out[0])

    def test_suites_section_is_separate(self):
        self.assertEqual(gate_timing.assess("suites", [("py-tests", 800)], BUDGET), [])
        self.assertIn("py-tests", gate_timing.assess("suites", [("py-tests", 851)], BUDGET)[0])
        self.assertIn("fast", gate_timing.assess("suites", [("fast", 1)], BUDGET)[0])

    def test_missing_section_is_a_problem(self):
        self.assertIn("no 'checks' section", gate_timing.assess("checks", [("fast", 1)], {})[0])

    def test_stale_entries_are_named(self):
        out = gate_timing.stale("checks", ["fast"], BUDGET)
        self.assertEqual(len(out), 1)
        self.assertIn("other", out[0])

    def test_shard_totals_against_py_shards_budget(self):
        self.assertEqual(gate_timing.shard_problem([100, 600], BUDGET), [])
        self.assertIn("601", gate_timing.shard_problem([100, 601], BUDGET)[0])
        self.assertTrue(gate_timing.shard_problem([1], {}))


class TimedTest(unittest.TestCase):
    def test_fake_clock_gives_the_elapsed_time_and_the_result(self):
        result, secs = check.timed(lambda x: x + 1, 1, clock=FakeClock(100.0, 112.5))
        self.assertEqual((result, secs), (2, 12.5))

    def test_fake_clock_under_at_over_and_missing_in_one_run(self):
        steps = []
        for name, (t0, t1) in {"fast": (0, 9), "other": (0, 5), "ghost": (0, 1)}.items():
            _, secs = check.timed(lambda: None, clock=FakeClock(t0, t1))
            steps.append((name, secs))
        steps.append(("fast", check.timed(lambda: None, clock=FakeClock(0, 11))[1]))
        out = gate_timing.assess("checks", steps, BUDGET)
        self.assertEqual(len(out), 2)
        self.assertTrue(any("ghost" in p for p in out))
        self.assertTrue(any("fast" in p and "11.0s" in p for p in out))


class ValidateTest(unittest.TestCase):
    def test_good_file_has_no_problems(self):
        self.assertEqual(gate_timing.validate(BUDGET), [])

    def test_bad_budgets_are_named(self):
        bad = json.loads(json.dumps(BUDGET))
        bad["checks"]["fast"]["budget_s"] = 0
        bad["checks"]["other"]["measured_s"] = "slow"
        bad["suites"].pop("check")
        bad["py_shards"]["budget_s"] = "x"
        out = gate_timing.validate(bad)
        self.assertEqual(len(out), 3)
        self.assertTrue(any("checks fast" in p for p in out))
        self.assertTrue(any("checks other" in p for p in out))
        self.assertTrue(any("py_shards" in p for p in out))
        self.assertEqual(len(gate_timing.validate({})), 3)


class WriteMeasuredTest(unittest.TestCase):
    def test_only_measurements_of_known_steps_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            gate_timing.budget_path(root).write_text(json.dumps(BUDGET), encoding="utf-8")
            n = gate_timing.write_measured(root, "checks", [("fast", 2.26), ("ghost", 9.0)])
            self.assertEqual(n, 1)
            after = json.loads(gate_timing.budget_path(root).read_text(encoding="utf-8"))
            self.assertEqual(after["checks"]["fast"], {"budget_s": 10, "measured_s": 2.3})
            self.assertNotIn("ghost", after["checks"])
            self.assertEqual(after["suites"], BUDGET["suites"])

    def test_unchanged_measurements_do_not_rewrite_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            gate_timing.budget_path(root).write_text("{}", encoding="utf-8")
            self.assertEqual(gate_timing.write_measured(root, "checks", [("fast", 1.0)]), 0)
            self.assertEqual(gate_timing.budget_path(root).read_text(encoding="utf-8"), "{}")

    def test_unreadable_file_raises_value_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                gate_timing.load(Path(tmp))


class RepositoryBudgetTest(unittest.TestCase):
    def test_committed_budget_is_well_formed(self):
        data = gate_timing.load(ROOT)
        self.assertEqual(gate_timing.validate(data), [])

    def test_every_check_and_suite_has_a_budget_and_none_is_stale(self):
        data = gate_timing.load(ROOT)
        names = [c.name for c in check.CHECKS]
        self.assertEqual(gate_timing.assess("checks", [(n, 0) for n in names], data), [])
        self.assertEqual(gate_timing.stale("checks", names, data), [])
        self.assertEqual(gate_timing.assess("suites", [(n, 0) for n in ci_local.SUITES], data), [])
        self.assertEqual(gate_timing.stale("suites", ci_local.SUITES, data), [])

    def test_committed_py_test_weights_fit_the_shard_budget(self):
        import py_test_weights
        totals = py_test_weights.shard_totals(ci_local.py_modules(ROOT), py_test_weights.load_weights(ROOT), ci_local.PY_SHARDS)
        self.assertEqual(gate_timing.shard_problem(totals, gate_timing.load(ROOT)), [])

    def test_py_tests_budget_is_inside_the_900_second_runner_limit(self):
        data = gate_timing.load(ROOT)
        self.assertLess(data["suites"]["py-tests"]["budget_s"], 900)
        self.assertLess(data["py_shards"]["budget_s"], 900)

    def test_cli_check_and_weights_pass(self):
        for flag in ("--check", "--weights"):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(gate_timing.main([flag]), 0, flag)

    def test_cli_check_reports_a_stale_or_missing_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            data = gate_timing.load(ROOT)
            data["checks"].pop("lint")
            data["suites"]["gone-suite"] = {"budget_s": 5, "measured_s": None}
            gate_timing.budget_path(root).write_text(json.dumps(data), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(gate_timing.main(["--check", "--root", tmp]), 1)
            self.assertIn("lint has no entry", out.getvalue())
            self.assertIn("gone-suite is in", out.getvalue())

    def test_cli_reports_a_missing_file_with_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(gate_timing.main(["--check", "--root", tmp]), 2)


class TreeWithoutBudgetModuleTest(unittest.TestCase):
    def test_synthetic_tree_is_not_compared(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check.run_gate_timing(Path(tmp), [(1e6, "anything")], full_run=True), 0)


class CheckIntegrationTest(unittest.TestCase):
    def _root(self, tmp, data):
        root = Path(tmp)
        (root / "tools").mkdir()
        (root / "tools" / "gate_timing.py").write_text((ROOT / "tools" / "gate_timing.py").read_text(encoding="utf-8"), encoding="utf-8")
        gate_timing.budget_path(root).write_text(json.dumps(data), encoding="utf-8")
        return root

    def run_it(self, root, timings, **kw):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            n = check.run_gate_timing(root, timings, **kw)
        return n, out.getvalue()

    def test_over_budget_and_missing_steps_count_as_problems(self):
        data = json.loads(json.dumps(BUDGET))
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp, data)
            n, text = self.run_it(root, [(9.0, "fast"), (6.0, "other"), (1.0, "ghost")], full_run=False)
            self.assertEqual(n, 2)
            self.assertIn("other took 6.0s", text)
            self.assertIn("ghost has no entry", text)

    def test_full_run_also_reports_stale_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp, BUDGET)
            n, text = self.run_it(root, [(1.0, "fast")], full_run=True)
            self.assertEqual(n, 2)  # 'fast' and 'other' are not real checks
            self.assertIn("is not a step any more", text)

    def test_missing_budget_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tools").mkdir()
            (Path(tmp) / "tools" / "gate_timing.py").write_text((ROOT / "tools" / "gate_timing.py").read_text(encoding="utf-8"), encoding="utf-8")
            n, text = self.run_it(Path(tmp), [(1.0, "fast")], full_run=False)
            self.assertEqual(n, 1)
            self.assertIn("cannot read", text)

    def test_write_flag_refreshes_measurements_but_not_budgets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp, BUDGET)
            n, text = self.run_it(root, [(3.04, "fast")], full_run=False, write=True)
            self.assertEqual(n, 0)
            self.assertIn("refreshed measured_s for 1 step(s)", text)
            after = json.loads(gate_timing.budget_path(root).read_text(encoding="utf-8"))
            self.assertEqual(after["checks"]["fast"], {"budget_s": 10, "measured_s": 3.0})

    def test_no_write_without_the_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp, BUDGET)
            self.run_it(root, [(3.04, "fast")], full_run=False)
            after = json.loads(gate_timing.budget_path(root).read_text(encoding="utf-8"))
            self.assertEqual(after["checks"]["fast"]["measured_s"], 1.0)

    def test_table_lists_budget_share_with_the_timings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp, BUDGET)
            _, text = self.run_it(root, [(9.0, "fast"), (1.0, "other")], full_run=False, show=True)
            self.assertIn("budget use (largest share first):", text)
            self.assertIn("90% of 10s", text)


class SuiteTimingTest(unittest.TestCase):
    def test_suites_over_budget_or_missing_are_reported(self):
        results = [{"suite": "check", "seconds": 301.0}, {"suite": "py-tests", "seconds": 850.0}, {"suite": "new-suite", "seconds": 1.0}]
        out = ci_local.suite_timing_problems(ROOT, results, BUDGET)
        self.assertEqual(len(out), 2)
        self.assertTrue(any("check took 301.0s" in p for p in out))
        self.assertTrue(any("new-suite has no entry" in p for p in out))

    def test_synthetic_tree_without_the_module_is_not_compared(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(ci_local.suite_timing_problems(Path(tmp), [{"suite": "check", "seconds": 1e6}]), [])

    def test_real_checkout_that_lost_its_budget_file_is_a_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tools").mkdir()
            (Path(tmp) / "tools" / "gate_timing.py").write_text("", encoding="utf-8")
            out = ci_local.suite_timing_problems(Path(tmp), [{"suite": "check", "seconds": 1}])
            self.assertEqual(len(out), 1)
            self.assertIn("cannot read", out[0])


class CiLocalTimingsFlagTest(unittest.TestCase):
    def test_timings_flag_is_accepted_and_prints_budget_share(self):
        import subprocess
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "ci_local.py"), "--only", "site-addresses", "--timings", "--no-preflight"],
                           capture_output=True, text=True, cwd=ROOT)
        self.assertIn("timings (largest share of budget first):", r.stdout, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"% of 300s\s+site-addresses")


if __name__ == "__main__":
    unittest.main()
