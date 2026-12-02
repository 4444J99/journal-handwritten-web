"""The sharded manifest (JHW #241): one manifest/<path>.sha256 per content file.

The point of the shards is that two independent content changes never collide in the
manifest, while tools/check.py stays exactly as strict as the single MANIFEST.sha256 was.
Each test builds a tiny repository in a temporary folder (a copy of tools/check.py and the
lint beside it plus the minimum site/ and studio/), so the real tree is never touched.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"


class ShardedManifestTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "tools").mkdir()
        for name in ("check.py", "silent_launch_lint.py"):
            shutil.copy2(TOOLS / name, self.root / "tools" / name)
        (self.root / "site" / "data").mkdir(parents=True)
        (self.root / "studio" / "data").mkdir(parents=True)
        (self.root / "site" / "index.html").write_text("<html>site</html>")
        (self.root / "site" / "data" / "j.json").write_text(json.dumps({"pages": [], "atlas": []}))
        (self.root / "site" / "data" / "notes.json").write_text("{}")
        (self.root / "site" / "data" / "pools.json").write_text("{}")
        (self.root / "studio" / "index.html").write_text("<html>studio</html>")
        (self.root / "studio" / "data" / "review.json").write_text(json.dumps({"pages": []}))
        self.assertEqual(self.check("--write").returncode, 0)

    def tearDown(self):
        self._tmp.cleanup()

    def check(self, *args, cwd=None):
        root = Path(cwd) if cwd else self.root
        return subprocess.run([sys.executable, str(root / "tools" / "check.py"), *args],
                              cwd=str(root), capture_output=True, text=True)

    def shard(self, rel, root=None):
        return (root or self.root) / "manifest" / (rel + ".sha256")

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false",
                               "-c", "core.excludesFile=" + os.devnull, *args],
                              cwd=str(cwd or self.root), capture_output=True, text=True)

    # --- layout -----------------------------------------------------------------------

    def test_one_shard_per_content_file_in_sha256sum_format(self):
        content = sorted(p.relative_to(self.root).as_posix()
                         for d in ("site", "studio") for p in (self.root / d).rglob("*") if p.is_file())
        shards = sorted(p.relative_to(self.root / "manifest").as_posix()[:-len(".sha256")]
                        for p in (self.root / "manifest").rglob("*") if p.is_file())
        self.assertEqual(shards, content)
        line = self.shard("site/index.html").read_text()
        digest, sep, rel = line.rstrip("\n").partition("  ")
        self.assertEqual((len(digest), sep, rel), (64, "  ", "site/index.html"))
        self.assertTrue(line.endswith("\n") and line.count("\n") == 1)
        self.assertFalse((self.root / "MANIFEST.sha256").exists())

    def test_one_content_change_touches_exactly_one_shard(self):
        before = {p: p.read_text() for p in (self.root / "manifest").rglob("*") if p.is_file()}
        (self.root / "site" / "data" / "notes.json").write_text('{"x": 1}')
        self.check("--write")
        after = {p: p.read_text() for p in (self.root / "manifest").rglob("*") if p.is_file()}
        self.assertEqual(set(before), set(after))
        self.assertEqual([p for p in after if after[p] != before[p]], [self.shard("site/data/notes.json")])

    def test_write_is_idempotent_and_leaves_unchanged_shards_alone(self):
        mtimes = {p: p.stat().st_mtime_ns for p in (self.root / "manifest").rglob("*") if p.is_file()}
        self.assertEqual(self.check("--write").returncode, 0)
        self.assertEqual(mtimes, {p: p.stat().st_mtime_ns for p in (self.root / "manifest").rglob("*") if p.is_file()})

    def test_write_removes_shards_of_deleted_files_and_empty_dirs(self):
        (self.root / "studio" / "extra").mkdir()
        (self.root / "studio" / "extra" / "a.txt").write_text("a")
        self.check("--write")
        self.assertTrue(self.shard("studio/extra/a.txt").is_file())
        shutil.rmtree(self.root / "studio" / "extra")
        self.assertEqual(self.check().returncode, 1)
        self.check("--write")
        self.assertFalse((self.root / "manifest" / "studio" / "extra").exists())
        self.assertEqual(self.check().returncode, 0)

    # --- strictness: everything the single file caught, and the new ways to cheat ------

    def test_deleted_shard_is_an_unmanifested_file(self):
        self.shard("site/data/pools.json").unlink()
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("NEW      site/data/pools.json", r.stdout)

    def test_shard_left_for_a_removed_file_is_gone(self):
        (self.root / "site" / "data" / "pools.json").unlink()
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("GONE     site/data/pools.json", r.stdout)

    def test_edited_content_without_write_is_changed(self):
        (self.root / "site" / "data" / "notes.json").write_text('{"edited": true}')
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("CHANGED  site/data/notes.json", r.stdout)

    def test_shard_naming_another_path_is_misfiled(self):
        good = self.shard("site/data/notes.json").read_text()
        self.shard("site/data/pools.json").write_text(good)
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("MISFILED manifest/site/data/pools.json.sha256", r.stdout)
        self.assertIn("NEW      site/data/pools.json", r.stdout)

    def test_malformed_shards_fail(self):
        digest = "0" * 64
        bad = {
            "no newline": f"{digest}  site/data/pools.json",
            "two lines": f"{digest}  site/data/pools.json\n{digest}  site/data/pools.json\n",
            "short digest": "abc  site/data/pools.json\n",
            "upper hex": f"{'A' * 64}  site/data/pools.json\n",
            "one space": f"{digest} site/data/pools.json\n",
            "empty": "",
        }
        for label, text in bad.items():
            with self.subTest(label):
                self.shard("site/data/pools.json").write_text(text)
                r = self.check()
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("MALFORMED manifest/site/data/pools.json.sha256", r.stdout)
        self.check("--write")
        self.assertEqual(self.check().returncode, 0)

    def test_stray_file_in_manifest_dir_fails_and_write_removes_it(self):
        (self.root / "manifest" / "notes.txt").write_text("hello")
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("STRAY    manifest/notes.txt", r.stdout)
        self.check("--write")
        self.assertFalse((self.root / "manifest" / "notes.txt").exists())
        self.assertEqual(self.check().returncode, 0)

    def test_legacy_single_file_fails_and_write_migrates(self):
        (self.root / "MANIFEST.sha256").write_text(self.shard("site/index.html").read_text())
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("LEGACY   MANIFEST.sha256", r.stdout)
        self.check("--write")
        self.assertFalse((self.root / "MANIFEST.sha256").exists())
        self.assertEqual(self.check().returncode, 0)

    def test_sha256sum_can_verify_the_shards_directly(self):
        if not shutil.which("sha256sum"):
            self.skipTest("sha256sum not installed")
        lines = "".join(p.read_text() for p in sorted((self.root / "manifest").rglob("*.sha256")))
        r = subprocess.run(["sha256sum", "-c", "--quiet", "-"], input=lines, cwd=str(self.root),
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    # --- the reason for the change: independent pull requests merge cleanly ------------

    def test_independent_branches_merge_without_manifest_conflict(self):
        if not shutil.which("git"):
            self.skipTest("git not installed")
        self.assertEqual(self.git("init", "-q").returncode, 0)
        (self.root / ".gitignore").write_text("__pycache__/\n")
        self.git("add", "-A")
        self.assertEqual(self.git("commit", "-qm", "base").returncode, 0)
        # Two branches each change a neighbouring content file and add a new file in the
        # same directory: in the single sorted MANIFEST.sha256 these are adjacent lines
        # and insertions at the same spot, which git cannot merge.
        self.git("checkout", "-qb", "a")
        (self.root / "site" / "data" / "notes.json").write_text('{"a": 1}')
        (self.root / "site" / "data" / "added-a.json").write_text("{}")
        self.check("--write")
        self.git("add", "-A")
        self.git("commit", "-qm", "a")
        self.git("checkout", "-q", "main")
        self.git("checkout", "-qb", "b")
        (self.root / "site" / "data" / "pools.json").write_text('{"b": 2}')
        (self.root / "site" / "data" / "added-b.json").write_text("{}")
        self.check("--write")
        self.git("add", "-A")
        self.git("commit", "-qm", "b")
        self.git("checkout", "-q", "main")
        self.assertEqual(self.git("merge", "-q", "a").returncode, 0)
        r = self.git("merge", "-q", "--no-edit", "b")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.git("status", "--porcelain").stdout, "")

    def test_same_file_changed_on_both_branches_still_conflicts(self):
        # The manifest must not hide a real collision: when the content conflicts,
        # so does its shard, and the check fails until the merge is resolved and rewritten.
        if not shutil.which("git"):
            self.skipTest("git not installed")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        for branch, text in (("a", '{"a": 1}'), ("b", '{"b": 2}')):
            self.git("checkout", "-q", "main")
            self.git("checkout", "-qb", branch)
            (self.root / "site" / "data" / "notes.json").write_text(text)
            self.check("--write")
            self.git("add", "-A")
            self.git("commit", "-qm", branch)
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "a")
        r = self.git("merge", "-q", "--no-edit", "b")
        self.assertNotEqual(r.returncode, 0)
        conflicted = set(self.git("diff", "--name-only", "--diff-filter=U").stdout.split())
        self.assertEqual(conflicted, {"site/data/notes.json", "manifest/site/data/notes.json.sha256"})


if __name__ == "__main__":
    unittest.main()
