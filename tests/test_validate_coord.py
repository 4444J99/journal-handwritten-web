"""Tests for tools/validate_coord.py -- the frozen coordinate grammar."""
import copy
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import validate_coord  # noqa: E402
from validate_coord import parse_coord, resolve, validate_ast  # noqa: E402
import variorum_ast  # noqa: E402
from variorum_ast import Enricher, build_piece_ast  # noqa: E402

NO_ENRICH = Enricher(enabled=False)

EXAMPLE_LINES = [
    ("P01", "L01", "When is it for? Who is it"),
    ("P01", "L02", "for\u2014this unmasked iron"),
]


def build_example():
    return build_piece_ast("p001", EXAMPLE_LINES, enricher=NO_ENRICH)


class ParseTest(unittest.TestCase):
    def test_valid_addresses_parse(self):
        c = parse_coord("P01.S02.L02.W01")
        self.assertEqual((c["P"], c["S"], c["L"], c["W"]), (1, 2, 2, 1))
        self.assertIsNone(c["sub"])
        c = parse_coord("P02.S03.L07.W04.m2")
        self.assertEqual((c["sub"], c["sub_n"]), ("m", 2))
        c = parse_coord("P02.S03.L07.W04.m2.C03")
        self.assertEqual((c["sub"], c["sub_n"], c["C"]), ("m", 2, 3))
        c = parse_coord("P01.S02.L02.W01.p1")
        self.assertEqual(c["p"], 1)
        c = parse_coord("JHW.001-C01.r0:P01.S01.L01.W01")
        self.assertEqual(c["piece"], {"slot": "001", "genesis": "C",
                                      "genesis_no": "01", "stratum": "r0"})

    def test_invalid_addresses_rejected(self):
        for bad in ("P1.S01.L01.W01", "L07", "P01.S01.L01.W01.x1",
                    "P01.S01.L01.W01.m", "P01.S01.L01.W01.C3",
                    "JHW.001-A01.r0:P01.S01.L01.W01", "",
                    "P01.S01.L01.W01.p0"):
            with self.assertRaises(ValueError, msg=bad):
                parse_coord(bad)


class ValidateAstTest(unittest.TestCase):
    def test_record_example_validates(self):
        self.assertEqual(validate_ast(build_example()), [])

    def test_character_grouping_must_match_canonical_units(self):
        ast = build_example()
        word = ast["lines"][0]["words"][0]
        word["chars"] = [{"id": "C01", "g": word["text"]}]
        self.assertTrue(any("canonical character units" in e for e in validate_ast(ast)))

    def test_dangling_anchor_rejected(self):
        ast = build_example()
        ast["apparatus_notes"] = [{"id": "n1", "target_coord": "P01.S02.L02.W09"}]
        errors = validate_ast(ast)
        self.assertTrue(any("W09" in e and "dangles" in e for e in errors), errors)

    def test_anchor_to_real_node_passes(self):
        ast = build_example()
        ast["apparatus_notes"] = [{"id": "n1", "target_coord": "P01.S02.L02.W03"}]
        self.assertEqual(validate_ast(ast), [])

    def test_non_r0_without_parent_rejected(self):
        ast = build_example()
        ast["stratum"] = "r1"
        errors = validate_ast(ast)
        self.assertTrue(any("parent_stratum_id" in e for e in errors), errors)

    def test_r0_with_parent_rejected(self):
        ast = build_example()
        ast["parent_stratum_id"] = "r0"
        errors = validate_ast(ast)
        self.assertTrue(any("r0 must not declare" in e for e in errors), errors)

    def test_sentence_restart_rejected(self):
        ast = build_example()
        # Force the L02 words back to S01: a restart after S02.
        for word in ast["lines"][1]["words"]:
            word["sentence_id"] = "S01"
            word["coord"] = word["coord"].replace(".S02.", ".S01.")
        errors = validate_ast(ast)
        self.assertTrue(any("restarts" in e for e in errors), errors)

    def test_line_number_gap_rejected(self):
        ast = build_example()
        ast["lines"][1]["id"] = "L05"
        errors = validate_ast(ast)
        self.assertTrue(any("poem-total" in e for e in errors), errors)

    def test_out_of_range_subword_rejected(self):
        ast = build_example()
        with self.assertRaises(ValueError):
            resolve(ast, "P01.S02.L02.W03.m9")
        with self.assertRaises(ValueError):
            resolve(ast, "P01.S02.L02.W01.p2")  # for has only .p1

    def test_resolve_punct_and_char(self):
        ast = build_example()
        _, node = resolve(ast, "P01.S02.L02.W01.p1")
        self.assertEqual(node, {"id": "p1", "g": "\u2014"})
        _, node = resolve(ast, "P01.S02.L02.W03.C03")
        self.assertEqual(node, {"id": "C03", "g": "m"})


class SubwordSpanTest(unittest.TestCase):
    """Rule R4 of the #200 draft: syllables partition the word; a morpheme
    char_span lies inside the word, matches its text and is contiguous."""

    def word(self, **extra):
        w = {"coord": "P01.S01.L01.W01", "text": "unmasked", "chars": [{}] * 8,
             "syllables": [{"id": "s1", "text": "un", "stress": "u"},
                           {"id": "s2", "text": "masked", "stress": "/"}],
             "morphemes": [{"id": "m1", "text": "un", "char_span": [0, 2]},
                           {"id": "m2", "text": "mask", "char_span": [2, 6]},
                           {"id": "m3", "text": "ed", "char_span": [6, 8]}]}
        w.update(extra)
        return w

    def test_a_partitioned_word_passes(self):
        self.assertEqual(validate_coord.subword_span_errors(self.word()), [])
        self.assertEqual(validate_coord.subword_span_errors(self.word(morphemes=[], syllables=[])), [])

    def test_an_empty_syllable_is_rejected(self):
        w = self.word(syllables=[{"id": "s1", "text": "unmasked", "stress": "/"},
                                 {"id": "s2", "text": "", "stress": "u"}])
        errors = validate_coord.subword_span_errors(w)
        self.assertTrue(any("empty syllable" in e for e in errors), errors)

    def test_syllables_that_do_not_rejoin_the_word_are_rejected(self):
        w = self.word(text="well-known", chars=[{}] * 10,
                      syllables=[{"id": "s1", "text": "well", "stress": "?"},
                                 {"id": "s2", "text": "known", "stress": "?"}], morphemes=[])
        self.assertTrue(any("do not concatenate" in e for e in validate_coord.subword_span_errors(w)))

    def test_syllable_ids_must_run_in_order(self):
        w = self.word()
        w["syllables"][1]["id"] = "s3"
        self.assertTrue(any("!= s2" in e for e in validate_coord.subword_span_errors(w)))

    def test_morpheme_spans_are_bounded_matching_and_contiguous(self):
        cases = {
            "out of bounds": [{"id": "m1", "text": "unmasked", "char_span": [0, 9]}],
            "does not match": [{"id": "m1", "text": "um", "char_span": [0, 2]},
                               {"id": "m2", "text": "masked", "char_span": [2, 8]}],
            "not contiguous": [{"id": "m1", "text": "un", "char_span": [0, 2]},
                               {"id": "m2", "text": "ked", "char_span": [5, 8]}],
            "!= m2": [{"id": "m1", "text": "un", "char_span": [0, 2]},
                      {"id": "m5", "text": "masked", "char_span": [2, 8]}],
        }
        for message, morphemes in cases.items():
            with self.subTest(message):
                errors = validate_coord.subword_span_errors(self.word(morphemes=morphemes))
                self.assertTrue(any(message in e for e in errors), errors)

    def test_canonical_morphemes_without_spans_are_not_position_checked(self):
        w = self.word(morphemes=[{"id": "m1", "text": "man"}, {"id": "m2", "text": "ly"}])
        self.assertEqual(validate_coord.subword_span_errors(w), [])

    def test_validate_ast_reports_a_bad_syllable(self):
        ast = build_example()
        ast["lines"][0]["words"][0]["syllables"].append({"id": "s2", "text": "", "stress": "u"})
        self.assertTrue(any("empty syllable" in e for e in validate_ast(ast)))


class CliTest(unittest.TestCase):
    def test_cli_validates_p001(self):
        p = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "validate_coord.py"),
             "--piece", "p001", "--repo", str(ROOT), "--no-enrich"],
            capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("VALID: p001 JHW.001-C01.r0", p.stdout)


if __name__ == "__main__":
    unittest.main()
