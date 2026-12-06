"""py-tests is split into balanced parallel shards (#585): together they cover tests/ exactly once."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import ci_local  # noqa: E402

N = ci_local.PY_SHARDS


class Sharding(unittest.TestCase):
    def test_union_of_shards_is_full_discovery_exactly_once(self):
        mods = ci_local.py_modules(ROOT)
        self.assertGreater(len(mods), 50)
        shards = ci_local.shard_modules(mods, ci_local.module_weights(ROOT, mods), N)
        flat = [m for s in shards for m in s]
        self.assertEqual(sorted(flat), mods)
        self.assertEqual(len(flat), len(set(flat)), "a module sits in two shards")
        self.assertTrue(all(shards), "an empty shard wastes a job")

    def test_planned_commands_cover_every_module_once(self):
        mods = ci_local.py_modules(ROOT)
        seen = []
        for k in range(1, N + 1):
            cmd = dict((n, c) for n, c, _ in ci_local.plan(ROOT, sys.executable, (k, N)))["py-tests"]
            self.assertEqual(cmd[1], "-c")
            seen += cmd[4:]
        self.assertEqual(sorted(seen), mods)

    def test_nested_packages_are_included(self):
        # tests/e2e_witness is a package; `unittest discover` descends into it, so a shard must too (Codex P1 on #594)
        self.assertIn("e2e_witness.test_e2e_witness", ci_local.py_modules(ROOT))

    def test_py_modules_follows_discover_on_a_scratch_tree(self):
        with tempfile.TemporaryDirectory() as t:
            tests = Path(t) / "tests"
            for rel in ("test_a.py", "pkg/__init__.py", "pkg/test_b.py", "pkg/deep/__init__.py", "pkg/deep/test_c.py",
                        "loose/test_d.py", "pkg/helper.py", "pkg/deep/__init__.pyc"):
                (tests / rel).parent.mkdir(parents=True, exist_ok=True)
                (tests / rel).write_text("")
            self.assertEqual(ci_local.py_modules(Path(t)), ["pkg.deep.test_c", "pkg.test_b", "test_a"])

    def test_shards_load_the_same_tests_as_discover(self):
        def ids(suite):
            for t in suite:
                yield from ids(t) if isinstance(t, unittest.TestSuite) else [t.id()]
        tests_dir = str(ROOT / "tests")
        sys.path.insert(0, tests_dir)
        try:
            found = set(ids(unittest.TestLoader().discover(tests_dir, pattern="test_*.py", top_level_dir=tests_dir)))
            mods = ci_local.py_modules(ROOT)
            got = []
            for shard in ci_local.shard_modules(mods, ci_local.module_weights(ROOT, mods), N):
                got += list(ids(unittest.TestLoader().loadTestsFromNames(shard)))
        finally:
            sys.path.remove(tests_dir)
        self.assertEqual(len(got), len(set(got)))
        self.assertEqual(set(got), found)

    def test_split_is_deterministic_and_balanced(self):
        mods = ci_local.py_modules(ROOT)
        w = ci_local.module_weights(ROOT, mods)
        a = ci_local.shard_modules(mods, w, N)
        self.assertEqual(a, ci_local.shard_modules(list(reversed(mods)), w, N))
        loads = [sum(w[m] for m in s) for s in a]
        self.assertLessEqual(max(loads), min(loads) + max(w.values()))
        biggest = max(w.values())
        self.assertLessEqual(max(loads), max(sum(w.values()) / N * 1.25, biggest))

    def test_small_cases(self):
        self.assertEqual(ci_local.shard_modules(["b", "a", "c"], {"a": 5, "b": 1, "c": 1}, 2), [["a"], ["b", "c"]])
        self.assertEqual(ci_local.shard_modules([], {}, 3), [[], [], []])

    def test_unmeasured_module_still_gets_a_weight(self):
        w = ci_local.module_weights(ROOT, ["test_brand_new_file", "test_agents_md"])
        self.assertGreater(w["test_brand_new_file"], 0)

    def test_weights_file_names_only_existing_modules(self):
        # A new test file needs no entry (it weighs the median), but a deleted one must not linger.
        measured = json.loads((ROOT / "tools" / ci_local.WEIGHTS_FILE).read_text(encoding="utf-8"))
        stale = sorted(set(measured) - set(ci_local.py_modules(ROOT)))
        self.assertEqual(stale, [], "remove these from tools/py-test-weights.json")
        self.assertTrue(all(isinstance(v, (int, float)) and v > 0 for v in measured.values()))

    def test_parse_shard(self):
        self.assertEqual(ci_local.parse_shard("2/6"), (2, 6))
        for bad in ("0/6", "7/6", "a", "1/0", "", None, "1/6/6"):
            with self.assertRaises(ValueError, msg=bad):
                ci_local.parse_shard(bad)

    def test_bad_shard_is_refused(self):
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "ci_local.py"), "--only", "py-tests", "--shard", "9/6"],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("bad shard", p.stderr)

    def test_unsharded_plan_is_still_full_discovery(self):
        cmd = dict((n, c) for n, c, _ in ci_local.plan(ROOT, sys.executable))["py-tests"]
        self.assertIn("discover", cmd)

    def test_a_shard_runs_its_tests(self):
        p = subprocess.run([sys.executable, "-c", ci_local.SHARD_RUNNER, str(ROOT / "tests"), "test_agents_md"],
                           capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        self.assertRegex(p.stderr, r"Ran \d+ tests?")


class Workflow(unittest.TestCase):
    def test_matrix_matches_shard_count_and_flag(self):
        wf = yaml.load((ROOT / ".github" / "workflows" / "suites.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        job = wf["jobs"]["py-tests"]
        self.assertEqual(job["strategy"]["matrix"]["shard"], [str(i) for i in range(1, N + 1)])
        runs = "\n".join(s.get("run", "") for s in job["steps"])
        self.assertIn(f"--only py-tests --shard ${{{{ matrix.shard }}}}/{N}", runs)
        self.assertIn(f"/{N})", job["name"])
        self.assertEqual(len(re.findall(r"ci_local\.py --only", runs)), 1)


if __name__ == "__main__":
    unittest.main()
