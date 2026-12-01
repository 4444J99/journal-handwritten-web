"""restore_missing_reviews: only copies prior confirmed/corrected docs that the current export lacks."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import restore_missing_reviews as rmr  # noqa: E402


def write_review(root: Path, rid: str, doc: dict) -> None:
    d = root / "reviews"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{rid}.json").write_text(json.dumps(doc) + "\n", encoding="utf-8")


class RestoreMissing(unittest.TestCase):
    def test_lists_and_writes_only_missing_author_reviews(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            prior, current, out = tmp / "prior", tmp / "current", tmp / "out"
            write_review(prior, "diary1-0-0", {"status": "confirmed", "at": "t0", "original": "SECRET LINE"})
            write_review(prior, "diary1-0-1", {"status": "corrected", "at": "t1", "original": "OLD", "text": "NEW SECRET"})
            write_review(prior, "diary1-0-2", {"status": "open", "at": "t2", "original": "ignore"})
            write_review(current, "diary1-0-0", {"status": "confirmed", "at": "t0", "original": "SECRET LINE"})
            # diary1-0-1 missing from current; diary1-0-2 open so not restored

            ids = rmr.missing_author_reviews(rmr.load_reviews(prior), rmr.load_reviews(current))
            self.assertEqual(ids, ["diary1-0-1"])

            code = rmr.main([str(prior), str(current), "--out", str(out), "--ids", "diary1-0-1"])
            self.assertEqual(code, 0)
            restored = json.loads((out / "reviews" / "diary1-0-1.json").read_text())
            self.assertEqual(restored["status"], "corrected")
            self.assertEqual(restored["text"], "NEW SECRET")
            self.assertFalse((out / "reviews" / "diary1-0-0.json").exists())
            self.assertFalse((out / "reviews" / "diary1-0-2.json").exists())

    def test_list_mode_prints_id_and_status_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            prior, current = tmp / "prior", tmp / "current"
            write_review(prior, "x-1-0", {"status": "confirmed", "at": "t", "original": "POEM TEXT HERE"})
            # current empty reviews dir
            (current / "reviews").mkdir(parents=True)

            from io import StringIO
            from contextlib import redirect_stdout, redirect_stderr

            buf, err = StringIO(), StringIO()
            with redirect_stdout(buf), redirect_stderr(err):
                code = rmr.main([str(prior), str(current), "--list"])
            self.assertEqual(code, 0)
            out = buf.getvalue()
            self.assertIn("x-1-0\tconfirmed", out)
            self.assertNotIn("POEM TEXT HERE", out)
            self.assertNotIn("POEM TEXT HERE", err.getvalue())

    def test_nothing_to_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            prior, current = tmp / "prior", tmp / "current"
            doc = {"status": "confirmed", "at": "t", "original": "x"}
            write_review(prior, "a-0-0", doc)
            write_review(current, "a-0-0", doc)
            self.assertEqual(rmr.main([str(prior), str(current), "--list"]), 1)

    def test_absent_current_reviews_dir_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            prior, current = tmp / "prior", tmp / "current"
            write_review(prior, "a-0-0", {"status": "confirmed", "at": "t", "original": "x"})
            current.mkdir()
            self.assertEqual(rmr.load_reviews(current), {})
            self.assertEqual(rmr.missing_author_reviews(rmr.load_reviews(prior), rmr.load_reviews(current)), ["a-0-0"])

    def test_out_requires_ids_or_all_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            prior, current, out = tmp / "prior", tmp / "current", tmp / "out"
            write_review(prior, "a-0-0", {"status": "confirmed", "at": "t", "original": "x"})
            (current / "reviews").mkdir(parents=True)
            self.assertEqual(rmr.main([str(prior), str(current), "--out", str(out)]), 64)


if __name__ == "__main__":
    unittest.main()
