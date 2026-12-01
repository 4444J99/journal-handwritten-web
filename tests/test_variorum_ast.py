"""Tests for tools/variorum_ast.py -- the canonical tokenizer + AST builder.

The record's own example lines are the spec fixture (they do not exist in
source/canonical.json -- see docs/integration/variorum-ast-store.md); the
p001 golden fixture uses p001's real lines from source/canonical.json.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import variorum_ast  # noqa: E402
from variorum_ast import Enricher, build_line_ast, build_piece_ast, load_canonical_piece  # noqa: E402

NO_ENRICH = Enricher(enabled=False)

try:
    import spacy  # noqa: F401
    import morphseg  # noqa: F401
    NLP = True
except Exception:
    NLP = False

try:
    import pronouncing  # noqa: F401
    PRONOUNCING = True
except Exception:
    PRONOUNCING = False


def _morphseg_model_cached():
    """True only if morphseg's English model is fully on disk. Its first
    load downloads the model from the HF Hub, which stalls the gate on a
    bare checkout (no cached model, no working route to the hub); the
    enrichment test must skip there, not download. A snapshot dir with no
    files, or a blobs dir with .incomplete parts, is not a usable model:
    snapshot_download still returns its path in that state, so check the
    files, not just the call."""
    try:
        from huggingface_hub import snapshot_download
        snap = Path(snapshot_download("Morphological-Segmentation/en",
                                      local_files_only=True))
        if not any(p.is_file() for p in snap.iterdir()):
            return False
        blobs = snap.parent.parent / "blobs"
        if blobs.is_dir() and any(p.suffix == ".incomplete"
                                  for p in blobs.iterdir()):
            return False
        return True
    except Exception:
        return False


NLP_MODEL = NLP and _morphseg_model_cached()

# The record's running example (JHW #198): L01/L02 of JHW.001-C01.
EXAMPLE_LINES = [
    ("P01", "L01", "When is it for? Who is it"),
    ("P01", "L02", "for\u2014this unmasked iron"),
]


def build_example(enricher=NO_ENRICH):
    return build_piece_ast("p001", EXAMPLE_LINES, enricher=enricher)


class CanonicalTokenizerTest(unittest.TestCase):
    def test_for_em_dash_this_is_four_words(self):
        """spaCy splits for—this into three tokens; the canonical tokenizer
        must not: W01=for (+.p1 em-dash), W02=this, W03=unmasked, W04=iron."""
        ast = build_example()
        line = ast["lines"][1]
        self.assertEqual([w["text"] for w in line["words"]],
                         ["for", "this", "unmasked", "iron"])
        self.assertEqual(line["words"][0]["punct"], [{"id": "p1", "g": "\u2014"}])
        self.assertEqual(line["words"][0]["coord"], "P01.S02.L02.W01")
        self.assertEqual(line["words"][2]["coord"], "P01.S02.L02.W03")

    def test_sentence_ids_are_poem_global(self):
        """'for?' ends S01 mid-line; 'Who is it' starts S02, which continues
        across the line break into L02 -- S never restarts per stanza."""
        ast = build_example()
        l01 = [w["sentence_id"] for w in ast["lines"][0]["words"]]
        l02 = [w["sentence_id"] for w in ast["lines"][1]["words"]]
        self.assertEqual(l01, ["S01", "S01", "S01", "S01", "S02", "S02", "S02"])
        self.assertEqual(l02, ["S02", "S02", "S02", "S02"])

    def test_hyphenated_compound_is_one_word(self):
        ast = build_piece_ast("p001", [("P01", "L01", "half-masked iron")],
                              enricher=NO_ENRICH)
        words = ast["lines"][0]["words"]
        self.assertEqual([w["text"] for w in words], ["half-masked", "iron"])
        self.assertEqual(len(words[0]["chars"]), 11)  # hyphen is a char, not punct
        self.assertEqual(words[0]["punct"], [])

    def test_punctuation_never_counted_in_chars(self):
        ast = build_piece_ast("p001", [("P01", "L01", "stone.")],
                              enricher=NO_ENRICH)
        word = ast["lines"][0]["words"][0]
        self.assertEqual([c["g"] for c in word["chars"]], list("stone"))
        self.assertEqual(word["punct"], [{"id": "p1", "g": "."}])

    def test_standalone_question_mark_attaches_and_advances(self):
        """'Gone ?' keeps its '?' as W.p1 and still ends the sentence."""
        ast = build_piece_ast(
            "p001",
            [("P01", "L01", "Gone ?"), ("P01", "L02", "That frown")],
            enricher=NO_ENRICH)
        gone = ast["lines"][0]["words"][0]
        self.assertEqual(gone["punct"], [{"id": "p1", "g": "?"}])
        self.assertEqual(ast["lines"][1]["words"][0]["sentence_id"], "S02")

    def test_trailing_em_dash_attaches(self):
        ast = build_piece_ast("p001", [("P01", "L01", "The walls \u2014")],
                              enricher=NO_ENRICH)
        self.assertEqual(ast["lines"][0]["words"][-1]["punct"],
                         [{"id": "p1", "g": "\u2014"}])


    def test_ellipsis_run_ends_a_sentence_once(self):
        """'fake ...' is one sentence end; each dot must not burn a sentence id."""
        ast = build_piece_ast(
            "p001",
            [("P01", "L01", "fake ..."), ("P01", "L02", "Somewhere in the middle")],
            enricher=NO_ENRICH)
        self.assertEqual(ast["lines"][0]["words"][0]["punct"],
                         [{"id": "p1", "g": "."}, {"id": "p2", "g": "."}, {"id": "p3", "g": "."}])
        self.assertEqual(ast["lines"][1]["words"][0]["sentence_id"], "S02")

    def test_trailing_ellipsis_run_ends_a_sentence_once(self):
        ast = build_piece_ast(
            "p001",
            [("P01", "L01", "well ..."), ("P01", "L02", "fine ?!"), ("P01", "L03", "Next")],
            enricher=NO_ENRICH)
        self.assertEqual(ast["lines"][1]["words"][0]["sentence_id"], "S02")
        self.assertEqual(ast["lines"][2]["words"][0]["sentence_id"], "S03")


class EnrichmentFallbackTest(unittest.TestCase):
    def test_without_stack_nodes_still_carry_shape(self):
        ast = build_example()
        word = ast["lines"][1]["words"][2]  # unmasked
        self.assertEqual(word["ud"], {"lemma": "unmasked", "upos": "X", "feats": {}})
        self.assertEqual(word["morphemes"], [])
        self.assertEqual(word["syllables"],
                         [{"id": "s1", "text": "unmasked", "stress": "?"}])
        self.assertEqual(ast["enrichment"],
                         {"spacy": False, "morphseg": False,
                          "pronouncing": False, "pyphen": False})

    @unittest.skipUnless(NLP_MODEL, "spaCy + morphseg + cached English model not available")
    def test_with_stack_unmasked_segments(self):
        ast = build_example(enricher=Enricher(enabled=True))
        word = ast["lines"][1]["words"][2]  # unmasked
        self.assertEqual([m["text"] for m in word["morphemes"]],
                         ["un", "mask", "ed"])
        self.assertEqual(word["ud"]["upos"], "VERB")
        self.assertTrue(word["ud"]["lemma"])
        self.assertTrue(word["syllables"])
        self.assertTrue(all(s["stress"] in ("/", "u", "?")
                            for s in word["syllables"]))


class SyllableSplitTest(unittest.TestCase):
    """Syllables partition the word (JHW #200 R4): parts come from pyphen's
    break positions on the word itself, never padded with empty syllables."""

    class StubPyphen:
        def __init__(self, positions):
            self._positions = positions

        def positions(self, word):
            return self._positions

    def enricher(self, positions):
        e = Enricher(enabled=True)
        e._tried = True  # no spaCy load; only the stub hyphenation dictionary
        e.pyphen_dic = self.StubPyphen(positions)
        return e

    def test_split_rejoins_the_word_and_keeps_an_internal_hyphen(self):
        e = self.enricher([5])
        self.assertEqual(e.split("well-known"), ["well-", "known"])
        e = self.enricher([0, 2, 2, 4, 9])
        self.assertEqual(e.split("zqxwvbn"), ["zq", "xw", "vbn"])

    def test_unknown_word_gets_parts_with_unknown_stress(self):
        sylls = self.enricher([2, 4]).syllables("zqxwvbn")
        self.assertEqual(sylls, [{"id": "s1", "text": "zq", "stress": "?"},
                                 {"id": "s2", "text": "xw", "stress": "?"},
                                 {"id": "s3", "text": "vbn", "stress": "?"}])

    @unittest.skipUnless(PRONOUNCING, "pronouncing not installed")
    def test_stress_only_when_cmu_count_matches_the_split(self):
        # "every" is three syllables in CMU; a two-way split keeps the parts
        # and marks stress unknown instead of padding an empty third syllable.
        sylls = self.enricher([2]).syllables("every")
        self.assertEqual([s["text"] for s in sylls], ["ev", "ery"])
        self.assertEqual({s["stress"] for s in sylls}, {"?"})
        sylls = self.enricher([2, 3]).syllables("every")
        self.assertEqual([s["text"] for s in sylls], ["ev", "e", "ry"])
        self.assertEqual(sylls[0]["stress"], "/")
        # One CMU syllable: the whole word, stressed, whatever the split says.
        self.assertEqual(self.enricher([3]).syllables("strength"), [{"id": "s1", "text": "strength", "stress": "/"}])


class P001GoldenFixtureTest(unittest.TestCase):
    def test_p001_loads_twenty_two_lines_six_stanzas(self):
        lines, source = load_canonical_piece(ROOT, "p001")
        self.assertEqual(len(lines), 22)
        self.assertEqual(lines[0], ("P01", "L01", "The walls"))
        self.assertEqual(lines[-1][0], "P06")
        self.assertEqual(source["version_id"], "p001-diary1-0")

    def test_p001_build_validates(self):
        import validate_coord
        lines, source = load_canonical_piece(ROOT, "p001")
        ast = build_piece_ast("p001", lines, enricher=NO_ENRICH, source=source)
        self.assertEqual(ast["canonical_label"], "JHW.001-C01.r0")
        self.assertEqual(validate_coord.validate_ast(ast), [])

    def test_cli_builds_p001(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "p001.json"
            p = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "variorum_ast.py"),
                 "--piece", "p001", "--repo", str(ROOT),
                 "--no-enrich", "--out", str(out)],
                capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            ast = json.loads(out.read_text())
            self.assertEqual(len(ast["lines"]), 22)
            self.assertEqual(sum(len(l["words"]) for l in ast["lines"]), 86)




class EveryCanonicalVersionTest(unittest.TestCase):
    """The same gate tools/check.py runs: no version in source/canonical.json may
    produce coordinates the validator rejects."""

    def test_check_gate_reports_no_problems(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import check
        self.assertEqual(check.verify_variorum_coordinates(ROOT), [])


if __name__ == "__main__":
    unittest.main()
