"""The release list's dated operations: withdraw, re-post, correct a posting day (journal-handwritten-web #293).

Every operation is appended to release/facsimile/posted.json and never rewrites what is there.
These tests cover each operation, the records they refuse, and what follows from them: the
queue order, the posting log's day places and history, the edition and reader cards, the
search index and the deposit. No test reads or prints poem text, and no test writes inside the
repository: every record and package goes to a temporary folder.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import release_list as rl  # noqa: E402

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"
ORDER = ["diary1", "diary2", "diary2a", "diary3"]


def doc(posted=None, changes=None):
    d = {"_doc": "test", "posted": dict(posted or {})}
    if changes is not None:
        d["changes"] = list(changes)
    return d


def wd(page, date, recorded="2026-12-10", reason=None):
    return {"op": "withdrawn", "page": page, "date": date, "reason": reason, "recorded": recorded}


def rp(page, date, recorded="2026-12-10"):
    return {"op": "reposted", "page": page, "date": date, "recorded": recorded}


def cd(page, was, date, recorded="2026-12-10"):
    return {"op": "date-corrected", "page": page, "was": was, "date": date, "recorded": recorded}


def quiet(fn, *a, **kw):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        res = fn(*a, **kw)
    return res, out.getvalue(), err.getvalue()


class Root(unittest.TestCase):
    """A private root holding only release/facsimile/posted.json."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "release" / "facsimile").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    @property
    def path(self):
        return self.root / "release" / "facsimile" / "posted.json"

    def write(self, d):
        self.path.write_text(json.dumps(d, indent=2) + "\n")

    def read(self):
        return json.loads(self.path.read_text())


# ================================================================== the replay and its views

class Views(unittest.TestCase):
    def test_nothing_changed_reads_as_the_posted_map(self):
        d = doc({"diary1": "2026-12-01", "diary2": "2026-12-01"})
        self.assertEqual(rl.current(d), {"diary1": "2026-12-01", "diary2": "2026-12-01"})
        self.assertEqual(rl.first_posted(d), rl.current(d))
        self.assertEqual(rl.withdrawn(d), {})
        self.assertEqual(rl.problems(d, ORDER), [])
        self.assertEqual(rl.postings(d), [("diary1", "2026-12-01", "posted"), ("diary2", "2026-12-01", "posted")])

    def test_range_only_post_is_up_without_an_exact_day(self):
        rng = {"start": "2026-11-30", "end": "2026-12-02"}
        d = doc({"diary1": "2026-12-01"})
        d["posted_ranges"] = {"diary2": rng}
        self.assertEqual(rl.problems(d), [])
        self.assertEqual(rl.current(d), {"diary1": "2026-12-01", "diary2": "2026-11-30 through 2026-12-02"})
        self.assertNotIn("diary2", rl.first_posted(d))
        self.assertEqual(rl.postings(d), [("diary1", "2026-12-01", "posted")])

    def test_withdrawn_page_is_down_but_was_published(self):
        d = doc({"diary1": "2026-12-01", "diary2": "2026-12-01"}, [wd("diary1", "2026-12-04")])
        self.assertEqual(rl.problems(d, ORDER), [])
        self.assertEqual(rl.current(d), {"diary2": "2026-12-01"})
        self.assertEqual(rl.withdrawn(d), {"diary1": "2026-12-04"})
        self.assertEqual(rl.first_posted(d), {"diary1": "2026-12-01", "diary2": "2026-12-01"})
        self.assertEqual(rl.recorded(d), {"diary1": "withdrawn 2026-12-04", "diary2": "2026-12-01"})
        # a withdrawal takes no day place
        self.assertEqual([p[:2] for p in rl.postings(d)], [("diary1", "2026-12-01"), ("diary2", "2026-12-01")])

    def test_repost_puts_it_up_again_on_its_own_day(self):
        d = doc({"diary1": "2026-12-01"}, [wd("diary1", "2026-12-04"), rp("diary1", "2026-12-09")])
        self.assertEqual(rl.problems(d, ORDER), [])
        self.assertEqual(rl.current(d), {"diary1": "2026-12-09"})
        self.assertEqual(rl.first_posted(d), {"diary1": "2026-12-01"})
        self.assertEqual(rl.withdrawn(d), {})
        self.assertEqual(rl.postings(d), [("diary1", "2026-12-01", "posted"), ("diary1", "2026-12-09", "reposted")])
        self.assertEqual([(h["kind"], h["date"]) for h in rl.history(d)],
                         [("posted", "2026-12-01"), ("withdrawn", "2026-12-04"), ("reposted", "2026-12-09")])

    def test_withdraw_again_after_a_repost(self):
        d = doc({"diary1": "2026-12-01"}, [wd("diary1", "2026-12-04"), rp("diary1", "2026-12-09"),
                                           wd("diary1", "2026-12-12", "2026-12-12")])
        self.assertEqual(rl.problems(d, ORDER), [])
        self.assertEqual(rl.withdrawn(d), {"diary1": "2026-12-12"})
        self.assertEqual(rl.current(d), {})

    def test_date_correction_moves_the_first_posting(self):
        d = doc({"diary1": "2026-12-01"}, [cd("diary1", "2026-12-01", "2026-11-30")])
        self.assertEqual(rl.problems(d, ORDER), [])
        self.assertEqual(rl.current(d), {"diary1": "2026-11-30"})
        self.assertEqual(rl.first_posted(d), {"diary1": "2026-11-30"})
        self.assertEqual(rl.history(d), [{"page": "diary1", "kind": "posted", "date": "2026-11-30",
                                          "corrected_from": ["2026-12-01"]}])
        # the posted map itself still says what was first written
        self.assertEqual(d["posted"], {"diary1": "2026-12-01"})

    def test_date_correction_of_a_repost_and_a_correction_of_a_correction(self):
        d = doc({"diary1": "2026-12-01"}, [wd("diary1", "2026-12-04"), rp("diary1", "2026-12-09"),
                                           cd("diary1", "2026-12-09", "2026-12-08"),
                                           cd("diary1", "2026-12-08", "2026-12-07")])
        self.assertEqual(rl.problems(d, ORDER), [])
        self.assertEqual(rl.current(d), {"diary1": "2026-12-07"})
        self.assertEqual(rl.first_posted(d), {"diary1": "2026-12-01"})
        self.assertEqual(rl.history(d)[-1], {"page": "diary1", "kind": "reposted", "date": "2026-12-07",
                                             "corrected_from": ["2026-12-09", "2026-12-08"]})

    def test_history_of_one_page_and_its_lines(self):
        d = doc({"diary1": "2026-12-01", "diary2": "2026-12-02"},
                [wd("diary1", "2026-12-04", reason="the author's words"), cd("diary2", "2026-12-02", "2026-12-03")])
        rows = rl.history(d, "diary2")
        self.assertEqual(rows, [{"page": "diary2", "kind": "posted", "date": "2026-12-03",
                                 "corrected_from": ["2026-12-02"]}])
        lines = rl.history_lines(rl.history(d), {"diary1": "vf-0001", "diary2": "vf-0002"}.get)
        self.assertEqual(lines, ["2026-12-01  vf-0001  diary1  posted",
                                 "2026-12-04  vf-0001  diary1  withdrawn  reason: the author's words",
                                 "2026-12-03  vf-0002  diary2  posted  (corrected from 2026-12-02)"])
        d2 = doc({"diary1": "2026-12-01"}, [wd("diary1", "2026-12-04")])
        self.assertEqual(rl.history_lines(rl.history(d2)), ["2026-12-01  -  diary1  posted",
                                                            "2026-12-04  -  diary1  withdrawn  reason: none given"])

    def test_views_are_deterministic(self):
        d = doc({"diary2": "2026-12-01", "diary1": "2026-12-01"}, [wd("diary2", "2026-12-02")])
        self.assertEqual(list(rl.current(d)), ["diary1"])
        self.assertEqual(list(rl.first_posted(d)), ["diary1", "diary2"])
        self.assertEqual(json.dumps(rl.history(d)), json.dumps(rl.history(json.loads(json.dumps(d)))))


class Problems(unittest.TestCase):
    def found(self, changes, posted=None):
        return rl.problems(doc(posted or {"diary1": "2026-12-01"}, changes), ORDER)

    def assertProblem(self, changes, text, posted=None):
        f = self.found(changes, posted)
        self.assertTrue(any(text in x for x in f), f)

    def test_withdraw_needs_a_page_that_is_up(self):
        self.assertProblem([wd("diary2", "2026-12-04")], "diary2 was never posted")
        self.assertProblem([wd("diary1", "2026-12-04"), wd("diary1", "2026-12-05")], "diary1 is already withdrawn")

    def test_repost_needs_a_withdrawn_page(self):
        self.assertProblem([rp("diary1", "2026-12-04")], "diary1 is up; only a withdrawn page is re-posted")
        self.assertProblem([rp("diary2", "2026-12-04")], "diary2 was never posted")

    def test_correction_needs_the_posting_it_corrects(self):
        self.assertProblem([cd("diary1", "2026-12-02", "2026-12-03")], "diary1 has no posting on 2026-12-02")
        self.assertProblem([cd("diary1", "2026-12-01", "2026-12-01")], "the corrected date is the date it corrects")
        # a withdrawal is not a posting
        self.assertProblem([wd("diary1", "2026-12-04"), cd("diary1", "2026-12-04", "2026-12-05")],
                           "diary1 has no posting on 2026-12-04")
        # two postings on one day: which one is meant cannot be told
        self.assertProblem([wd("diary1", "2026-12-01"), rp("diary1", "2026-12-01"),
                            cd("diary1", "2026-12-01", "2026-12-02")], "has more than one posting on 2026-12-01")

    def test_steps_must_follow_in_time(self):
        self.assertProblem([wd("diary1", "2026-11-30")], "diary1 withdrawn on 2026-11-30, before the step above it")
        self.assertProblem([wd("diary1", "2026-12-04"), rp("diary1", "2026-12-03")],
                           "diary1 reposted on 2026-12-03, before the step above it (2026-12-04)")
        # a correction that would put the first posting after its withdrawal
        self.assertProblem([wd("diary1", "2026-12-04"), cd("diary1", "2026-12-01", "2026-12-05")],
                           "diary1 withdrawn on 2026-12-04, before the step above it (2026-12-05)")
        self.assertEqual(self.found([wd("diary1", "2026-12-01")]), [])  # the same day is in sequence

    def test_changes_are_appended_in_recorded_order(self):
        self.assertProblem([wd("diary1", "2026-12-04", "2026-12-05"), rp("diary1", "2026-12-06", "2026-12-04")],
                           "recorded 2026-12-04, before the change above it (2026-12-05)")

    def test_malformed_changes(self):
        self.assertProblem(["withdrawn"], "change 1: not one of withdrawn, reposted, date-corrected")
        self.assertProblem([{"op": "deleted", "page": "diary1"}], "change 1: not one of")
        self.assertProblem([{"op": "withdrawn", "page": "diary1", "date": "2026-12-04", "recorded": "2026-12-04"}],
                           "fields are date, op, page, recorded, expected date, op, page, reason, recorded")
        self.assertProblem([dict(rp("diary1", "2026-12-04"), reason=None)], "fields are")
        self.assertProblem([wd("diary1", "12/04")], "date not a date written YYYY-MM-DD")
        self.assertProblem([cd("diary1", "2026-02-30", "2026-12-04")], "was not a date written YYYY-MM-DD")
        self.assertProblem([wd("diary1", "2026-12-04", recorded="today")], "recorded not a date")
        self.assertProblem([wd("diary1", "2026-12-04", reason="  ")], "reason is the author's words or null")
        self.assertProblem([wd("diary1", "2026-12-04", reason=7)], "reason is the author's words or null")
        self.assertProblem([wd("nopage", "2026-12-04")], "nopage is not a page in the notebook order")
        self.assertEqual(rl.problems(dict(doc({"diary1": "2026-12-01"}), changes={}), ORDER),
                         ["release/facsimile/posted.json: 'changes' is not a list"])

    def test_record_itself(self):
        self.assertEqual(rl.problems({"posted": []}), ["release/facsimile/posted.json: 'posted' is not an object"])
        self.assertEqual(rl.problems({"posted": None}), [])
        self.assertEqual(rl.problems({}), [])
        f = rl.problems(doc({"nopage": "2026-12-01", "diary1": {"date": "2026-12-01"}}), ORDER)
        self.assertIn("record: nopage is not a page in the notebook order", f)
        self.assertIn("record: diary1 has no date written YYYY-MM-DD", f)
        # an object entry is still read for its day (the deposit's older form)
        self.assertEqual(rl.first_posted(doc({"diary1": {"date": "2026-12-01"}})), {"diary1": "2026-12-01"})

    def test_iso_day(self):
        self.assertEqual(rl.iso_day("2026-12-01"), "2026-12-01")
        for bad in ("2026-12-32", "20261201", None, 5, "2026-1-01"):
            self.assertIsNone(rl.iso_day(bad), bad)


# ================================================================== appending

class Append(Root):
    def test_range_only_post_can_be_withdrawn_and_reposted(self):
        rng = {"start": "2026-11-30", "end": "2026-12-02"}
        self.write({"posted": {}, "posted_ranges": {"diary2": rng}})
        rl.append(self.root, "withdrawn", "diary2", "2026-12-04", recorded_on="2026-12-04", order=ORDER)
        self.assertEqual(rl.withdrawn(self.read()), {"diary2": "2026-12-04"})
        rl.append(self.root, "reposted", "diary2", "2026-12-06", recorded_on="2026-12-06", order=ORDER)
        self.assertEqual(rl.current(self.read()), {"diary2": "2026-12-06"})
        self.assertEqual(self.read()["posted_ranges"], {"diary2": rng})
        self.assertEqual([r["date"] for r in rl.history(self.read())],
                         ["2026-11-30 through 2026-12-02", "2026-12-04", "2026-12-06"])
        with self.assertRaises(rl.Refused):  # a page in no record is still never posted
            rl.append(self.root, "withdrawn", "diary3", "2026-12-07", recorded_on="2026-12-07", order=ORDER)

    def test_each_operation_appends_and_nothing_is_rewritten(self):
        self.write({"_doc": "kept", "posted": {"diary1": "2026-12-01"}, "packages": {}})
        before = self.read()
        e1 = rl.append(self.root, "withdrawn", "diary1", "2026-12-04", recorded_on="2026-12-04", order=ORDER)
        self.assertEqual(e1, wd("diary1", "2026-12-04", "2026-12-04"))
        e2 = rl.append(self.root, "reposted", "diary1", "2026-12-09", recorded_on="2026-12-09", order=ORDER)
        e3 = rl.append(self.root, "date-corrected", "diary1", "2026-12-08", was="2026-12-09",
                       recorded_on="2026-12-10", order=ORDER)
        after = self.read()
        self.assertEqual(after["posted"], before["posted"])
        self.assertEqual(after["changes"], [e1, e2, e3])
        self.assertEqual(list(after), ["_doc", "posted", "changes", "packages"])
        self.assertEqual(list(e3), ["op", "page", "was", "date", "recorded"])
        self.assertEqual(rl.current(after), {"diary1": "2026-12-08"})

    def test_append_is_deterministic(self):
        outs = []
        for _ in range(2):
            self.write({"posted": {"diary1": "2026-12-01"}})
            rl.append(self.root, "withdrawn", "diary1", "2026-12-04", reason="in the author's words",
                      recorded_on="2026-12-04", order=ORDER)
            outs.append(self.path.read_bytes())
        self.assertEqual(outs[0], outs[1])
        self.assertTrue(outs[0].endswith(b"]\n}\n"))

    def test_refused_operations_write_nothing(self):
        self.write({"posted": {"diary1": "2026-12-01"}})
        before = self.path.read_bytes()
        cases = [
            (("reposted", "diary1", "2026-12-04"), {}, "only a withdrawn page is re-posted"),
            (("withdrawn", "diary2", "2026-12-04"), {}, "diary2 was never posted"),
            (("withdrawn", "diary1", "2026-11-30"), {}, "before the step above it"),
            (("withdrawn", "diary1", "4 Dec"), {}, "--date '4 Dec' is not a date"),
            (("date-corrected", "diary1", "2026-12-02"), {"was": None}, "--was None is not a date"),
            (("date-corrected", "diary1", "2026-12-02"), {"was": "2026-12-03"}, "no posting on 2026-12-03"),
            (("withdrawn", "diary1", "2026-12-04"), {"reason": " "}, "--reason is the author's words"),
            (("withdrawn", "diary1", "2026-12-04"), {"recorded_on": "soon"}, "recorded 'soon' is not a date"),
            (("deleted", "diary1", "2026-12-04"), {}, "'deleted' is not one of"),
            (("withdrawn", "nopage", "2026-12-04"), {}, "not a page in the notebook order"),
        ]
        for args, kw, text in cases:
            kw = {"recorded_on": "2026-12-10", **kw}
            with self.assertRaisesRegex(rl.Refused, text, msg=args):
                rl.append(self.root, *args, order=ORDER, **kw)
            self.assertEqual(self.path.read_bytes(), before, args)

    def test_a_list_with_problems_takes_nothing_new(self):
        self.write({"posted": {"diary1": "12/01"}})
        with self.assertRaisesRegex(rl.Refused, "the release list has problems; fix them first"):
            rl.append(self.root, "withdrawn", "diary1", "2026-12-04", recorded_on="2026-12-04")

    def test_recorded_defaults_to_today_in_new_york(self):
        self.write({"posted": {"diary1": "2026-12-01"}})
        with mock.patch.object(rl, "today_ny", lambda: "2026-12-05"):
            e = rl.append(self.root, "withdrawn", "diary1", "2026-12-04")
        self.assertEqual(e["recorded"], "2026-12-05")
        self.assertRegex(rl.today_ny(), r"^\d{4}-\d{2}-\d{2}$")

    def test_no_file_yet_reads_empty(self):
        self.assertEqual(rl.load(self.root), {"posted": {}})
        with self.assertRaisesRegex(rl.Refused, "never posted"):
            rl.append(self.root, "withdrawn", "diary1", "2026-12-04", recorded_on="2026-12-04")
        self.assertFalse(self.path.exists())
        self.path.write_text("[]")
        with self.assertRaises(ValueError):
            rl.load(self.root)


# ================================================================== what follows: queue, log, cards, search, deposit

try:
    import PIL.Image  # noqa: F401
    HAVE_PIL = True
except ImportError:  # pragma: no cover - the gate's venv has Pillow
    HAVE_PIL = False


@unittest.skipUnless(HAVE_PIL, "needs Pillow (python3 tools/bootstrap_env.py)")
class Follows(Root):
    @classmethod
    def setUpClass(cls):
        import facsimile_post as fp
        import posting_log as log
        cls.fp, cls.log = fp, log
        cls.inp = fp.Inputs(ROOT, DB)
        # diary2 holds a copied passage: the author's clearance (#409) keeps it in these queues
        cls.inp.db.setdefault("decisions", {})["quoted-diary2"] = {"choice": "post"}
        cls.order = cls.inp.order
        cls.real_posted_pages = staticmethod(fp.posted_pages)

    def posted(self):
        return mock.patch.object(self.fp, "posted_pages", lambda root=ROOT: self.real_posted_pages(self.root))

    def queue(self, order, per_day=1, count=3):
        self.inp.order = order
        try:
            with tempfile.TemporaryDirectory() as d, self.posted():
                return self.fp.queue(self.inp, "2026-12-10", per_day, count, Path(d))
        finally:
            self.inp.order = self.order

    def test_early_posting_ranges_exclude_three_pages_without_spending_dated_slots(self):
        ranges = dict.fromkeys(ORDER[1:], {"start": "2026-11-30", "end": "2026-12-02"})
        self.write({"posted": {"diary1": "2026-11-30"}, "posted_ranges": ranges})
        inp = self._order_inp(ORDER)
        inp.root = self.root
        out = self.root / "posts"
        for page in ranges:
            folder = out / "2026-12-16" / self.inp.vf(page)
            folder.mkdir(parents=True)
            (folder / "manifest.json").write_text(json.dumps({
                "tool": "facsimile-post/5", "page": page, "id": self.inp.vf(page),
                "date": "2026-12-16", "gate": "pass",
            }))

        findings = self.log.check(self.root, out, 2, ORDER)
        self.assertEqual(len(findings), 3)
        self.assertTrue(all("after" in finding for finding in findings))
        candidate = self.fp.queue(inp, "2026-12-16", 2, 2, out)
        self.assertEqual(candidate["slots"], [])
        self.assertEqual(candidate["posted"], sorted(ORDER))
        self.assertEqual(len(candidate["retired"]), 3)

        report = self.log.summary(self.root, out, "2026-12-01", 2, 2, self.inp.vf, ORDER)
        self.assertEqual(report["open_slots"], 4)
        self.assertEqual([h["page"] for h in report["history"] if h.get("date_range")], ORDER[1:])
        report = self.log.summary(self.root, out, "2026-12-05", 2, 2, self.inp.vf, ORDER)
        self.assertEqual(report["gaps_behind"], ["2026-12-03", "2026-12-04"])

    def test_posting_range_must_have_valid_bounds_and_end_by_today(self):
        self.write({"posted": {}, "posted_ranges": {"diary2": {"start": "2026-12-02", "end": "2026-11-30"}}})
        self.assertTrue(self.log.file_problems(self.path, ORDER, "2026-12-01"))
        self.write({"posted": {}, "posted_ranges": {"diary2": {"start": "2026-11-30", "end": "2026-12-02"}}})
        self.assertEqual(self.log.file_problems(self.path, ORDER, "2026-12-02"), [])
        self.assertIn("after today", self.log.file_problems(self.path, ORDER, "2026-12-01")[0])

    def test_explicit_receipt_can_resolve_a_range_once(self):
        dates = {"start": "2026-11-30", "end": "2026-12-02"}
        self.write({"posted": {}, "posted_ranges": {"diary2": dates}})
        out = self.root / "posts"
        package = out / "2026-12-16" / "vf-0002"
        package.mkdir(parents=True)
        (package / "manifest.json").write_text('{"tool": "facsimile-post/5", "page": "diary2"}')
        (package / "POSTED").write_text("2026-12-16\n")
        self.assertEqual(self.fp.record_posted(self.root, out, order=ORDER), {})
        self.assertEqual(self.read()["posted"], {})
        with self.assertRaisesRegex(ValueError, "outside its recorded posting range"):
            self.fp.record_posted(self.root, out, "diary2", "2026-12-03", ORDER)
        self.assertEqual(self.fp.record_posted(self.root, out, "diary2", "2026-12-02", ORDER),
                         {"diary2": "2026-12-02"})
        self.assertEqual(self.read()["posted_ranges"], {"diary2": dates})
        self.assertEqual(rl.unresolved_ranges(self.read()), {})
        self.assertEqual(rl.postings(self.read()), [("diary2", "2026-12-02", "posted")])

    def test_a_receipt_after_a_withdrawal_must_not_precede_it(self):
        dates = {"start": "2026-11-30", "end": "2026-12-02"}
        self.write({"posted": {}, "posted_ranges": {"diary2": dates}})
        rl.append(self.root, "withdrawn", "diary2", "2026-12-01", recorded_on="2026-12-04", order=ORDER)
        before = (self.root / rl.POSTED_REL).read_bytes()
        with self.assertRaisesRegex(ValueError, "contradicts the recorded history"):
            self.fp.record_posted(self.root, self.root / "posts", "diary2", "2026-12-02", ORDER)
        self.assertEqual((self.root / rl.POSTED_REL).read_bytes(), before)
        self.assertEqual(self.fp.record_posted(self.root, self.root / "posts", "diary2", "2026-11-30", ORDER),
                         {"diary2": "2026-11-30"})

    def test_a_correction_cannot_move_the_first_posting_out_of_its_range(self):
        dates = {"start": "2026-11-30", "end": "2026-12-02"}
        self.write({"posted": {"diary2": "2026-12-02"}, "posted_ranges": {"diary2": dates}})
        before = (self.root / rl.POSTED_REL).read_bytes()
        with self.assertRaisesRegex(rl.Refused, "outside its recorded range"):
            rl.append(self.root, "date-corrected", "diary2", "2026-12-03", was="2026-12-02",
                      recorded_on="2026-12-04", order=ORDER)
        self.assertEqual((self.root / rl.POSTED_REL).read_bytes(), before)
        rl.append(self.root, "date-corrected", "diary2", "2026-12-01", was="2026-12-02",
                  recorded_on="2026-12-04", order=ORDER)
        self.assertEqual(rl.first_posted(self.read()), {"diary2": "2026-12-01"})

    def test_queue_order_follows_each_operation(self):
        order = ["diary1", "diary2", "diary2a", "diary3"]
        self.write({"posted": {"diary1": "2026-12-01"}})
        res = self.queue(order)
        self.assertEqual([s["page"] for s in res["slots"]], ["diary2", "diary2a", "diary3"])
        self.assertEqual(res["withdrawn"], [])

        # withdrawn: still passed over, and said so; it is not slated again on its own
        rl.append(self.root, "withdrawn", "diary1", "2026-12-04", recorded_on="2026-12-04", order=self.order)
        res = self.queue(order)
        self.assertEqual([s["page"] for s in res["slots"]], ["diary2", "diary2a", "diary3"])
        self.assertEqual([s["day"] for s in res["slots"]], ["2026-12-10", "2026-12-11", "2026-12-12"])
        self.assertEqual(res["withdrawn"], [{"page": "diary1", "id": self.inp.vf("diary1"), "since": "2026-12-04"}])
        self.assertIn("diary1", res["posted"])

        # re-posted: up again, passed over as posted
        rl.append(self.root, "reposted", "diary1", "2026-12-09", recorded_on="2026-12-09", order=self.order)
        res = self.queue(order)
        self.assertEqual([s["page"] for s in res["slots"]], ["diary2", "diary2a", "diary3"])
        self.assertEqual(res["withdrawn"], [])

        # a corrected day changes no place in the order
        rl.append(self.root, "date-corrected", "diary1", "2026-12-08", was="2026-12-09",
                  recorded_on="2026-12-10", order=self.order)
        res = self.queue(order)
        self.assertEqual([s["page"] for s in res["slots"]], ["diary2", "diary2a", "diary3"])
        self.assertEqual(self.real_posted_pages(self.root), {"diary1": "2026-12-08"})

    def test_withdrawing_a_middle_page_keeps_the_rest_in_notebook_order(self):
        order = ["diary1", "diary2", "diary2a", "diary3"]
        self.write({"posted": {"diary1": "2026-12-01", "diary2": "2026-12-02"},
                    "changes": [wd("diary2", "2026-12-05", "2026-12-05")]})
        res = self.queue(order, per_day=2, count=2)
        self.assertEqual([(s["day"], s["page"]) for s in res["slots"]],
                         [("2026-12-10", "diary2a"), ("2026-12-10", "diary3")])
        self.assertEqual([w["page"] for w in res["withdrawn"]], ["diary2"])

    def test_rebuild_and_page_never_touch_a_withdrawn_page(self):
        self.write({"posted": {"diary1": "2026-12-01"}, "changes": [wd("diary1", "2026-12-04", "2026-12-04")]})
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "2026-12-01" / "vf-0001"
            out.mkdir(parents=True)
            (out / "manifest.json").write_text(json.dumps({"tool": "facsimile-post/2", "page": "diary1",
                                                           "date": "2026-12-01"}))
            with self.posted():
                res = self.fp.rebuild_queue(self.inp, Path(d))
                self.assertEqual(res["rebuilt"], [])
                self.assertEqual(res["posted"], [{"dir": str(out), "page": "diary1", "reason": "posted"}])
                code, _, err = quiet(self.fp.main, ["page", "diary1", "--date", "2026-12-11", "--db", str(DB),
                                                    "--out", str(Path(d) / "new")])
        self.assertEqual(code, 64)
        self.assertIn("diary1 is posted", err)

    def test_queue_command_prints_withdrawn_pages(self):
        self.write({"posted": {"diary1": "2026-12-01"}, "changes": [wd("diary1", "2026-12-04", "2026-12-04")]})
        self.inp.order = ["diary1", "diary2"]
        try:
            with tempfile.TemporaryDirectory() as d, self.posted(), \
                    mock.patch.object(self.fp, "Inputs", lambda root, db=None: self.inp):
                code, out, _ = quiet(self.fp.main, ["queue", "--start", "2026-12-10", "--per-day", "1", "--count", "1",
                                                    "--out-root", d])
        finally:
            self.inp.order = self.order
        self.assertEqual(code, 0)
        self.assertIn(f"withdrawn  {self.inp.vf('diary1')}  diary1  since 2026-12-04, out of the queue until a "
                      "re-post is recorded", out)

    # ------------------------------------------------------------ the posting log

    def log_check(self, out_root, per_day=1):
        return self.log.check(self.root, out_root, per_day, self.order)

    def test_posting_log_places_follow_corrections_and_reposts(self):
        empty = self.root / "none"
        # two pages on one day at a pace of one: a collision
        self.write({"posted": {"diary1": "2026-12-01", "diary2": "2026-12-01"}})
        # all posted: a past fact is not a collision; the check only guards slated packages
        self.assertEqual(self.log_check(empty), [])
        with tempfile.TemporaryDirectory() as d, self.posted():
            built = self.fp.queue(self._order_inp(["diary2a"]), "2026-12-02", 1, 1, Path(d))
            self.assertEqual(len(built["slots"]), 1)
            self.assertEqual(self.log_check(Path(d)), [])
            # a re-post recorded on the slated day takes that day's place: now the day is over
            self.write({"posted": {"diary1": "2026-12-01", "diary2": "2026-12-01"},
                        "changes": [wd("diary1", "2026-12-01", "2026-12-01"), rp("diary1", "2026-12-02", "2026-12-02")]})
            f = self.log_check(Path(d))
            self.assertTrue(any(x.startswith("slot: 2026-12-02 has 2 packages for 1 place(s)") for x in f), f)
            # the re-post's day corrected away from the slated day: the collision is gone
            self.write({"posted": {"diary1": "2026-12-01", "diary2": "2026-12-01"},
                        "changes": [wd("diary1", "2026-12-01", "2026-12-01"), rp("diary1", "2026-12-02", "2026-12-02"),
                                    cd("diary1", "2026-12-02", "2026-12-01", "2026-12-03")]})
            self.assertEqual(self.log_check(Path(d)), [])
            # a first posting corrected onto the slated day collides in the same way
            self.write({"posted": {"diary3": "2026-12-01"}, "changes": [cd("diary3", "2026-12-01", "2026-12-02")]})
            f = self.log_check(Path(d))
            self.assertTrue(any(x.startswith("slot: 2026-12-02 has 2 packages") for x in f), f)

    def _order_inp(self, order):
        inp = self.fp.Inputs(ROOT, DB)
        inp.order = order
        return inp

    def test_posting_log_check_reports_a_bad_change(self):
        self.write({"posted": {"diary1": "2026-12-01"}, "changes": [rp("diary1", "2026-12-04")]})
        f = self.log_check(self.root / "none")
        self.assertIn("change 1 (reposted diary1): diary1 is up; only a withdrawn page is re-posted", f)

    def test_posting_log_summary_and_views(self):
        self.write({"posted": {"diary1": "2026-12-01", "diary2": "2026-12-02"},
                    "changes": [cd("diary2", "2026-12-02", "2026-12-03", "2026-12-03"),
                                wd("diary1", "2026-12-04", "2026-12-04"), rp("diary1", "2026-12-06", "2026-12-06"),
                                wd("diary2", "2026-12-06", "2026-12-06")]})
        s = self.log.summary(self.root, self.root / "none", "2026-12-06", 2, 2, self.inp.vf, self.order)
        self.assertEqual([(h["day"], h["page"], h["kind"]) for h in s["history"]],
                         [("2026-12-01", "diary1", "posted"), ("2026-12-03", "diary2", "posted"),
                          ("2026-12-04", "diary1", "withdrawn"), ("2026-12-06", "diary1", "reposted"),
                          ("2026-12-06", "diary2", "withdrawn")])
        self.assertEqual(s["history"][1]["corrected_from"], ["2026-12-02"])
        # days without a post: the 2nd (its posting was corrected to the 3rd), the 4th (a withdrawal is not a post), the 5th
        self.assertEqual(s["gaps_behind"], ["2026-12-02", "2026-12-04", "2026-12-05"])
        today = s["ahead"][0]
        self.assertEqual([(sl.get("page"), sl["state"]) for sl in today["slots"]], [("diary1", "reposted"), (None, "gap")])
        self.assertEqual(s["withdrawn"], [{"day": "2026-12-06", "page": "diary2", "id": self.inp.vf("diary2")}])
        self.assertEqual(s["findings"], [])
        text = self.log.report_text(s)
        self.assertIn(f"  2026-12-03  {self.inp.vf('diary2')}  diary2  (corrected from 2026-12-02)", text)
        self.assertIn(f"  2026-12-04  {self.inp.vf('diary1')}  diary1  withdrawn", text)
        self.assertIn(f"  2026-12-06  {self.inp.vf('diary1')}  diary1  reposted", text)
        self.assertIn(f"Withdrawn, out of the queue until a re-post is recorded: 2026-12-06 {self.inp.vf('diary2')} diary2",
                      text)
        self.assertIn(f"1 {self.inp.vf('diary1')} diary1 reposted", text)
        page = self.log.dashboard_html(s, thumbs=False)
        self.assertIn("<h2>Withdrawn</h2>", page)
        self.assertIn('<div class="slot gap">', page)
        self.assertIn("corrected from 2026-12-02", page)
        self.assertIn('<span class="state">reposted</span>', page)
        self.assertEqual(page, self.log.dashboard_html(s, thumbs=False))
        js = self.log.summary_json(s)
        self.assertEqual(js["withdrawn"][0]["page"], "diary2")

    # ------------------------------------------------------------ the command line

    def run_cli(self, argv):
        with mock.patch.object(self.fp, "ROOT", self.root), \
                mock.patch.object(self.fp, "Inputs", lambda root, db=None: self.inp):
            return quiet(self.fp.main, argv)

    def test_cli_operations_and_history(self):
        self.write({"posted": {"diary1": "2026-12-01"}})
        vf = self.inp.vf("diary1")
        code, out, _ = self.run_cli(["withdraw", "--page", "diary1", "--date", "2026-12-04", "--recorded", "2026-12-04"])
        self.assertEqual((code, out), (0, f"withdrawn  {vf}  diary1  2026-12-04  recorded 2026-12-04\n"))
        self.assertIsNone(self.read()["changes"][0]["reason"])
        code, out, _ = self.run_cli(["repost", "--page", "diary1", "--date", "2026-12-09", "--recorded", "2026-12-09"])
        self.assertEqual((code, out), (0, f"reposted  {vf}  diary1  2026-12-09  recorded 2026-12-09\n"))
        code, out, _ = self.run_cli(["redate", "--page", "diary1", "--was", "2026-12-09", "--date", "2026-12-08",
                                     "--recorded", "2026-12-10"])
        self.assertEqual((code, out), (0, f"date-corrected  {vf}  diary1  2026-12-08  was 2026-12-09  recorded 2026-12-10\n"))
        code, out, err = self.run_cli(["history"])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines(), [f"2026-12-01  {vf}  diary1  posted",
                                            f"2026-12-04  {vf}  diary1  withdrawn  reason: none given",
                                            f"2026-12-08  {vf}  diary1  reposted  (corrected from 2026-12-09)"])
        code, out, _ = self.run_cli(["history", "--page", "diary2"])
        self.assertEqual((code, out), (0, "nothing recorded for diary2\n"))

    def test_cli_refusals_and_a_bad_record(self):
        self.write({"posted": {"diary1": "2026-12-01"}})
        before = self.path.read_bytes()
        code, _, err = self.run_cli(["repost", "--page", "diary1", "--date", "2026-12-09"])
        self.assertEqual(code, 64)
        self.assertIn("refused: change 1 (reposted diary1): diary1 is up", err)
        code, _, err = self.run_cli(["withdraw", "--page", "diary1"])
        self.assertEqual(code, 64)
        self.assertEqual(self.path.read_bytes(), before)
        code, out, err = self.run_cli(["withdraw", "--page", "diary1", "--date", "2026-12-04", "--reason",
                                       "the author's words", "--recorded", "2026-12-04"])
        self.assertEqual(code, 0)
        self.assertEqual(self.read()["changes"][0]["reason"], "the author's words")
        self.write({"posted": {"diary1": "2026-12-01"}, "changes": [rp("diary1", "2026-12-04")]})
        code, out, err = self.run_cli(["history"])
        self.assertEqual(code, 2)
        self.assertIn("problem  change 1 (reposted diary1)", err)

    def test_posted_sweep_does_not_re_add_a_withdrawn_page(self):
        self.write({"posted": {"diary1": "2026-12-01"}, "changes": [wd("diary1", "2026-12-04", "2026-12-04")]})
        with tempfile.TemporaryDirectory() as d:
            marked = Path(d) / "2026-12-01" / "vf-0001"
            marked.mkdir(parents=True)
            (marked / "manifest.json").write_text(json.dumps({"tool": "facsimile-post/2", "page": "diary1",
                                                              "date": "2026-12-01"}))
            (marked / "POSTED").write_text("2026-12-01\n")
            before = self.path.read_bytes()
            self.assertEqual(self.fp.record_posted(self.root, Path(d), order=self.order), {})
            self.assertEqual(self.path.read_bytes(), before)

    # ------------------------------------------------------------ edition and reader cards, search, deposit

    def test_edition_and_reader_cards_follow(self):
        import build_edition as be
        self.write({"posted": {"diary1": "2026-12-01", "diary2": "2026-12-02"},
                    "changes": [wd("diary1", "2026-12-04", "2026-12-04"), cd("diary2", "2026-12-02", "2026-12-03")]})
        listed = rl.load(self.root)
        with mock.patch.object(be.release_list, "load", lambda root: listed):
            data = be.Data(ROOT)
        self.assertEqual(data.posted, {"diary2": "2026-12-03"})
        self.assertEqual(data.withdrawn, {"diary1": "2026-12-04"})
        # the card's entered / rev.date: the corrected day; a withdrawn page's card has none
        self.assertEqual(dict(be.page_card(data, "diary2")["state"])["rev.date"], "2026-12-03")
        self.assertEqual(dict(be.page_card(data, "diary1")["state"])["rev.date"], "null")
        # the reader's facsimile index leaves the withdrawn page out, and only it
        data.inp.order = ["diary1", "diary2"]
        pages = be.facsimile_pages(data)
        self.assertNotIn("diary1", pages)
        data.withdrawn = {}
        self.assertIn("diary1", be.facsimile_pages(data))

    def test_search_index_and_public_build_read_what_is_up(self):
        import search_index as si
        self.write({"posted": {"diary1": "2026-12-01", "diary2": "2026-12-02"},
                    "changes": [wd("diary1", "2026-12-04", "2026-12-04")]})
        listed = rl.load(self.root)
        with mock.patch.object(rl, "load", lambda root: listed):
            self.assertEqual(si.load_inputs(ROOT)["posted"], {"diary2": "2026-12-02"})
        src = (ROOT / "tools" / "build_public.py").read_text()
        self.assertIn("release_list.current(release_list.load(root))", src)

    def test_deposit_keeps_the_first_publication_day_corrected(self):
        import deposit
        self.write({"posted": {"diary1": "2026-12-01", "diary2": "2026-12-02"},
                    "changes": [wd("diary1", "2026-12-04", "2026-12-04"), cd("diary2", "2026-12-02", "2026-12-03")]})
        self.assertEqual(deposit.released(self.root), {"diary1": "2026-12-01", "diary2": "2026-12-03"})


class RepositoryRecord(unittest.TestCase):
    def test_the_repository_list_has_no_problems(self):
        canon = json.loads((ROOT / "source" / "canonical.json").read_text(encoding="utf-8"))
        self.assertEqual(rl.problems(rl.load(ROOT), canon["order"]["pages"]), [])


if __name__ == "__main__":
    unittest.main()
