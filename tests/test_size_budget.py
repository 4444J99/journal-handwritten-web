"""size_budget: pass, growth breach, new large file, listed exception, --write, on a temporary git repository."""
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import size_budget as sb  # noqa: E402
sys.path.insert(0, str(ROOT / "tools"))


def run(root, *args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = sb.main([*args, "--root", str(root)])
    return rc, out.getvalue(), err.getvalue()


class Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "tools").mkdir()
        self.put("site/index.html", 100)
        self.put("site/img/a.jpg", 200)
        self.put("studio/s.html", 50)
        self.put("notes.txt", 10)
        rc, _, _ = run(self.root, "--write")
        assert rc == 0
        # a small cap so the fixture stays small
        d = json.loads((self.root / sb.BASELINE).read_text())
        d["cap_bytes"] = 1000
        (self.root / sb.BASELINE).write_text(json.dumps(d))

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, n):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * n)
        subprocess.run(["git", "-C", str(self.root), "add", rel], check=True)

    def baseline(self):
        return json.loads((self.root / sb.BASELINE).read_text())

    def test_pass_on_the_baseline_tree(self):
        rc, out, _ = run(self.root)
        self.assertEqual(rc, 0)
        self.assertIn("0 problem(s)", out)

    def test_totals(self):
        self.assertEqual(self.baseline()["totals"], {"site": 300, "studio": 50, "site/img": 200, "tracked": 360})

    def test_new_large_file_fails(self):
        self.put("site/img/big.jpg", 1001)
        rc, out, _ = run(self.root)
        self.assertEqual(rc, 1)
        self.assertIn("site/img/big.jpg", out)
        self.assertIn("new large file", out)

    def test_file_at_the_cap_is_fine(self):
        self.put("site/img/edge.jpg", 1000)
        # totals grow past 5% headroom here, so check the per-file rule directly
        problems, _ = sb.check(sb.tracked_sizes(self.root), dict(self.baseline(), totals={}))
        self.assertEqual(problems, [])

    def test_untracked_files_do_not_count(self):
        (self.root / "loose.bin").write_bytes(b"x" * 5000)
        self.assertEqual(run(self.root)[0], 0)

    def test_total_breach_and_headroom(self):
        self.put("notes2.txt", 10)  # tracked 370 vs 360 baseline: inside 5%
        self.assertEqual(run(self.root)[0], 0)
        self.put("site/more.txt", 100)
        rc, out, _ = run(self.root)
        self.assertEqual(rc, 1)
        self.assertIn("total tracked", out)

    def test_listed_exception_passes_and_growth_fails(self):
        self.put("site/img/big.jpg", 1500)
        rc, _, err = run(self.root, "--write")
        self.assertEqual(rc, 1)  # no reason given
        self.assertIn("site/img/big.jpg", err)
        self.assertEqual(run(self.root, "--write", "--reason", "an original scan")[0], 0)
        self.assertEqual(self.baseline()["large"]["site/img/big.jpg"], {"bytes": 1500, "reason": "an original scan"})
        d = self.baseline()
        d["cap_bytes"] = 1000
        (self.root / sb.BASELINE).write_text(json.dumps(d))
        self.assertEqual(run(self.root)[0], 0)
        self.put("site/img/big.jpg", 1600)
        rc, out, _ = run(self.root)
        self.assertEqual(rc, 1)
        self.assertIn("grew from 1500 to 1600", out)

    def test_listed_without_reason_fails_and_gone_file_is_a_note(self):
        d = self.baseline()
        d["large"] = {"site/img/a.jpg": {"bytes": 200, "reason": " "}, "gone.bin": {"bytes": 2000, "reason": "x"}}
        (self.root / sb.BASELINE).write_text(json.dumps(d))
        rc, out, _ = run(self.root)
        self.assertEqual(rc, 1)
        self.assertIn("without a reason", out)
        self.assertIn("note: gone.bin: listed but no longer tracked", out)

    def test_write_keeps_reasons_and_drops_gone_files(self):
        self.put("big.bin", 1500)
        run(self.root, "--write", "--reason", "first")
        d = self.baseline()
        d["cap_bytes"] = 1000
        (self.root / sb.BASELINE).write_text(json.dumps(d))
        run(self.root, "--write", "--reason", "second")
        self.assertEqual(self.baseline()["large"]["big.bin"]["reason"], "first")
        subprocess.run(["git", "-C", str(self.root), "rm", "-qf", "big.bin"], check=True)
        run(self.root, "--write")
        self.assertEqual(self.baseline()["large"], {})

    def test_write_lists_largest(self):
        self.assertEqual(self.baseline()["largest"][0], {"path": "site/img/a.jpg", "bytes": 200})
        self.assertLessEqual(len(self.baseline()["largest"]), sb.TOP_N)

    def test_report_never_fails(self):
        self.put("site/img/big.jpg", 2000)
        rc, out, _ = run(self.root, "--report")
        self.assertEqual(rc, 0)
        self.assertIn("NOT LISTED", out)
        self.assertIn("tracked", out)

    def test_missing_baseline_is_exit_2(self):
        (self.root / sb.BASELINE).unlink()
        self.assertEqual(run(self.root)[0], 2)

    def test_not_a_git_tree_is_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run(d)[0], 2)


class GateIntegration(unittest.TestCase):
    def test_any_changed_path_selects_the_check(self):
        import check as check_mod
        names = [c.name for c in check_mod.select_changed_checks(["playground/snapshots/x/img/a/k0.jpg"])]
        self.assertIn("size-budget", names)

    def test_broken_baseline_fails_the_gate_but_non_git_tree_skips(self):
        import check as check_mod
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "tools").mkdir()
            (root / "tools" / "size_budget.py").write_text("")
            (root / "tools" / "size-budget.json").write_text("{ not json")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(check_mod.run_size_budget(root), 1)
            self.assertIn("SIZE", out.getvalue())
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "tools").mkdir()
            (root / "tools" / "size_budget.py").write_text("")
            (root / "tools" / "size-budget.json").write_text("{}")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(check_mod.run_size_budget(root), 0)


class RealTree(unittest.TestCase):
    def test_committed_baseline_matches_today_tree(self):
        sizes = sb.tracked_sizes(ROOT)
        problems, _ = sb.check(sizes, sb.load_baseline(ROOT))
        self.assertEqual(problems, [])
        base = sb.load_baseline(ROOT)
        self.assertEqual(base["totals"]["site"] > 0, True)
        for path, entry in base["large"].items():
            self.assertTrue(entry["reason"].strip(), path)


if __name__ == "__main__":
    unittest.main()
