"""release/facsimile/posted.json is validated before and after every daily run (journal-handwritten-web #557).

Each failure case is refused with a plain message; the real file passes unchanged."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402
import posting_log  # noqa: E402
import release_list  # noqa: E402

ORDER = ["diary1", "diary2", "diary3"]
TODAY = "2026-12-05"
GOOD = {"_doc": "x", "posted": {"diary1": "2026-11-30", "diary2": "2026-12-01"}, "packages": {}}


class PostedRecord(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.path = self.root / release_list.POSTED_REL
        self.path.parent.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, doc):
        self.path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")

    def problems(self):
        return posting_log.file_problems(self.path, ORDER, TODAY)

    def has(self, text):
        found = self.problems()
        self.assertTrue(any(text in f for f in found), found)

    def test_good_file_passes_and_is_unchanged(self):
        self.write(GOOD)
        before = self.path.read_bytes()
        self.assertEqual(self.problems(), [])
        self.assertEqual(self.path.read_bytes(), before)

    def test_missing_file_is_fine(self):
        self.assertEqual(posting_log.file_problems(self.root / "none.json", ORDER, TODAY), [])

    def test_real_file_passes(self):
        order = json.loads((ROOT / "source" / "canonical.json").read_text(encoding="utf-8"))["order"]["pages"]
        self.assertEqual(posting_log.file_problems(ROOT / release_list.POSTED_REL, order), [])

    def test_corrupt_file(self):
        self.write('{"posted": {"diary1": "2026-11-30"')
        self.has("not valid JSON")
        self.has("restore the file from git")

    def test_not_an_object(self):
        self.write("[]")
        self.has("is not a JSON object")

    def test_duplicate_page_entry(self):
        self.write('{"posted": {"diary1": "2026-11-30", "diary1": "2026-12-01"}}')
        self.has("appears twice")

    def test_duplicate_key_in_changes(self):
        self.write('{"posted": {"diary1": "2026-11-30"}, "changes": [{"op": "reposted", "op": "reposted"}]}')
        self.has("appears twice")

    def test_same_change_written_twice(self):
        ch = {"op": "withdrawn", "page": "diary1", "date": "2026-12-02", "reason": None, "recorded": "2026-12-02"}
        self.write({**GOOD, "changes": [ch, dict(ch)]})
        self.has("written twice")
        self.has("already withdrawn")

    def test_changes_out_of_date_order(self):
        a = {"op": "withdrawn", "page": "diary1", "date": "2026-12-03", "reason": None, "recorded": "2026-12-03"}
        b = {"op": "withdrawn", "page": "diary2", "date": "2026-12-02", "reason": None, "recorded": "2026-12-02"}
        self.write({**GOOD, "changes": [a, b]})
        self.has("before the change above it")

    def test_step_before_posting(self):
        w = {"op": "withdrawn", "page": "diary2", "date": "2026-11-20", "reason": None, "recorded": "2026-12-02"}
        self.write({**GOOD, "changes": [w]})
        self.has("before the step above it")

    def test_page_not_in_notebook_order(self):
        self.write({"posted": {"diary1": "2026-11-30", "ghost": "2026-12-01"}})
        self.has("ghost is not a page in the notebook order")

    def test_unreleased_piece_dated_after_today(self):
        self.write({"posted": {"diary1": "2026-11-30", "diary3": "2026-12-09"}})
        self.has("after today")
        self.has("not yet released")

    def test_change_dated_after_today(self):
        w = {"op": "withdrawn", "page": "diary1", "date": "2026-12-20", "reason": None, "recorded": "2026-12-02"}
        self.write({**GOOD, "changes": [w]})
        self.has("after today")

    def test_a_future_day_corrected_by_redate_passes(self):
        c = {"op": "date-corrected", "page": "diary2", "was": "2999-01-01", "date": "2026-12-01", "recorded": "2026-12-02"}
        self.write({"posted": {"diary1": "2026-11-30", "diary2": "2999-01-01"}, "changes": [c]})
        self.assertEqual(self.problems(), [])

    def test_bad_date(self):
        self.write({"posted": {"diary1": "2026-02-31"}})
        self.has("no date written YYYY-MM-DD")

    def test_unknown_top_level_key(self):
        self.write({**GOOD, "extra": 1})
        self.has("unknown top-level key 'extra'")

    def test_bad_fingerprint(self):
        self.write({**GOOD, "packages": {"diary1": {"dir": "/abs", "manifest": "zz"}}})
        self.has("malformed")

    def test_fingerprint_for_unposted_page(self):
        self.write({**GOOD, "packages": {"diary3": {"dir": "d", "manifest": "a" * 64}}})
        self.has("not recorded as posted")

    def test_load_refuses_corrupt_and_duplicate(self):
        self.write("{nope")
        for loader in (lambda: release_list.load(self.root), lambda: posting_log.load_posted(self.root),
                       lambda: fp.posted_pages(self.root)):
            with self.assertRaisesRegex(ValueError, "not valid JSON"):
                loader()
        self.write('{"posted": {"diary1": "2026-11-30", "diary1": "2026-11-30"}}')
        with self.assertRaisesRegex(ValueError, "appears twice"):
            fp.posted_pages(self.root)

    def test_record_posted_refuses_corrupt_file_and_leaves_it(self):
        self.write("{nope")
        with self.assertRaisesRegex(ValueError, "not valid JSON"):
            fp.record_posted(self.root, self.root / "posts", page="diary2", date="2026-12-01", order=ORDER)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{nope")

    def test_caption_day_after_today(self):
        fp_ = {"caption": {"sha256": "a" * 64, "date": "2026-12-20", "fields": {"k": "v"}}}
        self.write({**GOOD, "packages": {"diary1": fp_}})
        self.has("diary1 caption 2026-12-20, after today")

    def test_nonstandard_constants_and_bad_bytes(self):
        self.write('{"posted": {"diary1": NaN}}')
        self.has("NaN is not standard JSON")
        self.path.write_bytes(b'{"posted": {"diary1": "\xff"}}')
        self.has("not valid UTF-8")
        for loader in (lambda: release_list.load(self.root), lambda: fp.posted_pages(self.root)):
            with self.assertRaisesRegex(ValueError, "not valid UTF-8"):
                loader()

    def test_check_itself_reports_whole_file_findings(self):
        self.write({**GOOD, "extra": 1})
        with self.assertRaisesRegex(ValueError, "unknown top-level key 'extra'"):
            posting_log.check(self.root, self.root / "posts", 2, ORDER)
        with self.assertRaisesRegex(ValueError, "unknown top-level key 'extra'"):
            fp.record_posted(self.root, self.root / "posts", page="diary3", date="2026-12-02", order=ORDER)
        self.assertNotIn("diary3", self.path.read_text())

    def test_a_marker_dated_after_today_is_not_swept(self):
        self.write(GOOD)
        d = self.root / "posts" / "2026-12-30" / "vf-0003"
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({"page": "diary3", "tool": "facsimile-post/1"}))
        (d / "POSTED").write_text("2999-01-01\n")
        with self.assertRaisesRegex(ValueError, "not yet released"):
            fp.record_posted(self.root, self.root / "posts", order=ORDER)
        self.assertNotIn("diary3", json.loads(self.path.read_text())["posted"])

    def test_a_marker_for_a_page_already_recorded_is_not_refused(self):
        """A future marker date left from before a `redate` must not block every later sweep."""
        self.write(GOOD)
        d = self.root / "posts" / "2026-12-01" / "vf-0002"
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({"page": "diary2", "tool": "facsimile-post/1"}))
        (d / "POSTED").write_text("2999-01-01\n")
        self.assertEqual(fp.record_posted(self.root, self.root / "posts", order=ORDER), {})
        self.assertEqual(json.loads(self.path.read_text())["posted"]["diary2"], "2026-12-01")

    def test_schema_names_the_same_top_level_keys(self):
        schema = json.loads((ROOT / "docs" / "schemas" / "posted-v1.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(tuple(schema["properties"]), posting_log.TOP_KEYS)
        self.assertEqual(set(schema["properties"]["changes"]["items"]["oneOf"][0]["required"]),
                         release_list.FIELDS["withdrawn"])


if __name__ == "__main__":
    unittest.main()
