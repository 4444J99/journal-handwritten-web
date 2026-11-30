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
