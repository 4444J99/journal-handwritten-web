"""tools/fresh_build_check.py on a small fixture repository (issue #678)."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import fresh_build_check as fb  # noqa: E402

BUILDER = '''import sys, pathlib
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True)
src = pathlib.Path("site")
for f in sorted(src.glob("*.txt")):
    (out / f.name).write_bytes(f.read_bytes())
%s
'''


class FixtureRepo(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        (self.repo / "site").mkdir(parents=True)
        (self.repo / "tools").mkdir()
        (self.repo / "site" / "a.txt").write_text("a\n")
        self.git("init", "-q")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=self.repo, check=True, capture_output=True)

    def commit(self, builder_tail="pass"):
        (self.repo / "tools" / "build_public.py").write_text(BUILDER % builder_tail)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "fixture")

    def run_check(self):
        return fb.check(self.repo)

    def test_reproducible_build_passes(self):
        self.commit()
        problems, d = self.run_check()
        self.assertEqual(problems, [])
        self.assertEqual(d["files"], 1)

    def test_untracked_file_the_build_reads_fails(self):
        self.commit()
        (self.repo / "site" / "untracked.txt").write_text("only here\n")
        problems, _ = self.run_check()
        self.assertTrue(any("untracked" in p and "untracked.txt" in p for p in problems), problems)

    def test_uncommitted_edit_fails(self):
        self.commit()
        (self.repo / "site" / "a.txt").write_text("changed\n")
        problems, _ = self.run_check()
        self.assertTrue(any("differs: a.txt" in p for p in problems), problems)

    def test_timestamp_in_output_fails(self):
        self.commit("import time\n(out / 'stamp.txt').write_text(str(time.time_ns()))")
        problems, _ = self.run_check()
        self.assertTrue(any("randomness" in p and "stamp.txt" in p for p in problems), problems)

    def test_absolute_path_in_output_fails(self):
        self.commit("(out / 'where.txt').write_text(str(pathlib.Path.cwd()))")
        problems, _ = self.run_check()
        self.assertTrue(any(p.startswith("absolute path in where.txt") for p in problems), problems)

    def test_missing_build_script_is_refused(self):
        self.commit()
        with self.assertRaises(fb.Refused):
            fb.check(self.repo, build="tools/nope.py")

    def test_bad_ref_is_refused(self):
        self.commit()
        with self.assertRaises(fb.Refused):
            fb.check(self.repo, ref="no-such-ref")

    def test_main_exit_codes(self):
        self.commit()
        self.assertEqual(fb.main(["--root", str(self.repo)]), 0)
        (self.repo / "site" / "x.txt").write_text("x\n")
        self.assertEqual(fb.main(["--root", str(self.repo)]), 1)
        self.assertEqual(fb.main(["--root", str(self.repo), "--build", "tools/nope.py"]), 2)

    def test_temporary_directory_is_removed(self):
        self.commit()
        before = set(Path(tempfile.gettempdir()).glob("fresh-build-*"))
        self.run_check()
        self.assertEqual(set(Path(tempfile.gettempdir()).glob("fresh-build-*")), before)


if __name__ == "__main__":
    unittest.main()
