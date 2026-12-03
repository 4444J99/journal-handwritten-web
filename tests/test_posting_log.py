"""The facsimile posting log: report, dashboard and the slot / rebuild check (journal-handwritten-web #250)."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402
import posting_log as log  # noqa: E402


sys.path.insert(0, str(Path(__file__).resolve().parent))
import posted_isolation  # noqa: E402


def setUpModule():
    posted_isolation.isolate()   # these tests were written for an empty posting log (#253)


def tearDownModule():
    posted_isolation.restore()

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"


class Base(unittest.TestCase):
    """A private root holding posted.json, and a queue of four packages built once and copied per test."""

    @classmethod
    def setUpClass(cls):
        cls.inp = fp.Inputs(ROOT, DB)
        cls.order = cls.inp.order
        # diary2 holds a copied passage: the author's clearance (#409) keeps it in these queues
        cls.inp.db.setdefault("decisions", {})["quoted-diary2"] = {"choice": "post"}
        cls.cache = tempfile.TemporaryDirectory()
        cls.built = Path(cls.cache.name) / "posts"
        cls.queued = fp.queue(cls.inp, "2026-12-01", 2, 4, cls.built)

    @classmethod
    def tearDownClass(cls):
        cls.cache.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "release" / "facsimile").mkdir(parents=True)
        self.write_record({})
        self.out = self.root / "posts"
        shutil.copytree(self.built, self.out)

    def tearDown(self):
        self.tmp.cleanup()

    def write_record(self, posted, packages=None):
        doc = {"_doc": "test", "posted": posted}
        if packages is not None:
            doc["packages"] = packages
        (self.root / "release" / "facsimile" / "posted.json").write_text(json.dumps(doc))

    def record(self):
        return json.loads((self.root / "release" / "facsimile" / "posted.json").read_text())

    def check(self, per_day=2):
        return log.check(self.root, self.out, per_day, self.order)

    def summary(self, today="2026-12-01", per_day=2, days=14):
        return log.summary(self.root, self.out, today, per_day, days, self.inp.vf, self.order)

    def slot_dir(self, n):
        s = self.queued["slots"][n]
        return self.out / s["day"] / s["id"]


class Queue(Base):
    def test_queue_numbers_each_days_places(self):
        self.assertEqual([(s["day"], s["slot"]) for s in self.queued["slots"]],
                         [("2026-12-01", 1), ("2026-12-01", 2), ("2026-12-02", 1), ("2026-12-02", 2)])

    def test_a_clean_queue_passes(self):
        self.assertEqual(self.check(), [])

    def test_check_with_no_packages_folder_reads_only_the_record(self):
        self.assertEqual(log.check(self.root, self.root / "none", 2, self.order), [])
        s = log.summary(self.root, self.root / "none", "2026-12-01", 2, 14, self.inp.vf, self.order)
        self.assertFalse(s["packages_folder"])
        self.assertEqual(s["open_slots"], 28)
        self.assertIn("no packages folder", log.report_text(s))

    def test_pace_is_one_or_two(self):
        for bad in (0, 4):   # 3 is one set of three (#253)
            with self.assertRaises(ValueError):
                self.check(bad)
        with self.assertRaises(ValueError):
            self.summary(days=0)
        with self.assertRaises(ValueError):
            self.summary(today="12/01")


class Slots(Base):
    def test_two_packages_in_one_place_at_pace_one(self):
        f = self.check(per_day=1)
        self.assertEqual(len([x for x in f if x.startswith("slot: 2026-12-01")]), 1)
        self.assertEqual(len([x for x in f if x.startswith("slot: 2026-12-02")]), 1)

    def test_a_third_package_on_a_day(self):
        fp.build(self.inp, "diary4", "2026-12-01", self.out / "2026-12-01" / self.inp.vf("diary4"))
        f = self.check()
        self.assertTrue(any(x.startswith("slot: 2026-12-01 has 3 packages for 2") for x in f), f)
        self.assertIn("OVER by 1", log.report_text(self.summary()))

    def test_a_post_recorded_on_a_full_day_takes_a_place(self):
        self.write_record({"diary9": "2026-12-02"})
        f = self.check()
        self.assertTrue(any(x.startswith("slot: 2026-12-02 has 3") for x in f), f)

    def test_history_with_more_posts_than_the_pace_is_not_a_collision(self):
        self.write_record({"diary8": "2026-11-20", "diary9": "2026-11-20", "diary10": "2026-11-20"})
        self.assertEqual(self.check(), [])

    def test_the_same_page_in_two_dated_folders(self):
        src = self.slot_dir(0)
        shutil.copytree(src, self.out / "2026-12-05" / src.name)
        f = self.check()
        self.assertTrue(any(x.startswith("slot: diary1 (vf-0001) is slated more than once") for x in f), f)

    def test_a_package_that_failed_the_gate_takes_no_place(self):
        m = json.loads((self.slot_dir(0) / "manifest.json").read_text())
        m["gate"] = "fail"
        (self.slot_dir(0) / "manifest.json").write_text(json.dumps(m))
        fp.build(self.inp, "diary4", "2026-12-01", self.out / "2026-12-01" / self.inp.vf("diary4"))
        self.assertEqual(self.check(), [])
        s = self.summary()
        self.assertEqual([h["id"] for h in s["held"]], ["vf-0001"])

    def test_retired_packages_take_no_place(self):
        fp.queue(self.inp, "2026-12-02", 2, 4, self.out)   # the schedule slips a day
        self.assertEqual(self.check(), [])
        self.assertGreater(self.summary()["retired"], 0)

    def test_a_retired_package_that_went_up_takes_its_place(self):
        # #265: a package posted and later moved to _superseded/ still took a place on the day it went up
        src = self.slot_dir(0)
        (src / "POSTED").write_text("2026-12-02\n")
        dest = self.out / "_superseded" / "2026-12-01" / src.parent.name / src.name
        dest.parent.mkdir(parents=True)
        shutil.move(str(src), str(dest))
        f = self.check()
        self.assertTrue(any(x.startswith("slot: 2026-12-02 has 3 packages for 2") for x in f), f)

    def test_a_live_package_for_a_page_marked_in_a_retired_folder_takes_no_second_place(self):
        # CodeRabbit 4777322772: the retired marker supplies the page's one (posted) place
        src = self.slot_dir(0)
        dest = self.out / "_superseded" / "2026-12-01" / src.parent.name / src.name
        dest.parent.mkdir(parents=True)
        shutil.copytree(src, dest)
        (dest / "POSTED").write_text("2026-12-01\n")
        shutil.rmtree(self.slot_dir(1))   # leave the page alone on its day
        f = [x for x in self.check(per_day=1) if x.startswith("slot: 2026-12-01")]
        self.assertEqual(f, [])

    def test_a_held_package_outside_the_window_is_still_held(self):
        # #265: a package that failed the gate is listed as held whatever its day, not only inside the window
        d = self.slot_dir(2)   # 2026-12-02
        m = json.loads((d / "manifest.json").read_text())
        m["gate"] = "fail"
        (d / "manifest.json").write_text(json.dumps(m))
        for today, days in (("2026-12-03", 3), ("2026-11-20", 1)):   # its day is behind, then beyond the window
            s = self.summary(today=today, days=days)
            self.assertEqual([(h["day"], h["id"]) for h in s["held"]], [("2026-12-02", "vf-0003")], today)
        # a held page that went up is no longer held
        self.write_record({s["held"][0]["page"]: "2026-12-02"})
        self.assertEqual(self.summary(today="2026-12-03", days=3)["held"], [])


    def test_a_fingerprint_without_a_folder_is_reported_not_a_crash(self):
        # Codex 4756321597 (#265): {"packages": {page: {}}} with a live, unmarked package for that page
        page = self.queued["slots"][0]["page"]
        self.write_record({}, packages={page: {}})
        f = self.check()
        self.assertTrue(any(x.startswith("record:") for x in f), f)
        self.assertFalse(any(x.startswith("rebuilt:") for x in f), f)


class Rebuilt(Base):
    def test_build_refuses_a_folder_marked_posted(self):
        (self.slot_dir(0) / "POSTED").write_text("2026-12-01\n")
        with self.assertRaises(fp.Refused):
            fp.build(self.inp, "diary1", "2026-12-01", self.slot_dir(0))

    def test_recording_a_marker_keeps_a_fingerprint(self):
        (self.slot_dir(0) / "POSTED").write_text("2026-12-01\n")
        self.assertEqual(fp.record_posted(self.root, self.out, order=self.order), {"diary1": "2026-12-01"})
        doc = self.record()
        self.assertEqual(doc["_doc"], "test")
        self.assertEqual(doc["packages"]["diary1"]["dir"], "2026-12-01/vf-0001")
        self.assertRegex(doc["packages"]["diary1"]["manifest"], r"^[0-9a-f]{64}$")
        self.assertEqual(self.check(), [])

    def test_the_authors_word_fingerprints_the_one_live_package(self):
        fp.record_posted(self.root, self.out, "diary2", "2026-12-01", self.order)
        self.assertEqual(self.record()["packages"]["diary2"]["dir"], "2026-12-01/vf-0002")
        self.assertEqual(self.check(), [])

    def test_rebuilding_a_posted_package_in_place_is_caught(self):
        (self.slot_dir(0) / "POSTED").write_text("2026-12-01\n")
        fp.record_posted(self.root, self.out, order=self.order)
        # a rebuild that went around the refusal: marker moved aside, built with another date, put back
        (self.slot_dir(0) / "POSTED").unlink()
        fp.build(self.inp, "diary1", "2026-12-03", self.slot_dir(0))
        (self.slot_dir(0) / "POSTED").write_text("2026-12-01\n")
        f = self.check()
        self.assertTrue(any(x.startswith("rebuilt: diary1 (2026-12-01/vf-0001) was rebuilt") for x in f), f)

    def test_a_posted_package_whose_files_changed_is_caught(self):
        (self.slot_dir(0) / "POSTED").write_text("2026-12-01\n")
        with (self.slot_dir(0) / "caption.txt").open("a") as fh:
            fh.write("x")
        (self.slot_dir(0) / "vf-0001_99.jpg").write_bytes(b"")
        f = self.check()
        hit = [x for x in f if x.startswith("rebuilt: 2026-12-01/vf-0001 is marked POSTED")]
        self.assertEqual(len(hit), 1, f)
        self.assertIn("caption.txt changed", hit[0])
        self.assertIn("vf-0001_99.jpg not in the manifest", hit[0])

    def test_a_new_package_for_a_posted_page_is_caught(self):
        (self.slot_dir(0) / "POSTED").write_text("2026-12-01\n")
        fp.record_posted(self.root, self.out, order=self.order)
        fp.build(self.inp, "diary1", "2026-12-04", self.out / "2026-12-04" / "vf-0001")
        f = self.check()
        self.assertTrue(any(x.startswith("rebuilt: 2026-12-04/vf-0001 is a new package for diary1, posted from")
                            for x in f), f)

    def test_a_new_package_for_a_marked_page_without_a_record_is_caught(self):
        (self.slot_dir(0) / "POSTED").write_text("2026-12-01\n")
        fp.build(self.inp, "diary1", "2026-12-04", self.out / "2026-12-04" / "vf-0001")
        f = self.check()
        self.assertTrue(any("whose posted folder is marked POSTED" in x for x in f), f)

    def test_a_later_package_for_a_page_posted_on_the_authors_word_is_caught(self):
        shutil.rmtree(self.slot_dir(0))
        self.write_record({"diary1": "2026-11-28"})   # recorded before any package existed
        fp.build(self.inp, "diary1", "2026-12-04", self.out / "2026-12-04" / "vf-0001")
        f = self.check()
        self.assertTrue(any(x.startswith("rebuilt: 2026-12-04/vf-0001 is dated 2026-12-04, after diary1") for x in f), f)

    def test_a_posted_folder_gone_with_another_package_in_its_place(self):
        self.write_record({"diary1": "2026-12-01"},
                          {"diary1": {"dir": "2026-11-30/vf-0001", "manifest": "0" * 64}})
        f = self.check()
        self.assertTrue(any("which is gone, and another package for it exists" in x for x in f), f)


class Record(Base):
    def test_record_problems(self):
        self.write_record({"nopage": "2026-12-01", "diary1": "12/01"},
                          {"diary2": {"dir": "../x", "manifest": "0" * 64}, "diary1": "bad"})
        f = self.check()
        self.assertIn("record: nopage is not a page in the notebook order", f)
        self.assertIn("record: diary1 has no date written YYYY-MM-DD", f)
        self.assertIn("record: package fingerprint for diary2, which is not recorded as posted", f)
        self.assertIn("record: package fingerprint for diary2 is malformed", f)
        self.assertIn("record: package fingerprint for diary1 is malformed", f)

    def test_record_not_an_object(self):
        (self.root / "release" / "facsimile" / "posted.json").write_text("[]")
        with self.assertRaises(ValueError):
            self.check()

    def test_repository_record_passes_check_py(self):
        import check
        self.assertEqual(check.verify_posting_log(ROOT), [])


class Summary(Base):
    def test_window_slots_and_gaps(self):
        s = self.summary(days=14)
        self.assertEqual(len(s["ahead"]), 14)
        first = s["ahead"][0]["slots"]
        self.assertEqual([(x["slot"], x["state"], x["id"]) for x in first],
                         [(1, "slated", "vf-0001"), (2, "slated", "vf-0002")])
        self.assertEqual(s["ahead"][2]["slots"], [{"day": "2026-12-03", "slot": 1, "state": "gap"},
                                                  {"day": "2026-12-03", "slot": 2, "state": "gap"}])
        self.assertEqual(s["open_slots"], 28 - 4)

    def test_history_gaps_behind_and_missed(self):
        self.write_record({"diary8": "2026-11-26", "diary9": "2026-11-29"})
        s = self.summary(today="2026-12-02", days=3)
        self.assertEqual([(h["day"], h["id"]) for h in s["history"]],
                         [("2026-11-26", self.inp.vf("diary8")), ("2026-11-29", self.inp.vf("diary9"))])
        self.assertEqual(s["gaps_behind"], ["2026-11-27", "2026-11-28", "2026-11-30", "2026-12-01"])
        self.assertEqual([m["id"] for m in s["missed"]], ["vf-0001", "vf-0002"])
        text = log.report_text(s)
        self.assertIn("Days without a post since the first: 2026-11-27, 2026-11-28, 2026-11-30, 2026-12-01", text)
        self.assertIn("Slated for a past day, not posted: 2026-12-01 vf-0001 diary1, 2026-12-01 vf-0002 diary2", text)

    def test_a_post_shows_on_its_day_and_an_unrecorded_marker_is_named(self):
        (self.slot_dir(0) / "POSTED").write_text("2026-12-01\n")
        s = self.summary()
        self.assertEqual(s["ahead"][0]["slots"][0]["state"], "posted")
        self.assertTrue(s["history"][0]["unrecorded"])
        fp.record_posted(self.root, self.out, order=self.order)
        s = self.summary()
        self.assertNotIn("unrecorded", s["history"][0])
        self.assertEqual(s["history"][0]["package"], "2026-12-01/vf-0001")

    def test_beyond_the_window(self):
        s = self.summary(days=1)
        self.assertEqual([p["id"] for p in s["later"]], ["vf-0003", "vf-0004"])

    def test_json_has_no_local_paths(self):
        (self.slot_dir(0) / "POSTED").write_text("2026-12-01\n")
        text = json.dumps(log.summary_json(self.summary()))
        self.assertNotIn(str(self.root), text)
        self.assertNotIn("thumb", text)


class Dashboard(Base):
    def test_page_is_private_self_contained_and_has_thumbnails(self):
        (self.slot_dir(0) / "POSTED").write_text("2026-12-01\n")
        page = log.dashboard_html(self.summary())
        self.assertIn('<meta name="robots" content="noindex,nofollow">', page)
        self.assertEqual(page.count('src="data:image/jpeg;base64,'), 4 + 1)   # four slots, one in history
        self.assertNotIn(str(self.root), page)
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        self.assertIn("gap", page)

    def test_without_thumbnails_and_with_findings(self):
        page = log.dashboard_html(self.summary(per_day=1), thumbs=False)
        self.assertNotIn("data:image", page)
        self.assertIn('class="bad"', page)

    def test_never_written_under_site_or_studio(self):
        for rel in ("site/x.html", "studio/x.html", "site"):
            with self.assertRaises(ValueError):
                log.refuse_public_path(ROOT / rel, ROOT)
        log.refuse_public_path(self.out / "dashboard.html", ROOT)

    def test_cli(self):
        page = self.root / "dash.html"
        self.assertEqual(fp.main(["dashboard", "--out-root", str(self.out), "--today", "2026-12-01",
                                  "--days", "3", "--out", str(page)]), 0)
        self.assertTrue(page.read_text().startswith("<!doctype html>"))
        self.assertEqual(fp.main(["dashboard", "--out", str(ROOT / "site" / "posting.html"),
                                  "--out-root", str(self.out)]), 64)
        self.assertFalse((ROOT / "site" / "posting.html").exists())
        out = self.root / "r.json"
        self.assertEqual(fp.main(["report", "--out-root", str(self.out), "--today", "2026-12-01",
                                  "--json", str(out)]), 0)
        self.assertEqual(json.loads(out.read_text())["per_day"], 2)
        self.assertEqual(fp.main(["report", "--out-root", str(self.out), "--today", "2026-13-01"]), 64)
        # check reads the repository's posted.json (empty) against these packages
        self.assertEqual(fp.main(["check", "--out-root", str(self.out)]), 0)
        self.assertEqual(fp.main(["check", "--out-root", str(self.out), "--per-day", "1"]), 2)
        self.assertEqual(fp.main(["check", "--per-day", "4"]), 64)


if __name__ == "__main__":
    unittest.main()
