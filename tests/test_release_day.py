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
import card_fields  # noqa: E402
import facsimile_post as fp  # noqa: E402

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"
# what the copy needs: the tools and every record they read; the large unrelated trees are left out
SKIP = {".git", ".venv", "node_modules", "audio_build", "playground", "production", "posts", "__pycache__"}
DAY = "2026-12-01"
import datetime as _dt
FUTURE = (_dt.date.today() + _dt.timedelta(days=400)).isoformat()   # always after the real day
def _first_unposted() -> str:
    """The first page in notebook order no record names: what the queue slates first."""
    rec = json.loads((ROOT / "release" / "facsimile" / "posted.json").read_text())
    named = set(rec.get("posted", {})) | set(rec.get("posted_ranges", {}))
    return next(p for p in fp.Inputs(ROOT, None).order if p not in named)


PAGE = _first_unposted()   # the page the queue slates first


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

    # ------------------------------------------------------------------ the posting record is sound (#557)

    def test_an_unsound_record_is_refused_before_anything_runs(self):
        path = self.repo / "release" / "facsimile" / "posted.json"
        good = path.read_text()
        for bad, why in (("{nope", "not valid JSON"),
                         ('{"posted": {"diary1": "2026-11-30", "diary1": "2026-11-30"}}', "appears twice"),
                         ('{"posted": {"diary1": "2026-11-30", "diary9999": "2026-12-01"}}', "not a page in the notebook order"),
                         ('{"posted": {"diary1": "2026-11-30", "diary2": "%s"}}' % FUTURE, "not yet released")):
            path.write_text(bad)
            for args in ((), ("--write",)):
                before = self.watched()
                p = self.run_day(*args)
                self.assertEqual(p.returncode, 64, (bad, p.stdout, p.stderr))
                self.assertIn("is not sound", p.stderr)
                self.assertIn(why, p.stderr)
                self.assertNotIn("1 posted sweep", p.stdout)
                self.assertEqual(self.watched(), before)
        path.write_text(good)
        p = self.run_day()   # without --db the queue cannot run (exit 2), but the record is accepted
        self.assertNotEqual(p.returncode, 64, p.stderr)
        self.assertNotIn("is not sound", p.stderr)

    def test_a_sweep_that_would_leave_the_record_unsound_is_not_kept(self):
        d = self.marked_package()
        (d / "POSTED").write_text(FUTURE + "\n")   # a marker dated after the run's day: an unreleased piece
        path = self.repo / "release" / "facsimile" / "posted.json"
        before = path.read_bytes()
        for args in ((), ("--write",)):
            p = self.run_day(*args)
            self.assertEqual(p.returncode, 64, (p.stdout, p.stderr))
            self.assertIn("not yet released", p.stderr)
            self.assertEqual(path.read_bytes(), before)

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
        # the runway (#520): reported in step 6 and in the summary, and the run still writes nothing
        self.assertRegex(summary, r"runway         \d+ ready, \d+/\d+/\d+ days at 1/2/3 a day")
        self.assertIn("\n6 queue runway\n", p.stdout)

    def test_without_an_export_the_runway_is_not_computed(self):
        p = self.run_day()
        self.assertIn("runway         not computed (no Studio export: run with --db)", p.stdout)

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


class SessionRecord(unittest.TestCase):
    """--record (#501): the day's docs/chats record and README row, written from the run's summary."""

    README = ("# Chat log\n\nIntro.\n\n| Date | Chat | Status |\n|---|---|---|\n"
              "| 2026-12-02 | [Older](2026-12-02-older.md) | done |\n"
              "| 2026-11-30 | [Oldest](2026-11-30-oldest.md) | done |\n\nAfter the table.\n")

    def setUp(self):
        import release_day
        self.rd = release_day
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.chats = base / "chats"
        self.chats.mkdir()
        (self.chats / "README.md").write_text(self.README)
        self.posts = (base / "posts").resolve()

    def tearDown(self):
        self._tmp.cleanup()

    def run_dict(self, day="2026-12-03", added=None, failing=()):
        slot = lambda d, i, pg: {"day": d, "id": i, "page": pg, "dir": str(self.posts / d / i)}
        queue = {"ran": True, "ok": True,
                 "slots": [slot(day, "vf-9003", "pageB"), slot(day, "vf-9004", "pageC"),
                           slot("2026-12-04", "vf-9005", "pageD")],
                 "skipped": [{"id": "vf-9002", "page": "pageA", "reason": "flagged page"},
                             {"id": "vf-9006", "page": "pageE",
                              "reason": "copied passage, held until the author clears it (Source, 'Title')"},
                             {"id": "vf-9007", "page": "pageF",
                              "reason": "lighter gate failed: exposure: whole-spread scan (two pages)"}],
                 "withdrawn": [],
                 "retired": [{"from": str(self.posts / "2026-12-02" / "vf-9003"),
                              "to": str(self.posts / "_superseded" / day / "2026-12-02" / "vf-9003")}]}
        return {"today": day, "per_day": 2, "queue": queue, "added": dict(added or {}),
                "vf": lambda pg: "vf-9001", "refresh": {"refreshed": False, "changed": [], "stale": [], "errors": []},
                "log": [], "batches": {}, "held": [("vf-9002", "pageA", "flagged page")],
                "failing": list(failing), "site_changed": False, "to_add": []}

    def save(self, run, write=True):
        return self.rd.save_record(self.chats, run, self.posts, write)

    def test_first_run_writes_the_record_and_one_row(self):
        res = self.save(self.run_dict())
        self.assertEqual(res["changed"], ["docs/chats/2026-12-03-release-day-run.md", "docs/chats/README.md"])
        text = (self.chats / "2026-12-03-release-day-run.md").read_text()
        for head in ("## Produced", "## Author decisions", "## Plan / next steps", "## Status"):
            self.assertIn(head, text)
        self.assertLess(text.index("## Produced"), text.index("## Author decisions"))
        self.assertLess(text.index("## Plan / next steps"), text.index("## Status"))
        # only what the author stated goes under Author decisions: the tool states nothing
        decisions = text.split("## Author decisions", 1)[1].split("##", 1)[0].strip()
        self.assertEqual(decisions, "None stated in this session.")
        self.assertIn("`vf-9003` (`pageB`) in `POSTS/2026-12-03/vf-9003`", text)
        self.assertIn("Held: `vf-9002` (`pageA`), flagged page.", text)
        # a copied passage is held by kind; its source is not named in the public record
        self.assertIn("Held: `vf-9006` (`pageE`), copied passage, held until the author clears it.", text)
        self.assertNotIn("Title", text)
        # any other reason, a failed check's detail included, is kept whole
        self.assertIn("Held: `vf-9007` (`pageF`), lighter gate failed: exposure: whole-spread scan (two pages).", text)
        # no local path reaches the public repository
        self.assertNotIn(str(self.posts), text)
        self.assertNotIn(str(ROOT), text)
        readme = (self.chats / "README.md").read_text().splitlines()
        rows = [ln for ln in readme if "2026-12-03-release-day-run.md" in ln]
        self.assertEqual(len(rows), 1)
        # newest first: above the 12-02 row, inside the table
        self.assertEqual(readme.index(rows[0]), readme.index("|---|---|---|") + 1)
        self.assertIn("today `vf-9003`, `vf-9004`; 1 slated after today; held 1; failing 0.", rows[0])
        self.assertTrue((self.chats / "README.md").read_text().endswith("After the table.\n"))

    def test_failure_diagnostics_name_no_source_and_no_local_path(self):
        run = self.run_dict(failing=[
            "batch batch-1: post 1: pageE: copied passage, held until the author clears it (Source, 'Title')",
            "batch batch-1: invalid export: --db /tmp/some dir/export.json is not a Studio export",
            f"queue: refused: cannot read {self.posts}/2026-12-03/vf-9003/post.json"])
        run["queue"] = {**run["queue"], "ran": False, "why": "no export at /var/tmp/x/studio-db.json"}
        self.save(run)
        text = (self.chats / "2026-12-03-release-day-run.md").read_text()
        self.assertNotIn("Title", text)
        self.assertNotIn("/tmp", text)
        self.assertNotIn("/var", text)
        self.assertNotIn(str(self.posts), text)
        self.assertIn("copied passage, held until the author clears it", text)
        self.assertIn("Queue: not built (no export at studio-db.json)", text)
        self.assertIn("POSTS/2026-12-03/vf-9003/post.json", text)

    def test_a_carried_site_change_with_an_old_shard_is_still_pending(self):
        rel = "site/data/cards.json"
        shard = ROOT / "manifest" / f"{rel}.sha256"
        good = shard.read_text()
        self.assertEqual(self.rd.stale_site_files([rel, "docs/x.md"]), [])
        try:
            shard.write_text("0" * 64 + f"  {rel}\n")
            self.assertEqual(self.rd.stale_site_files([rel, "docs/x.md"]), [rel])
        finally:
            shard.write_text(good)

    def test_rerun_updates_rather_than_duplicates(self):
        self.save(self.run_dict())
        res = self.save(self.run_dict(added={"pageZ": "2026-12-03"}, failing=["posting log: x"]))
        self.assertEqual(sorted(res["changed"]),
                         ["docs/chats/2026-12-03-release-day-run.md", "docs/chats/README.md"])
        self.assertEqual(sorted(p.name for p in self.chats.iterdir()),
                         ["2026-12-03-release-day-run.md", "README.md"])
        readme = (self.chats / "README.md").read_text()
        self.assertEqual(readme.count("2026-12-03-release-day-run.md"), 1)
        self.assertIn("recorded 1;", readme)
        text = (self.chats / "2026-12-03-release-day-run.md").read_text()
        self.assertIn("recorded `vf-9001` (`pageZ`, 2026-12-03)", text)
        self.assertIn("Failing steps: 1: posting log: x.", text)

    def test_a_later_run_the_same_day_keeps_what_an_earlier_one_recorded(self):
        # the second run finds nothing new (posted.json already holds the page); the record must still say it
        first = self.run_dict(added={"pageZ": "2026-12-03"})
        first["to_add"] = ["release/facsimile/posted.json"]
        self.save(first)
        res = self.save(self.run_dict())
        self.assertEqual(res["carried"], ["release/facsimile/posted.json"])
        text = (self.chats / "2026-12-03-release-day-run.md").read_text()
        self.assertIn("recorded `vf-9001` (`pageZ`, 2026-12-03)", text)
        self.assertIn("`release/facsimile/posted.json`", text)
        self.assertIn("recorded 1;", (self.chats / "README.md").read_text())
        self.assertEqual(self.save(self.run_dict())["changed"], [])

    def test_a_no_change_rerun_writes_nothing(self):
        self.save(self.run_dict())
        rec, readme = self.chats / "2026-12-03-release-day-run.md", self.chats / "README.md"
        before = (rec.read_bytes(), readme.read_bytes(), rec.stat().st_mtime_ns, readme.stat().st_mtime_ns)
        res = self.save(self.run_dict())
        self.assertEqual(res["changed"], [])
        self.assertEqual(before, (rec.read_bytes(), readme.read_bytes(),
                                  rec.stat().st_mtime_ns, readme.stat().st_mtime_ns))

    def test_dry_run_writes_nothing_but_returns_the_text(self):
        res = self.save(self.run_dict(), write=False)
        self.assertEqual(len(res["changed"]), 2)
        self.assertIn("# Daily facsimile run, 2026-12-03", res["text"])
        self.assertFalse((self.chats / "2026-12-03-release-day-run.md").exists())
        self.assertEqual((self.chats / "README.md").read_text(), self.README)

    def test_operator_lines_survive_a_rerun(self):
        self.save(self.run_dict())
        rec = self.chats / "2026-12-03-release-day-run.md"
        block = "<!-- operator lines -->\n- A current Studio export: 3 documents.\n<!-- /operator lines -->"
        rec.write_text(rec.read_text().replace("\n## Author decisions", block + "\n\n## Author decisions", 1))
        self.save(self.run_dict(added={"pageZ": "2026-12-03"}))
        text = rec.read_text()
        self.assertIn(block, text)
        self.assertLess(text.index(block), text.index("## Author decisions"))

    def test_the_next_step_line_names_no_publishing_route(self):
        # a built queue says nothing about who publishes or by which route (journal #849)
        text, _ = self.rd.render_record(self.run_dict(), self.posts)
        plan = text.split("## Plan / next steps", 1)[1].split("## Status", 1)[0]
        self.assertNotIn("The author posts", plan)
        self.assertIn("does not show that anything is posted", plan)

    def test_a_hand_written_record_is_left_alone(self):
        rec = self.chats / "2026-12-03-release-day-run.md"
        rec.write_text("# Daily facsimile run, 2026-12-03\n\nWritten by hand.\n")
        res = self.save(self.run_dict())
        self.assertEqual(res["changed"], [])
        self.assertIn("not written by --record", res["skipped"])
        self.assertEqual(rec.read_text(), "# Daily facsimile run, 2026-12-03\n\nWritten by hand.\n")
        self.assertEqual((self.chats / "README.md").read_text(), self.README)

    def test_only_its_own_row_is_replaced(self):
        other = ("| 2026-12-03 | [Notes](2026-12-03-notes.md) | mentions "
                 "[the run](2026-12-03-release-day-run.md) |")
        (self.chats / "README.md").write_text(self.README.replace("|---|---|---|\n", "|---|---|---|\n" + other + "\n"))
        self.save(self.run_dict())
        self.save(self.run_dict(added={"pageZ": "2026-12-03"}))
        readme = (self.chats / "README.md").read_text()
        self.assertIn(other, readme)
        self.assertEqual(readme.count("[Daily facsimile run](2026-12-03-release-day-run.md)"), 1)

    def test_same_run_same_bytes(self):
        a = self.rd.render_record(self.run_dict(), self.posts)
        b = self.rd.render_record(self.run_dict(), self.posts)
        self.assertEqual(a, b)

    def test_a_readme_without_a_table_is_refused(self):
        (self.chats / "README.md").write_text("# Chat log\n\nNo table.\n")
        with self.assertRaises(ValueError):
            self.save(self.run_dict())
        self.assertFalse((self.chats / "2026-12-03-release-day-run.md").exists())

    def test_the_command_writes_and_lists_the_record(self):
        # end to end in a copy of the repository: --write --record adds both files to the git add list
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            shutil.copytree(ROOT, repo, ignore=lambda d, names: [n for n in names if n in SKIP])
            posts = Path(tmp) / "posts"
            run = lambda *a: subprocess.run([sys.executable, str(repo / "tools" / "release_day.py"), "--today", DAY,
                                             "--out-root", str(posts), "--db", DB, *a],
                                            capture_output=True, text=True, cwd=str(repo))
            dry = run("--record")
            self.assertIn(f"would write  docs/chats/{DAY}-release-day-run.md", dry.stdout)
            self.assertFalse((repo / "docs" / "chats" / f"{DAY}-release-day-run.md").exists())
            p = run("--write", "--record")
            rec = repo / "docs" / "chats" / f"{DAY}-release-day-run.md"
            self.assertTrue(rec.is_file(), p.stdout + p.stderr)
            self.assertNotIn(str(posts), rec.read_text())
            self.assertNotIn(tmp, rec.read_text())
            adds = [ln for ln in p.stdout.splitlines() if ln.strip().startswith("git add ")]
            self.assertEqual(len(adds), 1, p.stdout)
            self.assertIn(f"docs/chats/{DAY}-release-day-run.md", adds[0].split())
            self.assertIn("docs/chats/README.md", adds[0].split())
            again = run("--write", "--record")
            self.assertIn("up to date: nothing written", again.stdout)
            self.assertIn("nothing to commit", again.stdout)

    def test_a_rerun_after_a_real_sweep_keeps_the_recorded_page(self):
        # end to end: run 1 records a POSTED marker; run 2 the same day has nothing new to record
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            shutil.copytree(ROOT, repo, ignore=lambda d, names: [n for n in names if n in SKIP])
            git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                            cwd=str(repo), capture_output=True, text=True)
            git("init", "-q"); git("add", "-A"); git("commit", "-q", "-m", "base")
            posts = Path(tmp) / "posts"
            vf = fp.Inputs(ROOT, None).vf(PAGE)
            d = posts / DAY / vf
            subprocess.run([sys.executable, str(repo / "tools" / "facsimile_post.py"), "page", PAGE, "--date", DAY,
                            "--out", str(d)], capture_output=True, text=True, cwd=str(repo))
            (d / "POSTED").write_text(DAY + "\n")
            run = lambda: subprocess.run([sys.executable, str(repo / "tools" / "release_day.py"), "--today", DAY,
                                          "--out-root", str(posts), "--write", "--record"],
                                         capture_output=True, text=True, cwd=str(repo))
            run()
            rec = repo / "docs" / "chats" / f"{DAY}-release-day-run.md"
            first = rec.read_text()
            self.assertIn(f"recorded `{vf}` (`{PAGE}`, {DAY})", first)
            second = run()
            self.assertIn("nothing new to record", second.stdout)
            self.assertIn(f"recorded `{vf}` (`{PAGE}`, {DAY})", rec.read_text())
            self.assertIn("`release/facsimile/posted.json`", rec.read_text())
            adds = [ln for ln in second.stdout.splitlines() if ln.strip().startswith("git add ")]
            self.assertEqual(len(adds), 1, second.stdout)
            self.assertIn("release/facsimile/posted.json", adds[0].split())
            # the record and README row are still uncommitted: the rerun stages them too, and the
            # carried site change still needs its manifest refresh first
            self.assertIn(f"docs/chats/{DAY}-release-day-run.md", adds[0].split())
            self.assertIn("docs/chats/README.md", adds[0].split())
            self.assertIn("python3 tools/check.py --write", second.stdout)




def printed_summary(text: str) -> dict:
    """The printed summary block, read back into the shape --json writes (#521)."""
    block = text.split("\nsummary\n", 1)[1].split("\n\n", 1)[0].split("\n")
    out, key = {"recorded": [], "slated_today": [], "held": [], "failing": []}, None
    names = {"recorded": "recorded", "slated today": "slated_today", "held": "held", "failing": "failing"}
    for ln in block:
        if ln.startswith("    "):
            row = ln.strip()
            if key == "recorded":
                i, page, date = row.split()
                out[key].append({"id": i, "page": page, "date": date})
            elif key == "slated_today":
                i, page, d = row.split(None, 2)
                out[key].append({"id": i, "page": page, "dir": d})
            elif key == "held":
                i, page, reason = row.split(None, 2)
                out[key].append({"id": i, "page": page, "reason": reason})
            else:
                step, _, msg = row.partition(": ")
                out[key].append({"step": step, "message": msg})
            continue
        head = ln.strip()
        for label, k in names.items():
            if head.startswith(label + " ") and head[len(label):].strip().split(" ")[0].isdigit():
                key = k
                break
        else:
            key = None
            if head.startswith("runway "):
                r = head[len("runway"):].strip()
                out["runway"] = None if r.startswith("not computed") else r
            elif head.startswith("check.py --write"):
                out["check_py_write_needed"] = head[len("check.py --write"):].strip().startswith("needed")
    return out


class JsonSummary(unittest.TestCase):
    """--json PATH (#521): the printed summary as stable JSON; the printed text is unchanged."""
    setUp, tearDown, run_day = ReleaseDay.setUp, ReleaseDay.tearDown, ReleaseDay.run_day
    marked_package, watched = ReleaseDay.marked_package, ReleaseDay.watched

    def run_json(self, *args, name="summary.json"):
        path = Path(self._tmp.name) / name
        p = self.run_day("--json", path, *args)
        self.assertTrue(path.is_file(), p.stdout + p.stderr)
        return p, json.loads(path.read_text(encoding="utf-8"))

    def schema_problems(self, doc):
        schema = json.loads((ROOT / "schemas" / "release-day-summary.schema.json").read_text(encoding="utf-8"))
        return card_fields.check(doc, schema, "summary")

    def assert_mirrors(self, p, doc):
        self.assertEqual(self.schema_problems(doc), [])
        want = printed_summary(p.stdout)
        for k, v in want.items():
            self.assertEqual(doc[k], v, k)
        self.assertEqual(doc["exit_code"], p.returncode)

    def test_a_recorded_day_equals_the_printed_summary(self):
        self.marked_package()
        p, doc = self.run_json("--db", DB)
        self.assertEqual(doc["recorded"], [{"id": self.vf, "page": PAGE, "date": DAY}])
        self.assertEqual(doc["day"], DAY)
        self.assertEqual(doc["pace"], 2)
        self.assertFalse(doc["write"])
        self.assertIn("release/facsimile/posted.json", doc["git_add"])
        self.assertIn(" ".join(["git add", *doc["git_add"]]), p.stdout)
        self.assertEqual(doc["check_py_write_needed"], any(f.startswith("site/") for f in doc["git_add"]))
        self.assert_mirrors(p, doc)

    def test_a_written_recorded_day(self):
        self.marked_package()
        p, doc = self.run_json("--db", DB, "--write")
        self.assertTrue(doc["write"])
        self.assertEqual([r["page"] for r in doc["recorded"]], [PAGE])
        self.assertTrue(doc["check_py_write_needed"])
        self.assertIn(f"manifest/site/data/search.json.sha256", doc["git_add"])
        self.assertIn(" ".join(["git add", *doc["git_add"]]), p.stdout)
        self.assert_mirrors(p, doc)

    def test_a_held_day_equals_the_printed_summary(self):
        # the tool runs as a subprocess: a copy with no rulings file is where every hold stands
        (self.repo / "release" / "facsimile" / "rulings.json").unlink()
        # Start the queue where it stood on DAY. Each later recorded post pushes a held queue further
        # through the notebook, onto pages whose text is newer than the fixture export (refused as stale).
        posted = self.repo / "release" / "facsimile" / "posted.json"
        record = json.loads(posted.read_text(encoding="utf-8"))
        record["posted"] = {page: day for page, day in record["posted"].items() if day <= DAY}
        ranges = record.get("posted_ranges", {})
        record["posted_ranges"] = {page: r for page, r in ranges.items() if r["start"] <= DAY}
        kept = set(record["posted"]) | set(record["posted_ranges"])
        record["packages"] = {page: f for page, f in record.get("packages", {}).items() if page in kept}
        posted.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        # the committed edition, search index and notebook map follow the ruling and the full record;
        # rewrite the copy's to match (the search index reads the edition, so the order matters)
        for script in ("build_edition.py", "search_index.py", "notebook_map.py"):
            m = subprocess.run([sys.executable, str(self.repo / "tools" / script), "--write"],
                               capture_output=True, text=True, cwd=str(self.repo))
            self.assertEqual(m.returncode, 0, m.stderr)
        p, doc = self.run_json("--db", DB)
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertTrue(doc["held"], "the fixture export holds at least one page")
        self.assertTrue(doc["slated_today"])
        for h in doc["held"]:
            self.assertEqual(set(h), {"id", "page", "reason"})
        self.assertIsInstance(doc["runway"], str)
        self.assertEqual(doc["failing"], [])
        self.assertEqual(doc["exit_code"], 0)
        self.assert_mirrors(p, doc)

    def test_a_ruled_day_holds_no_page(self):
        p, doc = self.run_json("--db", DB)
        self.assertEqual(p.returncode, 0, p.stdout)
        # The standing ruling holds no flagged or copied-passage page; a page can still fail the lighter
        # gate (spread 25, vf-0046/0047, is a whole two-page scan and fails exposure).
        self.assertEqual([h for h in doc["held"] if not h["reason"].startswith("lighter gate failed")], [])
        self.assertTrue(doc["slated_today"])
        self.assertEqual(doc["failing"], [])
        self.assert_mirrors(p, doc)

    def test_a_failing_step_equals_the_printed_summary(self):
        # no export: the queue is not run and nothing is slated
        p, doc = self.run_json()
        self.assertEqual(p.returncode, 2)
        self.assertEqual(doc["exit_code"], 2)
        self.assertEqual([f["step"] for f in doc["failing"]], ["queue"])
        self.assertEqual(doc["slated_today"], [])
        self.assertIsNone(doc["runway"])
        self.assert_mirrors(p, doc)
        # a failing hand-off batch is a step of its own
        bad = self.posts / "batch-bad"
        bad.mkdir(parents=True)
        (bad / "batch.json").write_text("{}")
        p, doc = self.run_json("--db", DB, name="second.json")
        self.assertEqual(p.returncode, 2, p.stdout)
        self.assertIn("batch batch-bad", [f["step"] for f in doc["failing"]])
        self.assert_mirrors(p, doc)

    def test_the_printed_output_is_unchanged_by_json(self):
        plain = self.run_day("--db", DB)
        p, _ = self.run_json("--db", DB)
        norm = lambda t: t.replace(str(self.posts), "POSTS")
        self.assertEqual(norm(p.stdout), norm(plain.stdout))
        self.assertEqual(p.stderr, plain.stderr)

    def test_dash_writes_the_json_to_stdout_and_the_text_to_stderr(self):
        p = self.run_day("--db", DB, "--json", "-")
        doc = json.loads(p.stdout)
        self.assertEqual(self.schema_problems(doc), [])
        self.assertIn("\nsummary\n", p.stderr)
        self.assertEqual(doc["exit_code"], p.returncode)

    def test_json_changes_nothing_else(self):
        before = self.watched()
        self.run_json("--db", DB)
        self.assertEqual(self.watched(), before)

    def test_a_missing_folder_is_a_usage_error(self):
        p = self.run_day("--json", Path(self._tmp.name) / "none" / "x.json")
        self.assertEqual(p.returncode, 64)
        self.assertIn("does not exist", p.stderr)

    def test_a_usage_error_writes_no_json(self):
        path = Path(self._tmp.name) / "u.json"
        p = self.run_day("--per-day", 4, "--json", path)
        self.assertEqual(p.returncode, 64)
        self.assertFalse(path.exists())

    def test_the_schema_rejects_a_wrong_document(self):
        _, doc = self.run_json("--db", DB)
        bad = dict(doc, extra=1)
        del bad["held"]
        self.assertEqual(sorted(self.schema_problems(bad)), ["summary: missing held", "summary: unexpected extra"])
        self.assertTrue(self.schema_problems(dict(doc, exit_code=1)))
        self.assertTrue(self.schema_problems(dict(doc, failing=[{"step": "queue"}])))


if __name__ == "__main__":
    unittest.main()
