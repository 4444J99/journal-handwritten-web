"""Cadence options for the facsimile sets, none chosen (journal-handwritten-web #420)."""
import datetime as dt
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cadence_options as co  # noqa: E402
import facsimile_post as fp  # noqa: E402
import no_rulings  # noqa: E402
import posted_isolation  # noqa: E402


def setUpModule():
    posted_isolation.isolate()   # the repository's posting log reads as empty; tests pin their own


def tearDownModule():
    posted_isolation.restore()


def vf(page):
    return "vf-" + page


class Queue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = fp.Inputs(ROOT, None)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.posts = Path(cls.tmp.name) / "posts"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_order_is_facsimile_posts_own_walk(self):
        # the sheet passes over exactly the pages facsimile_post.before_gate passes over; no rule of its own
        first = self.inp.order[:5]
        verdict = {first[1]: ("posted", "2026-11-30"), first[2]: ("held", "a reason"), first[3]: ("marked", None)}
        with mock.patch.object(fp, "before_gate", side_effect=lambda inp, pid, posted, out: verdict.get(pid)) as m:
            pages, skipped = co.queue_pages(self.inp, self.posts)
        self.assertEqual(m.call_count, len(self.inp.order))
        self.assertEqual(pages[:2], [first[0], first[4]])
        self.assertEqual(len(pages), len(self.inp.order) - 3)
        self.assertEqual(skipped, [{"page": first[2], "id": self.inp.vf(first[2]), "reason": "a reason"}])

    def test_standing_rulings_leave_no_page_held(self):
        self.assertTrue(self.inp.flagged, "the repository has visibility-flagged pages")
        pages, skipped = co.queue_pages(self.inp, self.posts)
        self.assertEqual(pages, list(self.inp.order))
        self.assertEqual(skipped, [])
        self.assertTrue(self.inp.flagged <= set(pages))

    def test_posted_and_withdrawn_pages_excluded(self):
        first, second = [p for p in self.inp.order if p not in self.inp.flagged][:2]
        posted = {first: "2026-11-30", second: "withdrawn 2026-12-01"}
        with mock.patch.object(fp, "posted_pages", return_value=dict(posted)):
            pages, skipped = co.queue_pages(self.inp, self.posts)
        self.assertNotIn(first, pages)
        self.assertNotIn(second, pages)
        self.assertNotIn(first, [s["page"] for s in skipped])

    def test_posted_marker_excluded(self):
        page = [p for p in self.inp.order if p not in self.inp.flagged][0]
        d = self.posts / "2026-11-30" / self.inp.vf(page)
        d.mkdir(parents=True)
        (d / "POSTED").write_text("")
        try:
            pages, _ = co.queue_pages(self.inp, self.posts)
        finally:
            (d / "POSTED").unlink()
        self.assertNotIn(page, pages)

    def test_private_decision_held_with_export(self):
        page = [p for p in self.inp.order if p not in self.inp.flagged][0]
        inp = fp.Inputs(ROOT, None)
        inp.db_dir = Path(self.tmp.name)  # an export is present
        inp.db = {"release": {}, "reviews": {}, "decisions": {f"vis-{page}": {"choice": "private"}}}
        with mock.patch.object(fp, "piece_pools", return_value={}):
            pages, skipped = co.queue_pages(inp, self.posts)
        self.assertNotIn(page, pages)
        self.assertIn(page, [s["page"] for s in skipped])


class Holds(unittest.TestCase):
    """What the queue passes over when the author has given no standing ruling."""

    @classmethod
    def setUpClass(cls):
        with no_rulings.patch():   # the rulings are merged when Inputs is built
            cls.inp = fp.Inputs(ROOT, None)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.posts = Path(cls.tmp.name) / "posts"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_notebook_order_without_records(self):
        pages, _ = co.queue_pages(self.inp, self.posts)
        expected = [p for p in self.inp.order
                    if p not in self.inp.flagged and fp.quoted_hold(self.inp, p) is None]
        self.assertEqual(pages, expected)

    def test_flagged_pages_skipped(self):
        self.assertTrue(self.inp.flagged, "the repository has visibility-flagged pages")
        pages, skipped = co.queue_pages(self.inp, self.posts)
        self.assertFalse(set(pages) & self.inp.flagged)
        flagged = [s for s in skipped if s["page"] in self.inp.flagged]
        self.assertEqual({s["page"] for s in flagged}, self.inp.flagged)
        self.assertTrue(all(s["reason"] == "flagged page, held until the author rules on it" for s in flagged))

    def test_copied_passage_holds_skipped(self):
        held = [p for p in self.inp.order if p not in self.inp.flagged and fp.quoted_hold(self.inp, p) is not None]
        self.assertTrue(held, "the repository has pages with copied passages")
        pages, skipped = co.queue_pages(self.inp, self.posts)
        self.assertFalse(set(pages) & set(held))
        self.assertEqual([s["page"] for s in skipped if s["page"] not in self.inp.flagged], held)


class Schedule(unittest.TestCase):
    pages = [f"p{i}" for i in range(1, 11)]   # ten pages: four sets, the last one short

    def opt(self, key):
        return next(o for o in co.OPTIONS if o["key"] == key)

    def test_option_a_one_set_a_day(self):
        s = co.schedule(self.opt("A"), self.pages, dt.date(2027, 1, 4), 2, vf)
        self.assertEqual([(p["date"], p["time"], p["set"]) for p in s["posts"]],
                         [("2027-01-04", "09:00", 1), ("2027-01-04", "12:00", 1), ("2027-01-04", "15:00", 1),
                          ("2027-01-05", "09:00", 2), ("2027-01-05", "12:00", 2), ("2027-01-05", "15:00", 2)])
        self.assertEqual(s["posts"][0]["id"], "vf-p1")
        self.assertEqual(s["last_shown_day"], "2027-01-05")
        self.assertEqual(s["whole_queue"], {"posts": 10, "sets": 4, "days": 4, "last_day": "2027-01-07"})

    def test_option_b_every_three_hours(self):
        s = co.schedule(self.opt("B"), self.pages, dt.date(2027, 1, 4), 4, vf)
        self.assertEqual([p["time"] for p in s["posts"][:6]], ["09:00", "12:00", "15:00", "18:00", "21:00", "00:00"])
        self.assertEqual(s["posts"][5]["date"], "2027-01-05")
        self.assertEqual(s["whole_queue"]["days"], 2)   # 09:00 day one .. 12:00 day two

    def test_options_c_and_d(self):
        c = co.schedule(self.opt("C"), self.pages, dt.date(2027, 1, 4), 4, vf)
        d = co.schedule(self.opt("D"), self.pages, dt.date(2027, 1, 4), 4, vf)
        self.assertEqual(sorted({p["date"] for p in c["posts"]}), ["2027-01-04", "2027-01-06", "2027-01-08", "2027-01-10"])
        self.assertEqual(c["whole_queue"]["days"], 7)
        self.assertEqual(d["last_shown_day"], "2027-01-25")
        self.assertEqual(d["whole_queue"]["days"], 22)

    def test_dst_change_keeps_wall_clock(self):
        # clocks go back on 2026-11-01 and forward on 2027-03-14 in America/New_York
        for start, before, after in ((dt.date(2026, 10, 31), "-04:00", "-05:00"),
                                     (dt.date(2027, 3, 13), "-05:00", "-04:00")):
            s = co.schedule(self.opt("A"), self.pages, start, 2, vf)
            self.assertEqual([p["time"] for p in s["posts"]], ["09:00", "12:00", "15:00"] * 2)
            self.assertEqual({p["utc_offset"] for p in s["posts"][:3]}, {before})
            self.assertEqual({p["utc_offset"] for p in s["posts"][3:]}, {after})
            b = co.schedule(self.opt("B"), self.pages, start, 4, vf)
            self.assertEqual([p["time"] for p in b["posts"]],
                             ["09:00", "12:00", "15:00", "18:00", "21:00", "00:00", "03:00", "06:00", "09:00", "12:00"])

    def test_skipped_wall_clock_time_is_noted(self):
        opt = {"key": "X", "heading": "X", "every_hours": 24, "from": "02:30"}
        s = co.schedule(opt, ["p1", "p2"], dt.date(2027, 3, 13), 1, vf)
        self.assertNotIn("note", s["posts"][0])
        self.assertIn("does not occur", s["posts"][1]["note"])

    def test_new_option_needs_no_code(self):
        extra = co.OPTIONS + [{"key": "E", "heading": "E", "times": ["10:00"], "every_days": 1}]
        doc = co.sheet(self.pages, [], dt.date(2027, 1, 4), 1, vf, extra)
        self.assertEqual([p["date"] for p in doc["options"][-1]["posts"]], ["2027-01-04", "2027-01-05", "2027-01-06"])

    def test_none_chosen_and_no_ranking(self):
        doc = co.sheet(self.pages, [], dt.date(2027, 1, 4), 4, vf)
        self.assertIsNone(doc["chosen"])
        self.assertEqual([o["key"] for o in doc["options"]], [o["key"] for o in co.OPTIONS])
        body = co.render_html(doc).split("</style>", 1)[1].lower()
        for word in ("recommend", "best", "suggest", "prefer"):
            self.assertNotIn(word, body)


class Command(unittest.TestCase):
    def run_main(self, *argv):
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            code = co.main(list(argv))
        return code, err.getvalue()

    def test_bad_start_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for bad in ("2027-13-01", "tomorrow", "2027-1-4", ""):
                code, err = self.run_main("--out", d, "--start", bad)
                self.assertEqual(code, 2, bad)
                self.assertIn("--start", err)
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_bad_sets_refused(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.run_main("--out", d, "--sets", "0")[0], 2)

    def test_private_paths_refused(self):
        for rel in ("release/facsimile/cadence", "site/x", "studio/x"):
            code, err = self.run_main("--out", str(ROOT / rel), "--start", "2027-01-04")
            self.assertEqual(code, 2, rel)
        self.assertFalse((ROOT / "release" / "facsimile" / "cadence").exists())

    def test_writes_sheet_and_nothing_in_release_facsimile(self):
        before = sorted(p.name for p in (ROOT / "release" / "facsimile").iterdir())
        with tempfile.TemporaryDirectory() as d:
            code, _ = self.run_main("--out", d, "--start", "2027-01-04", "--out-root", str(Path(d) / "posts"))
            self.assertEqual(code, 0)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), sorted(co.NAMES))
            doc = json.loads((Path(d) / "cadence-options.json").read_text())
            self.assertEqual(doc["start"], "2027-01-04")
            self.assertEqual(len(doc["options"][0]["posts"]), 4 * 3)
            self.assertTrue(all(p["id"].startswith("vf-") for p in doc["options"][0]["posts"]))
        self.assertEqual(sorted(p.name for p in (ROOT / "release" / "facsimile").iterdir()), before)

    def test_default_start_is_tomorrow_new_york(self):
        today = dt.datetime.now(co.TZ).date()
        self.assertEqual(co.tomorrow(), today + dt.timedelta(days=1))


if __name__ == "__main__":
    unittest.main()
