"""Prosody measurements, the single source for the card and the audio tools (journal-handwritten-web #256)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import prosody as pr  # noqa: E402

PROSODY = ROOT / "source" / "prosody"


def load(page):
    return json.loads((PROSODY / f"{page}.json").read_text())


def canon():
    return pr.load_canon(ROOT)


class Diary1(unittest.TestCase):
    """Against #207, "Page measurements, diary1"."""

    def setUp(self):
        self.doc = load("diary1")

    def test_counts(self):
        c = self.doc["counts"]
        self.assertEqual((c["stanzas"], c["lines"], c["words"], c["characters"], c["syllables"]), (6, 22, 90, 357, 103))

    def test_syllables_by_stanza(self):
        self.assertEqual(self.doc["syllables_by_stanza"],
                         [[2, 5, 3], [2, 2, 6, 1], [7, 6, 6, 1], [2, 7, 6, 6], [7, 7, 7], [4, 7, 2, 7]])

    def test_dictionary_gaps_are_null_stress(self):
        # #207: two words of the page are not in the pronouncing dictionary; their syllables carry no stress
        nulls = sum(s is None for ln in self.doc["lines"] for s in ln["stress"])
        self.assertGreater(nulls, 0)
        self.assertLess(self.doc["stress"]["dictionary_share"], 1.0)
        for ln in self.doc["lines"]:
            self.assertEqual(len(ln["stress"]), ln["syllables"])
            self.assertTrue(0.0 <= ln["confidence"] <= ln["dictionary_share"] <= 1.0)

    def test_line_ids_in_page_order(self):
        self.assertEqual([ln["id"] for ln in self.doc["lines"]][:2], ["diary1-0-0", "diary1-0-1"])
        self.assertEqual(len(self.doc["lines"]), 22)


class Files(unittest.TestCase):
    def test_every_transcribed_page_has_a_current_file(self):
        self.assertEqual(pr.run_check(ROOT), [])

    def test_no_text_of_any_line_in_any_file(self):
        c, reviews = canon()
        for f in sorted(PROSODY.glob("*.json")):
            body = f.read_text().lower()
            for ln in pr.page_lines(c, reviews, f.stem):
                t = " ".join(ln["text"].lower().split())
                # a line of two or more words; single words could coincide with a key or definition
                if len(t.split()) >= 2 and len(t) >= 8:
                    self.assertNotIn(t, body, f.name)
            doc = json.loads(f.read_text())
            for ln in doc["lines"]:
                self.assertEqual(list(ln), list(pr.LINE_KEYS))
                for c_ in ln["caesura"]:
                    self.assertIn(c_["mark"], pr.CAESURA_MARKS)

    def test_stale_and_malformed_files_are_refused(self):
        c, reviews = canon()
        doc = load("diary1")
        lines = pr.page_lines(c, reviews, "diary1")
        self.assertEqual(pr.problems(doc, lines), [])
        changed = [dict(ln) for ln in lines]
        changed[0]["text"] += "x"
        self.assertTrue(any(p.startswith("stale") for p in pr.problems(doc, changed)))
        bad = json.loads(json.dumps(doc))
        bad["lines"][0]["syllables"] += 1
        self.assertTrue(pr.problems(bad))
        bad = json.loads(json.dumps(doc))
        bad["lines"][0]["text"] = "anything"
        self.assertTrue(pr.problems(bad))
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(pr.Refused):
                pr.for_page(Path(d), c, reviews, "diary1")

    def test_a_status_change_alone_is_not_stale(self):
        c, reviews = canon()
        self.assertEqual(pr.for_page(ROOT, c, {}, "diary1")["counts"]["syllables"], 103)

    def test_readers_refuse_a_stale_file(self):
        c, reviews = canon()
        changed = dict(reviews)
        first = pr.page_lines(c, reviews, "diary1")[0]["id"]
        line = next(l for l in c["lines"] if l["id"] == first)
        changed[first] = {"status": "corrected", "original": line["originalText"], "text": "zz"}
        with self.assertRaises(pr.Refused):
            pr.for_page(ROOT, c, changed, "diary1")


class Measure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pron = pr.dictionary()
        if cls.pron is None:
            raise unittest.SkipTest("pronouncing is needed to measure (requirements.txt)")

    def lines(self, *stanzas):
        return [{"id": f"t-{s}-{i}", "stanza": s, "text": t}
                for s, ls in enumerate(stanzas) for i, t in enumerate(ls)]

    def test_rerun_is_byte_identical(self):
        c, reviews = canon()
        self.assertEqual(pr.dump(pr.measure_page(c, reviews, "diary1", self.pron)),
                         (PROSODY / "diary1.json").read_bytes())

    def test_syllables_stress_and_fallback(self):
        m = pr.measure_lines(self.lines(["water under", "zqxwv"]), self.pron)
        a, b = m["lines"]
        self.assertEqual((a["syllables"], a["stress"]), (4, [1, 0, 1, 0]))
        self.assertEqual(a["confidence"], 1.0)
        self.assertEqual(b["stress"], [None] * b["syllables"])
        self.assertEqual(b["dictionary_share"], 0.0)

    def test_one_syllable_words_are_unsure(self):
        m = pr.measure_lines(self.lines(["the cat sat"]), self.pron)
        self.assertEqual(m["lines"][0]["syllables"], 3)
        self.assertEqual(m["lines"][0]["confidence"], 0.0)

    def test_rhyme_and_repeat(self):
        m = pr.measure_lines(self.lines(["a cat", "the hat"], ["a dog", "the cat", "plain"]), self.pron)
        self.assertEqual([ln["rhyme"] for ln in m["lines"]], ["a", "a", None, "a", None])
        self.assertEqual([ln["repeat"] for ln in m["lines"]], ["a", None, None, "a", None])
        self.assertEqual(m["rhyme"]["rhymed_lines"], 3)

    def test_caesura_candidates(self):
        m = pr.measure_lines(self.lines(["water, under; the stone.", "end -- here", "just, ,"]), self.pron)
        a, b, c = m["lines"]
        self.assertEqual(a["caesura"], [{"after_word": 1, "after_syllable": 2, "mark": ","},
                                        {"after_word": 2, "after_syllable": 4, "mark": ";"}])
        self.assertEqual(b["caesura"], [{"after_word": 1, "after_syllable": 1, "mark": "-"}])
        self.assertEqual(c["caesura"], [])

    def test_counts_and_shape(self):
        m = pr.measure_lines(self.lines(["one two three", "four"], ["a b", "beautiful day"]), self.pron)
        self.assertEqual(m["counts"]["lines"], 4)
        self.assertEqual(m["lines_per_stanza"], {"value": [2, 2], "kind": "uniform couplet"})
        self.assertEqual(m["syllables_by_stanza"], [[3, 1], [2, 4]])

    def test_refuses_without_dictionary(self):
        with self.assertRaises(pr.Refused):
            pr.measure_lines(self.lines(["x"]), None)


class OwnText(unittest.TestCase):
    """#253: counts are of the author's own text: marks stripped, copied passages left out."""

    SAMPLES = ["a [[struck: big]] dog [[ins: ran]] off", "[[?]] and [[? maybe]] so",
               "[[quoted passage: Someone, 'A Title'; begins 'x y']] after", "nested [[ins: a [[struck: b]] c]] d",
               "[[struck: ?]]", "[[quoted passage: Someone, 'A Title']]", "unclosed [[ins: x", "plain words"]

    def test_marks_are_stripped_and_quotations_left_out(self):
        self.assertEqual(pr.own_text("a [[struck: big]] dog [[ins: ran]] off"), "a big dog ran off")
        self.assertEqual(pr.own_text("[[?]] and [[? maybe]] so"), "and maybe so")
        self.assertEqual(pr.own_text("[[quoted passage: S, 'T'; begins 'x']] after"), "after")
        self.assertEqual(pr.own_text("[[struck: ?]]"), "")
        self.assertEqual(pr.own_text("unclosed [[ins: x"), "unclosed [[ins: x")

    def test_same_words_as_the_reader_search_text(self):
        try:
            import search_index
            search_index.search_text("x")
        except ImportError as e:  # build_edition needs Pillow
            self.skipTest(f"search_index unavailable: {e}")
        for t in self.SAMPLES:
            self.assertEqual(pr.own_text(t), search_index.search_text(t), t)

    def test_quoted_sources_name_the_source_only(self):
        self.assertEqual(pr.quoted_sources("[[quoted passage: Someone, 'A Title' (opening); begins 'x y']]"),
                         ["Someone, 'A Title' (opening)"])
        self.assertEqual(pr.quoted_sources("[[quoted passage: Someone]] and [[quoted passage: Other; begins 'z']]"),
                         ["Someone", "Other"])
        self.assertEqual(pr.quoted_sources("no quotation [[struck: here]]"), [])

    def test_page_lines_mark_lines_without_own_text(self):
        canon_doc = {"order": {"pages": ["p"]}, "pages": [{"id": "p", "blockIds": ["b0", "b1", "b2"]}],
                     "blocks": [{"id": "b0", "lineIds": ["l0", "l1"]}, {"id": "b1", "lineIds": ["l2"]},
                                {"id": "b2", "lineIds": ["l3"]}],
                     "lines": [{"id": "l0", "originalText": "[[quoted passage: S; begins 'q']]"},
                               {"id": "l1", "originalText": "one [[struck: two]]"},
                               {"id": "l2", "originalText": "[[quoted passage: S]]"},
                               {"id": "l3", "originalText": "three"}]}
        rows = pr.page_lines(canon_doc, {}, "p")
        self.assertEqual([(r["id"], r["stanza"], r["own"]) for r in rows],
                         [("l0", None, False), ("l1", 0, True), ("l2", None, False), ("l3", 1, True)])
        self.assertEqual(rows[1]["text"], "one two")
        pron = pr.dictionary()
        if pron is None:
            self.skipTest("pronouncing is needed to measure")
        m = pr.measure_lines(rows, pron)
        self.assertEqual(m["counts"]["lines"], 2)
        self.assertEqual(m["counts"]["stanzas"], 2)
        self.assertEqual(m["counts"]["words"], 3)
        self.assertEqual(m["syllables_by_stanza"], [[2], [1]])
        self.assertEqual(m["lines"][0], {"id": "l0", "stanza": None, "own": False, "words": 0, "characters": 0,
                                         "syllables": 0, "stress": [], "dictionary_share": 0.0, "confidence": 0.0,
                                         "caesura": [], "rhyme": None, "repeat": None})
        doc = {"schema": pr.SCHEMA, "tool": pr.TOOL, "page": "p", "text_sha256": pr.text_sha256(rows),
               "definitions": pr.DEFINITIONS}
        doc.update(m)
        self.assertEqual(pr.problems(doc, rows), [])
        bad = json.loads(json.dumps(doc))
        bad["lines"][0]["words"] = 1
        self.assertTrue(pr.problems(bad))
        bad = json.loads(json.dumps(doc))
        bad["lines"][1]["stanza"] = None
        self.assertTrue(pr.problems(bad))

    def test_committed_files_exclude_copied_passages(self):
        c, reviews = canon()
        quoted = [l for l in c["lines"] if pr.own_text(l.get("originalText") or "") == ""
                  and "[[quoted passage:" in (l.get("originalText") or "")]
        self.assertTrue(quoted, "the notebook holds copied passages")
        for l in quoted[:20]:
            doc = load(l["pageId"])
            ln = pr.by_line(doc)[l["id"]]
            self.assertFalse(ln["own"])
            self.assertEqual(ln["syllables"], 0)


class Metre(unittest.TestCase):
    def test_metre_guess_states_confidence_as_numbers(self):
        reg = pr.metre_guess([10, 10, 11, 9, 10, 10, 12, 10])
        self.assertEqual((reg["guess"], reg["mode"], reg["length"], reg["confidence"]), ("regular", 10, "pentameter", 0.875))
        self.assertEqual(pr.metre_guess([8, 8])["guess"], "undetermined")


class Cli(unittest.TestCase):
    def test_check_passes(self):
        self.assertEqual(pr.main(["check"]), 0)

    def test_unknown_page_refused(self):
        self.assertEqual(pr.main(["--root", str(ROOT), "write", "no-such-page"]), 64)


if __name__ == "__main__":
    unittest.main()
