"""Audio measurements from a translation (journal-handwritten-web #201): text measures by writing
system, alignment to the source page, direction, and that only numbers are written."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
try:
    import poem_audio as pa  # noqa: E402
    import translation_audio as ta  # noqa: E402
    from PIL import Image  # noqa: F401,E402
    HAVE_PIL = True
except ImportError:  # pragma: no cover - the gate's environment has Pillow
    HAVE_PIL = False

FIXTURES = ROOT / "tests" / "fixtures" / "translations" / "p001-diary1-0"
CREATIVE = FIXTURES / "p001-diary1-0.zxx.creative.placeholder.json"
LITERAL = FIXTURES / "p001-diary1-0.zxx.literal.placeholder.json"


@unittest.skipUnless(HAVE_PIL, "Pillow required")
class TextMeasures(unittest.TestCase):
    """Neutral sample words, one per writing system (not from any poem)."""

    def counts(self, text):
        m = ta.measure_text(text)
        return m["syllables"], m["words"], m["characters"]

    def test_alphabets_count_vowel_runs(self):
        self.assertEqual(self.counts("καλημέρα"), (4, 1, 8))     # accented vowel counts once
        self.assertEqual(self.counts("привет"), (2, 1, 6))
        self.assertEqual(self.counts("hello world"), (3, 2, 10))
        self.assertEqual(self.counts("rhythm"), (1, 1, 6))       # y is a vowel letter
        self.assertEqual(self.counts("tsk"), (1, 1, 3))          # at least one per word

    def test_kana_count_morae(self):
        self.assertEqual(self.counts("さくら"), (3, 1, 3))
        self.assertEqual(self.counts("きょう"), (2, 1, 3))       # small ょ joins き
        self.assertEqual(self.counts("がっこう"), (4, 1, 4))     # っ is a mora
        self.assertEqual(self.counts("コーヒー"), (4, 1, 4))     # the long mark is a mora

    def test_han_and_hangul(self):
        self.assertEqual(self.counts("你好"), (2, 2, 2))
        self.assertEqual(self.counts("안녕"), (2, 1, 2))
        self.assertEqual(self.counts("안녕"), self.counts(__import__("unicodedata").normalize("NFD", "안녕")))
        self.assertEqual(self.counts("日本へ"), (3, 3, 3))       # two Han words and the rest of the token

    def test_abugida_clusters_join_conjuncts(self):
        self.assertEqual(ta.clusters("नमस्ते"), ["न", "म", "स्ते"])
        self.assertEqual(self.counts("नमस्ते"), (3, 1, 3))
        self.assertEqual(self.counts("क्"), (0, 1, 1))            # a dead consonant alone carries no syllable

    def test_abjads(self):
        self.assertEqual(self.counts("سَلَام"), (3, 1, 4))        # two vowel marks and one long vowel
        self.assertEqual(self.counts("سلام"), (1, 1, 4))          # unvocalised: the long vowel only
        self.assertEqual(self.counts("كتب"), (2, 1, 3))           # no vowel shown: half the letters, rounded up
        self.assertEqual(self.counts("שלום"), (1, 1, 4))
        self.assertEqual(self.counts("שׁקט"), self.counts("שקט"))  # shin dot is not a vowel
        self.assertEqual(self.counts("كْتب"), self.counts("كتب"))  # sukun is not a vowel
        self.assertEqual(self.counts("كّتب"), self.counts("كتب"))  # shadda is not a vowel
        self.assertEqual(self.counts("בּת"), self.counts("בת"))    # dagesh is not a vowel

    def test_abjad_vowel_marks_across_scripts(self):
        # each letter carries one vowel mark: one syllable per letter
        self.assertEqual(self.counts("\u05d7\u05b2\u05db\u05b8\u05dd")[0], 2)  # Hebrew hataf patah, qamats
        self.assertEqual(self.counts("\u05d0\u05b1\u05d1\u05b3")[0], 2)        # hataf segol, hataf qamats
        self.assertEqual(self.counts("\u0712\u0730" * 3)[0], 3)                 # Syriac pthaha above
        self.assertEqual(self.counts("\u0712\u073c\u0712\u0736")[0], 2)       # Syriac hbasa-esasa, rbasa
        self.assertEqual(self.counts("\u0784\u07a6\u0784\u07aa\u0784\u07a8")[0], 3)  # Thaana fili
        self.assertEqual(self.counts("\u0800\u0823\u0801\u0827")[0], 2)       # Samaritan vowel signs
        self.assertEqual(self.counts("\u0784\u07b0\u0784")[0], 1)              # Thaana sukun: unvocalised
        for mark in "\u05b1\u05b2\u05b3\u05bb\u0730\u0733\u07a6\u0823\u085a\u064e\u0670":
            self.assertTrue(ta.is_abjad_vowel_mark(mark), hex(ord(mark)))
        for mark in "\u05c1\u05c2\u05bc\u05bd\u05bf\u0591\u0651\u0652\u0654\u07b0\u0741\u0742\u085b":
            self.assertFalse(ta.is_abjad_vowel_mark(mark), hex(ord(mark)))

    def test_quranic_pause_annotation_and_honorific_marks_are_not_vowels(self):
        marks = ("\u0610\u0611\u0612\u0613\u0614\u0615\u0617\u06e4\u0898\u08cc\u08cd"
                 "\u08d4\u08d5\u08d6\u08d7\u08da\u08db\u08dc\u08dd\u08de\u08df\u08e0\u08e1")
        for mark in marks:
            self.assertFalse(ta.is_abjad_vowel_mark(mark), hex(ord(mark)))
            self.assertEqual(self.counts("\u0643\u062a\u0628" + mark)[0], 2, hex(ord(mark)))  # still unvocalised
        self.assertEqual(self.counts("\u0628\u0615\u062a\u0628")[0], 2)
        for mark in "\u064e\u064f\u0650\u0618\u0619\u061a":                     # fatha, damma, kasra, small forms
            self.assertTrue(ta.is_abjad_vowel_mark(mark), hex(ord(mark)))

    def test_punctuation_and_marks_are_not_letters(self):
        self.assertEqual(self.counts("— , . !"), (0, 0, 0))
        self.assertEqual(ta.clusters("é"), ["é"])
        self.assertEqual(ta.clusters("q\u0301x"), ["q\u0301", "x"])   # no precomposed form: the mark joins its base
        self.assertEqual(ta.clusters("👍‍🔥"), ["👍‍🔥"])

    def test_systems(self):
        self.assertEqual(ta.systems([{"text": "abc αβ"}, {"text": "你 さ"}]),
                         {"alphabet": 5, "logograph": 1, "syllabary": 1})


@unittest.skipUnless(HAVE_PIL, "Pillow required")
class Alignment(unittest.TestCase):
    def setUp(self):
        self.coords = [{"L": "L01", "P": "P01", "lineId": "a"}, {"L": "L02", "P": "P01", "lineId": "b"},
                       {"L": "L03", "P": "P02", "lineId": "c"}]
        prof = lambda v: [v] * (pa.PROFILE_COLUMNS - 1) + [1.0]  # noqa: E731
        self.source = {"a": {"box": [0.1, 0.1, 0.5, 0.2], "ink": 0.2, "ink_profile": prof(0.1)},
                       "b": {"box": [0.2, 0.2, 0.7, 0.3], "ink": 0.4, "ink_profile": prof(0.3)},
                       "c": {"box": [0.1, 0.5, 0.4, 0.6], "ink": 0.1, "ink_profile": prof(0.0)}}

    def record(self, lines, direction="ltr"):
        return {"direction": direction, "lines": [{"source": s, "text": t} for s, t in lines]}

    def test_union_mean_and_stanzas(self):
        out = ta.align(self.record([(["L01", "L02"], "ab ab"), ([], "cd"), (["L03"], "ef")]), self.coords, self.source)
        self.assertEqual(out[0]["box"], [0.1, 0.1, 0.7, 0.3])
        self.assertEqual(out[0]["ink"], 0.3)
        self.assertEqual(out[0]["ink_profile"][0], 0.2)
        # the added line keeps the stanza before it and takes that line's box, without ink
        self.assertEqual((out[1]["stanza"], out[1]["box"], out[1]["ink"]), (0, out[0]["box"], 0.0))
        self.assertEqual(set(out[1]["ink_profile"]), {0.0})
        self.assertEqual(out[2]["stanza"], 1)
        self.assertEqual([o["syllables"] for o in out], [2, 1, 1])

    def test_added_first_line_takes_the_next_box(self):
        out = ta.align(self.record([([], "xy"), (["L03"], "ab")]), self.coords, self.source)
        self.assertEqual(out[0]["box"], [0.1, 0.5, 0.4, 0.6])
        self.assertEqual(out[0]["stanza"], out[1]["stanza"])

    def test_stanzas_renumbered_in_translation_order(self):
        out = ta.align(self.record([(["L03"], "ab"), (["L01"], "ab")]), self.coords, self.source)
        self.assertEqual([o["stanza"] for o in out], [0, 1])

    def test_return_to_an_earlier_stanza_is_a_new_run(self):
        out = ta.align(self.record([(["L01"], "ab"), (["L03"], "ab"), (["L02"], "ab"), ([], "ab")]),
                       self.coords, self.source)
        self.assertEqual([o["stanza"] for o in out], [0, 1, 2, 2])

    def test_rtl_mirrors_box_and_profile(self):
        ltr = ta.align(self.record([(["L01"], "ab")]), self.coords, self.source)[0]
        rtl = ta.align(self.record([(["L01"], "ab")], "rtl"), self.coords, self.source)[0]
        self.assertEqual(rtl["box"], [0.5, 0.1, 0.9, 0.2])
        self.assertEqual(rtl["ink_profile"], ltr["ink_profile"][::-1])

    def test_nothing_anchored_is_refused(self):
        with self.assertRaises(ta.Refused):
            ta.align(self.record([([], "ab")]), self.coords, self.source)


@unittest.skipUnless(HAVE_PIL, "Pillow required")
class Measure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = ta.measure(CREATIVE, ROOT, allow_fixture=True)
        cls.record = json.loads(CREATIVE.read_text())

    def test_valid_measurements_and_options_render(self):
        pa.check_measurements(self.m)
        self.assertEqual(self.m["tool"], ta.TOOL_VERSION)
        self.assertEqual(self.m["page"], "diary1")
        self.assertEqual(self.m["totals"]["lines"], len(self.record["lines"]))
        self.assertEqual(self.m["translation"]["anchored_lines"],
                         sum(1 for ln in self.record["lines"] if ln["source"]))
        self.assertIn("tests/fixtures/translations/p001-diary1-0/" + CREATIVE.name, self.m["inputs"])
        for key in pa.OPTIONS:
            score = pa.build_score(self.m, key)
            pa.parse_midi(pa.midi_file(score, 60))

    def test_variorum_block(self):
        v = self.m["variorum"]
        self.assertEqual(len(v["lines"]), len(self.m["lines"]))
        self.assertTrue(all(n == 0 for row in v["lines"] for n in row.values()))
        self.assertEqual(v["pieces"], [{"id": "p001", "kind": "poem", "versions": 2, "pages": 2}])
        self.assertEqual(pa.loop_revisions(self.m)[0], [])

    def test_sounds_unlike_the_source(self):
        page = json.loads((ROOT / "audio_build" / "measurements" / "diary1.json").read_text())
        a, b = pa.build_score(page, "2"), pa.build_score(self.m, "2")
        self.assertNotEqual(a["layers"]["line"]["events"], b["layers"]["line"]["events"])
        self.assertNotEqual(a["pulse"]["length_ticks"], b["pulse"]["length_ticks"])

    def test_deterministic_numbers_only(self):
        again = ta.measure(CREATIVE, ROOT, allow_fixture=True)
        self.assertEqual(pa.dump(self.m), pa.dump(again))
        body = pa.dump(self.m).decode()
        for ln in self.record["lines"]:
            self.assertNotIn(ln["text"], body)

    def test_guard_refuses_a_line(self):
        bad = copy.deepcopy(self.m)
        bad["translation"]["id"] = self.record["lines"][0]["text"]
        with self.assertRaises(ta.Refused):
            ta.no_text(bad, [ln["text"] for ln in self.record["lines"]])

    def test_fixture_needs_the_flag(self):
        with self.assertRaises(ta.Refused):
            ta.measure(CREATIVE, ROOT)

    def test_rtl_file_mirrors(self):
        rec = json.loads(LITERAL.read_text())
        rec["direction"] = "rtl"
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / LITERAL.name
            p.write_text(json.dumps(rec), encoding="utf-8")
            rtl = ta.measure(p, ROOT, allow_fixture=True)
        ltr = ta.measure(LITERAL, ROOT, allow_fixture=True)
        for a, b in zip(ltr["lines"], rtl["lines"]):
            self.assertEqual(b["ink_profile"], a["ink_profile"][::-1])
            self.assertAlmostEqual(b["box"][0], round(1 - a["box"][2], 4))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "m.json"
            self.assertEqual(ta.main(["measure", str(CREATIVE), "--out", str(out), "--allow-fixture"]), 0)
            self.assertEqual(json.loads(out.read_text())["totals"], self.m["totals"])
            self.assertEqual(ta.main(["measure", str(CREATIVE), "--out", str(out)]), 64)


if __name__ == "__main__":
    unittest.main()
