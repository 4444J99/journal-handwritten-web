"""The one uncertainty marking (JHW #280): grammar, repository check, per-piece counts.

Invented text only; the repository's own texts are checked, never printed.
"""
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import uncertain_readings as U  # noqa: E402

CASES = json.loads((ROOT / "tests" / "fixtures" / "uncertain-readings.json").read_text())["cases"]


def canon(lines, reviews=None):
    """A minimal canonical source: piece pA (two versions sharing block b1) and pB."""
    return {
        "lines": [{"id": i, "originalText": t} for i, t in lines.items()],
        "blocks": [{"id": "b1", "lineIds": ["l1", "l2"]}, {"id": "b2", "lineIds": ["l3"]}, {"id": "b3", "lineIds": ["l4"]}],
        "versions": [
            {"id": "pA-0", "pieceId": "pA", "members": [{"pageId": "x", "blockIds": ["b1"]}]},
            {"id": "pA-1", "pieceId": "pA", "members": [{"pageId": "y", "blockIds": ["b1", "b2"]}]},
            {"id": "pB-0", "pieceId": "pB", "members": [{"pageId": "z", "blockIds": ["b3"]}]},
        ],
        "pieces": [{"id": "pA"}, {"id": "pB"}],
        "reviews": {"current": reviews or {}},
    }


class Grammar(unittest.TestCase):
    def test_shared_cases(self):
        for c in CASES:
            marks, problems = U.scan(c["text"])
            self.assertEqual([[m["kind"], m["reading"]] for m in marks], c["marks"], c["text"])
            self.assertEqual(len(problems), c["problems"], (c["text"], problems))

    def test_problems_never_echo_the_text(self):
        for text in ("[[?secret]]", "[[? secret ]]", "[[?  secret]]", "[[? a [[? secret]]]]", "open [[? secret"):
            for p in U.problems(text):
                self.assertNotIn("secret", p, text)

    def test_counts(self):
        self.assertEqual(U.counts(["[[?]] [[? a]]", "[[? b]]", "none"]),
                         {"illegible": 1, "uncertain": 2, "total": 3})
        self.assertEqual(U.counts([]), {"illegible": 0, "uncertain": 0, "total": 0})


class Report(unittest.TestCase):
    def test_counts_per_piece_on_current_text(self):
        c = canon({"l1": "a [[?]]", "l2": "b [[? c]]", "l3": "d", "l4": "[[? e]] [[? f]]"},
                  {"l1": {"status": "corrected", "text": "a settled", "original": "a [[?]]"},   # resolved by the author
                   "l4": {"status": "corrected", "text": "e f", "original": "stale"}})          # stale: machine reading counts
        rows = U.report(c)
        self.assertEqual([r["piece"] for r in rows], ["pA", "pB"])
        a, b = rows
        self.assertEqual((a["lines"], a["uncertain"], a["illegible"], a["linesWithMarks"]), (3, 1, 0, 1),
                         "a line shared by two versions counts once; a current correction replaces the reading")
        self.assertEqual((b["uncertain"], b["illegible"], b["total"]), (2, 0, 2))
        self.assertEqual([r["piece"] for r in U.report(c, {"pB"})], ["pB"])

    def test_report_is_deterministic(self):
        out = []
        for _ in range(2):
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(U.main(["report", "--json"]), 0)
            out.append(buf.getvalue())
        self.assertEqual(out[0], out[1])
        rows = json.loads(out[0])
        self.assertTrue(all(set(r) == {"piece", "lines", "illegible", "uncertain", "total", "linesWithMarks"} for r in rows))


class Check(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        (self.tmp / "source").mkdir()
        (self.tmp / "studio" / "data").mkdir(parents=True)
        (self.tmp / "site" / "data").mkdir(parents=True)

    def write(self, canon_lines, review_tx="fine", reader_tx="fine", reviews=None):
        (self.tmp / "source" / "canonical.json").write_text(json.dumps(canon(canon_lines, reviews)))
        (self.tmp / "studio" / "data" / "review.json").write_text(json.dumps(
            {"pages": [{"blocks": [{"lines": [{"id": "l9", "tx": review_tx}]}]}]}))
        (self.tmp / "site" / "data" / "j.json").write_text(json.dumps(
            {"pages": [{"id": "pg", "B": [{"L": [reader_tx]}]}], "acceptedReadings": {}}))

    def test_clean_texts_pass(self):
        self.write({"l1": "[[?]]", "l2": "[[? a]]", "l3": "x", "l4": "y"})
        self.assertEqual(U.check(self.tmp), [])

    def test_every_source_is_checked_and_text_is_not_printed(self):
        self.write({"l1": "secret [[?secret]]", "l2": "a", "l3": "b", "l4": "c"}, review_tx="secret [?]",
                   reader_tx="secret [[? secret ]]",
                   reviews={"l2": {"status": "corrected", "text": "secret [illegible]", "original": "a"}})
        found = U.check(self.tmp)
        self.assertEqual(len(found), 4, found)
        joined = "\n".join(found)
        for where in ("line l1", "review l2", "review.json line l9", "pg block 0 line 1"):
            self.assertIn(where, joined)
        self.assertNotIn("secret", joined)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(U.main(["--root", str(self.tmp), "check"]), 1)

    def test_repository_is_clean(self):
        self.assertEqual(U.check(ROOT), [])


class Consistency(unittest.TestCase):
    """Every renderer names the two marks with the same plain words."""

    def test_renderers(self):
        reader = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        self.assertIn('aria-label="illegible"', reader)
        self.assertIn('aria-description="uncertain reading"', reader)
        coords = (ROOT / "site" / "reader-coords.js").read_text(encoding="utf-8")
        self.assertIn("'aria-label', 'illegible'", coords)
        self.assertIn("'uncertain reading'", coords)
        studio = (ROOT / "studio" / "index.html").read_text(encoding="utf-8")
        self.assertIn("title: 'illegible'", studio)
        self.assertIn("mk('mk-u', 'uncertain reading'", studio)
        self.assertIn("head.startsWith('? ')", studio, "the Studio reads [[?x]] as text, as the reader does")
        edition = (ROOT / "tools" / "build_edition.py").read_text(encoding="utf-8")
        self.assertIn('"an illegible mark"', edition)
        self.assertIn('"an uncertain reading"', edition)
        self.assertNotIn("guessed reading", edition)

    def test_card_caption_and_alt_never_carry_the_marking(self):
        # They are built from metadata and counts only (tools/facsimile_post.py); no line text,
        # so no mark, ever reaches them.
        src = (ROOT / "tools" / "facsimile_post.py").read_text(encoding="utf-8")
        self.assertIn("no line of\nthe poem appears on a card, in the caption, in the alt text", src)


if __name__ == "__main__":
    unittest.main()
