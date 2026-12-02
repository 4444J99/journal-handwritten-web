"""Tests for tools/variorum_diff.py -- the deterministic inter-strata diff (JHW #198, step 4).

Fixture lines are neutral test sentences, not poem text. The p001 test reads
the two real versions from source/canonical.json and asserts only structure
(every coordinate resolves, the result is reproducible), never line text.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import validate_coord  # noqa: E402
import variorum_diff  # noqa: E402
from variorum_ast import Enricher, build_piece_ast  # noqa: E402

NO_ENRICH = Enricher(enabled=False)


def ast(lines, stratum="r0", parent=None, piece="t001"):
    rows = [(stanza, f"L{i + 1:02d}", text) for i, (stanza, text) in enumerate(lines)]
    return build_piece_ast(piece, rows, slot="001", stratum=stratum,
                           parent_stratum_id=parent, enricher=NO_ENRICH)


def with_morphemes(tree, coord, parts):
    for line in tree["lines"]:
        for word in line["words"]:
            if word["coord"] == coord:
                word["morphemes"] = [{"id": f"m{i + 1}", "text": p} for i, p in enumerate(parts)]
                return tree
    raise AssertionError(f"no word {coord}")


class DiffOps(unittest.TestCase):
    def test_identical_strata_have_no_ops(self):
        a = ast([("P01", "the red door opens")])
        b = ast([("P01", "the red door opens")], stratum="r1", parent="r0")
        d = variorum_diff.diff_asts(a, b)
        self.assertEqual(d["ops"], [])
        self.assertEqual(d["summary"]["equal"], 4)
        self.assertEqual(d["summary"]["relined"], 0)

    def test_substitute_insert_delete(self):
        a = ast([("P01", "the red door opens slowly")])
        b = ast([("P01", "the blue door now opens")], stratum="r1", parent="r0")
        d = variorum_diff.diff_asts(a, b)
        kinds = [o["op"] for o in d["ops"]]
        self.assertEqual(kinds, ["substitute", "insert", "delete"])
        sub, ins, dele = d["ops"]
        self.assertEqual(sub["parent"], ["P01.S01.L01.W02"])
        self.assertEqual(sub["child"], ["P01.S01.L01.W02"])
        self.assertEqual((sub["parent_text"], sub["child_text"]), (["red"], ["blue"]))
        self.assertEqual((ins["parent"], ins["child"]), ([], ["P01.S01.L01.W04"]))
        self.assertEqual((dele["parent"], dele["child"]), (["P01.S01.L01.W05"], []))
        self.assertEqual(d["summary"]["substitute"], 1)
        self.assertEqual(d["summary"]["insert"], 1)
        self.assertEqual(d["summary"]["delete"], 1)

    def test_at_is_the_parent_index_where_each_op_starts(self):
        a = ast([("P01", "the red door opens slowly")])
        b = ast([("P01", "the blue door now opens")], stratum="r1", parent="r0")
        self.assertEqual([o["at"] for o in variorum_diff.diff_asts(a, b)["ops"]], [1, 3, 4])
        c = ast([("P01", "go now, quickly")])
        d = ast([("P01", "go now; quickly")], stratum="r1", parent="r0")
        self.assertEqual([o["at"] for o in variorum_diff.diff_asts(c, d)["ops"]], [1])

    def test_punctuation_change_is_repunctuate_not_substitute(self):
        a = ast([("P01", "go now, quickly")])
        b = ast([("P01", "go now; quickly")], stratum="r1", parent="r0")
        d = variorum_diff.diff_asts(a, b)
        self.assertEqual([o["op"] for o in d["ops"]], ["repunctuate"])
        self.assertEqual(d["ops"][0]["parent_text"], ["now,"])
        self.assertEqual(d["ops"][0]["child_text"], ["now;"])

    def test_leading_punctuation_is_compared(self):
        a = ast([("P01", "“go now")])
        b = ast([("P01", "go now")], stratum="r1", parent="r0")
        d = variorum_diff.diff_asts(a, b)
        self.assertEqual([o["op"] for o in d["ops"]], ["repunctuate"])
        self.assertEqual(d["ops"][0]["parent_text"], ["“go"])   # surface order: the quote opens the word
        self.assertEqual(d["ops"][0]["child_text"], ["go"])

    def test_leading_and_trailing_punctuation_are_kept_apart(self):
        a = ast([("P01", "“go")])
        b = ast([("P01", "go“")], stratum="r1", parent="r0")
        d = variorum_diff.diff_asts(a, b)
        self.assertEqual([(o["op"], o["parent_text"], o["child_text"]) for o in d["ops"]],
                         [("repunctuate", ["“go"], ["go“"])])

    def test_substitution_text_keeps_leading_punctuation(self):
        a = ast([("P01", "“go now")])
        b = ast([("P01", "“run now")], stratum="r1", parent="r0")
        d = variorum_diff.diff_asts(a, b)
        self.assertEqual([(o["op"], o["parent_text"], o["child_text"]) for o in d["ops"]],
                         [("substitute", ["“go"], ["“run"])])

    def test_punctuation_only_lines_are_compared(self):
        a = ast([("P01", "one"), ("P02", "* * *"), ("P03", "two")])
        b = ast([("P01", "one"), ("P02", "— — —"), ("P03", "two")], stratum="r1", parent="r0")
        d = variorum_diff.diff_asts(a, b)
        self.assertEqual([(o["op"], o["at"], o["parent_text"], o["child_text"]) for o in d["ops"]],
                         [("repunctuate", 0, ["one\n***"], ["one\n———"])])
        first = ast([("P01", "* * *"), ("P02", "one")])
        later = ast([("P01", "— — —"), ("P02", "one")], stratum="r1", parent="r0")
        d = variorum_diff.diff_asts(first, later)
        self.assertEqual([(o["op"], o["parent_text"]) for o in d["ops"]], [("repunctuate", ["***\none"])])
        same = ast([("P01", "one"), ("P02", "* * *")], stratum="r1", parent="r0")
        self.assertEqual(variorum_diff.diff_asts(ast([("P01", "one"), ("P02", "* * *")]), same)["ops"], [])

    def test_pieces_of_punctuation_only_are_compared(self):
        a = ast([("P01", "* * *")])
        b = ast([("P01", "— — —")], stratum="r1", parent="r0")
        d = variorum_diff.diff_asts(a, b)
        self.assertEqual([(o["op"], o["at"], o["parent"], o["child"], o["parent_text"], o["child_text"])
                          for o in d["ops"]], [("repunctuate", 0, [], [], ["***"], ["———"])])
        self.assertEqual((d["summary"]["parent_words"], d["summary"]["child_words"]), (0, 0))
        self.assertEqual(variorum_diff.diff_asts(a, ast([("P01", "* * *")], stratum="r1", parent="r0"))["ops"], [])

    def test_relineation_keeps_matches_and_counts_moves(self):
        a = ast([("P01", "one two three four")])
        b = ast([("P01", "one two"), ("P01", "three four")], stratum="r1", parent="r0")
        d = variorum_diff.diff_asts(a, b)
        self.assertEqual(d["ops"], [])
        self.assertEqual(d["summary"]["relined"], 2)

    def test_morpheme_breakdown_on_one_for_one_substitution(self):
        a = with_morphemes(ast([("P01", "an unmasked face")]), "P01.S01.L01.W02", ["un", "mask", "ed"])
        b = with_morphemes(ast([("P01", "an halfmasked face")], stratum="r1", parent="r0"),
                           "P01.S01.L01.W02", ["half", "mask", "ed"])
        d = variorum_diff.diff_asts(a, b)
        (sub,) = d["ops"]
        self.assertEqual(sub["morphemes"], [{
            "op": "substitute", "parent": ["P01.S01.L01.W02.m1"], "child": ["P01.S01.L01.W02.m1"],
            "parent_text": ["un"], "child_text": ["half"]}])

    def test_unenriched_words_get_no_morpheme_breakdown(self):
        a = ast([("P01", "an unmasked face")])
        b = ast([("P01", "an halfmasked face")], stratum="r1", parent="r0")
        (sub,) = variorum_diff.diff_asts(a, b)["ops"]
        self.assertNotIn("morphemes", sub)

    def test_refuses_other_piece_and_wrong_parent(self):
        a = ast([("P01", "a b")])
        with self.assertRaises(variorum_diff.DiffError):
            variorum_diff.diff_asts(a, ast([("P01", "a b")], stratum="r1", parent="r0", piece="t002"))
        with self.assertRaises(variorum_diff.DiffError):
            variorum_diff.diff_asts(a, ast([("P01", "a b")], stratum="r2", parent="r1"))

    def test_attach_does_not_mutate_child(self):
        a = ast([("P01", "a b")])
        b = ast([("P01", "a c")], stratum="r1", parent="r0")
        out = variorum_diff.attach(b, a)
        self.assertNotIn("diff_from_parent_json", b)
        self.assertEqual(out["diff_from_parent_json"]["schema"], variorum_diff.SCHEMA)


class CanonicalPair(unittest.TestCase):
    """p001 has two versions in source/canonical.json (diary1, diary62a)."""

    def setUp(self):
        self.parent, self.child = variorum_diff.build_pair(ROOT, "p001", "p001-diary1-0", "p001-diary62a-0")

    def test_every_coordinate_resolves_in_its_stratum(self):
        d = variorum_diff.diff_asts(self.parent, self.child)
        self.assertTrue(d["ops"])
        for op in d["ops"]:
            for c in op["parent"]:
                validate_coord.resolve(self.parent, c)
            for c in op["child"]:
                validate_coord.resolve(self.child, c)

    def test_summary_accounts_for_every_word(self):
        d = variorum_diff.diff_asts(self.parent, self.child)
        s = d["summary"]
        parent_in_ops = sum(len(o["parent"]) for o in d["ops"] if o["op"] != "repunctuate")
        child_in_ops = sum(len(o["child"]) for o in d["ops"] if o["op"] != "repunctuate")
        self.assertEqual(s["equal"] + parent_in_ops, s["parent_words"])
        self.assertEqual(s["equal"] + child_in_ops, s["child_words"])

    def test_reproducible(self):
        one = json.dumps(variorum_diff.diff_asts(self.parent, self.child), sort_keys=True)
        p2, c2 = variorum_diff.build_pair(ROOT, "p001", "p001-diary1-0", "p001-diary62a-0")
        self.assertEqual(one, json.dumps(variorum_diff.diff_asts(p2, c2), sort_keys=True))

    def test_build_pair_refuses_version_from_another_piece(self):
        with self.assertRaisesRegex(variorum_diff.DiffError, "does not belong"):
            variorum_diff.build_pair(ROOT, "p001", "p001-diary1-0", "p002-diary2-0")

    def test_cli_writes_diff_and_embedded_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, emb = Path(tmp) / "d.json", Path(tmp) / "c.json"
            r = subprocess.run([sys.executable, str(ROOT / "tools" / "variorum_diff.py"), "--repo", str(ROOT),
                                "--piece", "p001", "--parent-version", "p001-diary1-0",
                                "--version", "p001-diary62a-0", "--out", str(out), "--embed", str(emb)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(out.read_text())["schema"], variorum_diff.SCHEMA)
            child = json.loads(emb.read_text())
            self.assertEqual(child["diff_from_parent_json"], json.loads(out.read_text()))

    def test_cli_refuses_mismatched_asts(self):
        with tempfile.TemporaryDirectory() as tmp:
            pa, ch = Path(tmp) / "a.json", Path(tmp) / "b.json"
            pa.write_text(json.dumps(ast([("P01", "a b")])))
            ch.write_text(json.dumps(ast([("P01", "a b")], stratum="r1", parent="r0", piece="t002")))
            r = subprocess.run([sys.executable, str(ROOT / "tools" / "variorum_diff.py"),
                                "--parent-ast", str(pa), "--child-ast", str(ch)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertIn("different pieces", r.stderr)


if __name__ == "__main__":
    unittest.main()
