"""Performed Red Room scripts A and B, and the stressed lexicon the voice engine reads (issue #24)."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

from voice_build import lexicon as vlex, perf_script as ps, phones as ph, reverse_phones as rp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import pronunciation as pn  # noqa: E402
from test_pronunciation import FakePron, fixture  # noqa: E402


class ScriptB(unittest.TestCase):
    SUMMARY = {"diphones": {"reversed": {"N-AH": 50, "AA-IY": 9, "AH-L": 20, "T-AA": 99, "S-T": 70, "IY-W": 20}}}

    def test_only_audible_pairs_ranked_by_count(self):
        rows, packet = ps.script_b(self.SUMMARY, count=10)
        self.assertEqual([r["target"] for r in rows], ["N-AH", "AH-L", "IY-W", "AA-IY"])
        self.assertEqual(packet["available_targets"], 4)
        self.assertEqual(ps.script_b(self.SUMMARY, count=2)[0][1]["target"], "AH-L")

    def test_each_word_holds_its_target_and_reverses_by_the_rules(self):
        rows, packet = ps.script_b(self.SUMMARY)
        for row, prompt in zip(rows, packet["prompts"]):
            word = prompt["target"]["forward_phones"]
            ph.validate(word)
            bases = [ph.base(p) for p in word]
            self.assertIn(tuple(row["target"].split("-")), set(zip(bases, bases[1:])))
            self.assertEqual(prompt["target"]["phones"], rp.reverse_word(word)["phones"])
            self.assertEqual(sum(p.endswith("1") for p in word), 1)
            self.assertEqual(row["filename"], f"perf_B_{row['id']}_t1.wav")

    def test_prompter_packet(self):
        _, packet = ps.script_b(self.SUMMARY)
        self.assertEqual(packet["schema_version"], 1)
        self.assertTrue(packet["packet_id"])
        self.assertIn("D05", packet["prompts"][0]["requires_decisions"])

    def test_committed_summary_gives_a_full_script(self):
        summary = json.loads((ROOT / "audio_build" / "pronunciation" / "summary.json").read_text())
        rows, packet = ps.script_b(summary)
        self.assertEqual(len(rows), min(200, packet["available_targets"]))
        self.assertGreater(len(rows), 50)

    def test_cli_writes_a_new_directory_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "s.json"
            summary.write_text(json.dumps(self.SUMMARY))
            out = Path(tmp) / "b"
            self.assertEqual(ps.main(["b", "--out", str(out), "--summary", str(summary)]), 0)
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["prompts.json", "script.csv"])
            self.assertEqual(ps.main(["b", "--out", str(out), "--summary", str(summary)]), 2)
            self.assertEqual(ps.main(["b", "--out", str(Path(tmp) / "c"), "--summary", str(summary), "--count", "0"]), 2)


class ScriptA(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        fixture(self.root, ["red room red", "the read room", "the red"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_most_frequent_resolved_words_reversed(self):
        words = ps.corpus_words(self.root, FakePron())
        self.assertEqual(sorted(w[0] for w in words), ["red", "room", "the"])  # "read" has variants: not resolved
        rows, packet = ps.script_a(words, count=2)
        self.assertEqual([r["word"] for r in rows], ["red", "room"])  # red x3; room and the x2, ties by word
        self.assertEqual(rows[0]["forward_phones"], "R EH1 D")
        self.assertEqual(rows[0]["reversed_phones"], "D EH1 R")
        self.assertEqual(packet["available_words"], 3)
        self.assertIn("do not commit", packet["notes"][0])

    def test_overrides_and_flags(self):
        rows, _ = ps.script_a([("mirror", ["M", "IH1", "R", "ER0"], 4), ("no", ["N", "OW1"], 2)],
                              overrides={"no": ["OW1", "N"]})
        self.assertEqual(rows[0]["review_flags"], "ER0:keep_flag")
        self.assertEqual(rows[1]["reversed_phones"], "OW1 N")


class StressedLexicon(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        fixture(self.root, ["red room", "all-seeing the"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_stressed_export_loads_into_the_engine_format(self):
        doc = pn.lexicon(self.root, FakePron(), "reviewed", stressed=True)
        lex = vlex.from_doc(doc)
        self.assertEqual(lex["red"], ["R", "EH1", "D"])
        self.assertEqual(lex["all-seeing"], ["AO1", "L", "S", "IY1", "IH0", "NG"])
        bare = pn.lexicon(self.root, FakePron(), "reviewed")
        self.assertEqual(bare["lexicon"]["red"], ["R", "EH", "D"])
        with self.assertRaises(vlex.LexiconError):
            vlex.from_doc(bare)

    def test_with_stress(self):
        self.assertEqual(pn.with_stress(["M", "IH", "N", "AH"], [1, 0]), ["M", "IH1", "N", "AH0"])
        for stress in ([1], [1, 0, 2]):
            with self.assertRaises(pn.Refused):
                pn.with_stress(["M", "IH", "N", "AH"], stress)

    def test_refusals(self):
        for doc in (None, {"schema": "x"}, {"schema": vlex.SCHEMA, "stressed": True},
                    {"schema": vlex.SCHEMA, "stressed": True, "lexicon": {"a": ["AH"]}}):
            with self.assertRaises(vlex.LexiconError):
                vlex.from_doc(doc)


if __name__ == "__main__":
    unittest.main()
