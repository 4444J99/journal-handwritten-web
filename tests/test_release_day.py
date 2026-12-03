"""tools/release_day.py: the operator's daily facsimile run as one command (journal-handwritten-web #415).

Every test runs the tool from a temporary copy of the repository, so the real posting record,
edition and notebook map are never touched.
"""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"
# what the copy needs: the tools and every record they read; the large unrelated trees are left out
SKIP = {".git", ".venv", "node_modules", "audio_build", "playground", "production", "posts", "__pycache__"}
DAY = "2026-12-01"
PAGE = "diary2"      # the page after diary1 (posted 2026-11-30) in notebook order


def tree(*folders) -> dict:
    out = {}
    for f in folders:
        for p in sorted(Path(f).rglob("*")):
            if p.is_file():
                out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


class ReleaseDay(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.repo = base / "repo"
        shutil.copytree(ROOT, self.repo, ignore=lambda d, names: [n for n in names if n in SKIP])
        self.posts = base / "posts"
        self.vf = fp.Inputs(ROOT, None).vf(PAGE)

    def tearDown(self):
        self._tmp.cleanup()

    def run_day(self, *args):
        return subprocess.run([sys.executable, str(self.repo / "tools" / "release_day.py"), "--today", DAY,
                               "--out-root", str(self.posts), *map(str, args)],
                              capture_output=True, text=True, cwd=str(self.repo))

    def marked_package(self):
        """A real package for PAGE, built in the copy, with the author's POSTED marker."""
        d = self.posts / DAY / self.vf
        p = subprocess.run([sys.executable, str(self.repo / "tools" / "facsimile_post.py"), "page", PAGE,
                            "--date", DAY, "--out", str(d)], capture_output=True, text=True, cwd=str(self.repo))
        self.assertTrue((d / "manifest.json").is_file(), p.stderr)
        (d / "POSTED").write_text(DAY + "\n")
        return d

    def record(self):
        return json.loads((self.repo / "release" / "facsimile" / "posted.json").read_text())

    def watched(self):
        r = self.repo
        return tree(r / "release", r / "site" / "edition", r / "site" / "data", r / "docs" / "notebooks",
                    r / "manifest", self.posts)

    # ------------------------------------------------------------------ usage

    def test_pace_and_day_are_checked(self):
        for args in (("--per-day", 4), ("--per-day", 0), ("--today", "2026-13-01"), ("--today", "today"),
                     ("--db", self.repo / "no-such-export")):
            p = self.run_day(*args)
            self.assertEqual(p.returncode, 64, (args, p.stdout, p.stderr))

    # ------------------------------------------------------------------ dry run

    def test_dry_run_changes_nothing(self):
        self.marked_package()
        before = self.watched()
        p = self.run_day()
        self.assertEqual(self.watched(), before)
        self.assertIn("dry run", p.stdout)
        self.assertIn(f"would record  {self.vf}  {PAGE}  {DAY}", p.stdout)
        # it says what the refresh would change and what would be committed, without writing either
        self.assertIn("would change  docs/notebooks/C.md", p.stdout)
        # the reader's search index holds posted cards, so recording a page changes it too
        self.assertIn("would change  site/data/search.json", p.stdout)
        self.assertIn("with --write, to commit: git add release/facsimile/posted.json", p.stdout)
        self.assertNotIn(PAGE, self.record()["posted"])

    def test_dry_run_with_an_export_slates_without_building(self):
        before = self.watched()
        p = self.run_day("--db", DB)
        self.assertEqual(self.watched(), before)
        self.assertFalse(self.posts.exists())
        self.assertIn("would slate  " + DAY, p.stdout)
        summary = p.stdout.split("\nsummary\n", 1)[1]
        self.assertRegex(summary, r"slated today   [12]\n")
        self.assertIn(str(self.posts / DAY), summary)

    # ------------------------------------------------------------------ --write

    def test_write_records_a_marker_and_refreshes_the_map(self):
        self.marked_package()
        nb = self.repo / "docs" / "notebooks" / "C.md"
        map_before = nb.read_text()
        p = self.run_day("--write")
        self.assertEqual(self.record()["posted"].get(PAGE), DAY)
        self.assertIn(PAGE, self.record()["packages"])
        self.assertNotEqual(nb.read_text(), map_before)
        self.assertIn(f"posted {DAY}", nb.read_text())
        # the map is now current: its own check passes in the copy
        chk = subprocess.run([sys.executable, str(self.repo / "tools" / "notebook_map.py"), "--check"],
                             capture_output=True, text=True, cwd=str(self.repo))
        self.assertEqual(chk.returncode, 0, chk.stdout)
        # so is the search index, which now holds the recorded page's card
        chk = subprocess.run([sys.executable, str(self.repo / "tools" / "search_index.py"), "--check"],
                             capture_output=True, text=True, cwd=str(self.repo))
        self.assertEqual(chk.returncode, 0, chk.stdout)
        adds = [ln for ln in p.stdout.splitlines() if ln.strip().startswith("git add ")]
        self.assertEqual(len(adds), 1, p.stdout)
        files = adds[0].split()[2:]
        self.assertIn("release/facsimile/posted.json", files)
        self.assertIn("docs/notebooks/C.md", files)
        self.assertIn("site/data/search.json", files)
        for f in files:   # every listed file exists in the copy or is a shard check.py --write will write
            self.assertTrue((self.repo / f).exists() or f.startswith("manifest/"), f)
        site = [f for f in files if f.startswith("site/")]
        self.assertEqual(sorted(f for f in files if f.startswith("manifest/")),
                         sorted(f"manifest/{f}.sha256" for f in site))
        self.assertIn("check.py --write  " + ("needed" if site else "not needed"), p.stdout)
        # nothing was committed or posted: the release list is untouched
        self.assertEqual((self.repo / "release" / "public.json").read_bytes(),
                         (ROOT / "release" / "public.json").read_bytes())
        # a second run has nothing new to record and refreshes nothing
        again = self.run_day("--write")
        self.assertIn("nothing new to record", again.stdout)
        self.assertIn("nothing to commit", again.stdout)

    def test_a_refused_search_index_is_an_error_not_stale(self):
        # CodeRabbit 4778139976: search_index.py exits 2 on a refused card, which release_day reports as an error
        from unittest import mock
        import search_index
        import facsimile_post
        with mock.patch.object(search_index, "site_index", side_effect=facsimile_post.Refused("no id")):
            self.assertEqual(search_index.main(["--check"]), 2)
        import release_day
        proc = subprocess.CompletedProcess([], 2, "", "refused: no id")
        with mock.patch.object(release_day, "run_tool", return_value=proc):
            res = release_day.step_refresh(False, False, Path(self._tmp.name), Path(self._tmp.name) / "p.json")
        self.assertEqual(res["stale"], [])
        self.assertTrue(any(e.startswith("search index:") for e in res["errors"]), res)

    def test_no_export_slates_nothing(self):
        p = self.run_day("--write")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("no Studio export (--db): the lighter gate needs one; nothing slated", p.stdout)
        self.assertIn("slated today   0  (no Studio export: run with --db)", p.stdout)
        self.assertFalse(any(self.posts.glob(f"{DAY}/vf-*")))
        self.assertIn("nothing to commit", p.stdout)


if __name__ == "__main__":
    unittest.main()
