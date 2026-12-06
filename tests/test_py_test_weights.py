"""tools/py_test_weights.py: the shard-weight checker (issue #626), on synthetic trees and on the repository."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import py_test_weights as w  # noqa: E402


def make_tree(tmp, weights, modules, packages=()):
    (tmp / "tools").mkdir()
    (tmp / "tests").mkdir()
    (tmp / "tools" / "py-test-weights.json").write_text(json.dumps(weights), encoding="utf-8")
    for m in modules:
        (tmp / "tests" / f"{m}.py").write_text("", encoding="utf-8")
    for pkg, m in packages:
        (tmp / "tests" / pkg).mkdir()
        (tmp / "tests" / pkg / "__init__.py").write_text("", encoding="utf-8")
        (tmp / "tests" / pkg / f"{m}.py").write_text("", encoding="utf-8")
    return tmp


class WeightsCheckTest(unittest.TestCase):
    def check(self, weights, modules, packages=(), count=2):
        with tempfile.TemporaryDirectory() as d:
            return w.problems(make_tree(Path(d), weights, modules, packages), count)

    def test_balanced_complete_weights_pass(self):
        self.assertEqual(self.check({"test_a": 10, "test_b": 10, "test_c": 5, "test_d": 5},
                                    ["test_a", "test_b", "test_c", "test_d"]), [])

    def test_unweighted_module_is_reported(self):
        out = self.check({"test_a": 10, "test_b": 10}, ["test_a", "test_b", "test_new"])
        self.assertEqual(len(out), 1)
        self.assertIn("no weight for tests/test_new.py", out[0])

    def test_weight_for_a_removed_file_is_reported(self):
        out = self.check({"test_a": 10, "test_b": 10, "test_gone": 3}, ["test_a", "test_b"])
        self.assertEqual(len(out), 1)
        self.assertIn("test_gone", out[0])

    def test_unbalanced_shards_are_reported(self):
        out = self.check({"test_a": 30, "test_b": 30, "test_c": 30}, ["test_a", "test_b", "test_c"])
        self.assertEqual(len(out), 1)
        self.assertIn("unbalanced", out[0])

    def test_exactly_25_percent_apart_passes(self):
        mods = ["test_a", "test_b", "test_c"]
        self.assertEqual(self.check({"test_a": 100, "test_b": 100, "test_c": 25}, mods), [])
        self.assertTrue(self.check({"test_a": 100, "test_b": 100, "test_c": 26}, mods))

    def test_a_single_module_shard_may_exceed_the_limit(self):
        # test_a alone outweighs the other shard, and it cannot be split
        self.assertEqual(self.check({"test_a": 100, "test_b": 10, "test_c": 10}, ["test_a", "test_b", "test_c"]), [])

    def test_package_module_is_found_by_its_dotted_name(self):
        out = self.check({"test_a": 10, "pkg.test_p": 10}, ["test_a"], packages=[("pkg", "test_p")])
        self.assertEqual(out, [])
        out = self.check({"test_a": 10}, ["test_a"], packages=[("pkg", "test_p")])
        self.assertIn("no weight for tests/pkg/test_p.py", out[0])

    def test_non_numeric_weight_counts_as_missing(self):
        out = self.check({"test_a": "slow", "test_b": 10}, ["test_a", "test_b"])
        self.assertIn("no weight for tests/test_a.py", out[0])

    def test_missing_or_malformed_file_is_one_problem(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = make_tree(Path(d), {}, ["test_a"])
            (tmp / "tools" / "py-test-weights.json").write_text("[1]", encoding="utf-8")
            self.assertIn("not a JSON object", w.problems(tmp, 2)[0])
            (tmp / "tools" / "py-test-weights.json").write_text("{", encoding="utf-8")
            self.assertIn("cannot read", w.problems(tmp, 2)[0])

    def test_cli_prints_shard_totals_and_exit_status(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = make_tree(Path(d), {"test_a": 10, "test_b": 10}, ["test_a", "test_b"])
            p = subprocess.run([sys.executable, str(ROOT / "tools" / "py_test_weights.py"), "--check",
                                "--root", str(tmp), "--shards", "2"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("shard 1/2: 10.0s", p.stdout)
            self.assertIn("shard 2/2: 10.0s", p.stdout)
            (tmp / "tests" / "test_new.py").write_text("", encoding="utf-8")
            p = subprocess.run([sys.executable, str(ROOT / "tools" / "py_test_weights.py"), "--check",
                                "--root", str(tmp), "--shards", "2"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("PY-TEST-WEIGHTS no weight for tests/test_new.py", p.stdout)

    def test_measure_times_each_module_and_writes_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = make_tree(Path(d), {}, [])
            for name in ("test_a", "test_b"):
                (tmp / "tests" / f"{name}.py").write_text(
                    "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        self.assertTrue(True)\n",
                    encoding="utf-8")
            weights = w.measure(tmp, 2)
            self.assertEqual(sorted(weights), ["test_a", "test_b"])
            self.assertEqual(json.loads((tmp / "tools" / "py-test-weights.json").read_text()), weights)
            self.assertTrue(all(isinstance(v, int) and v >= 1 for v in weights.values()))


class RepositoryWeightsTest(unittest.TestCase):
    def test_every_module_is_weighted_and_the_shards_are_balanced(self):
        self.assertEqual(w.problems(ROOT), [], "python3 tools/py_test_weights.py --measure")


if __name__ == "__main__":
    unittest.main()
