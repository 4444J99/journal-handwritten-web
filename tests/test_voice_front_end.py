"""Voice banks front end (issue #24): phone set, reverser rules, .vmk markup, script generator."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from voice_build import make_script, phones as ph, reverse_phones as rp, vmk

ROOT = Path(__file__).resolve().parents[1]


class PhoneSetTests(unittest.TestCase):
    def test_forty_one_phones_with_features(self):
        table = ph.table()
        self.assertEqual(len(table), 41)
        self.assertEqual(len(ph.vowels()), 15)
        self.assertEqual(len(ph.consonants()), 25)  # 24 CMUdict consonants plus the flap dx
        self.assertIn("pau", table)
        for entry in table.values():
            for key in ("arpabet", "ipa", "class", "voiced", "place", "manner", "respelling", "reversal"):
                self.assertIn(key, entry)
            self.assertIn(entry["class"], {"vowel", "stop", "fricative", "affricate", "nasal", "liquid", "glide", "silence"})

    def test_matches_the_pilot_phone_set(self):
        source = (ROOT / "audio_build" / "render.py").read_text(encoding="utf-8")
        line = next(l for l in source.splitlines() if l.startswith("PHONE_SET = "))
        pilot = set(line.split('"')[1].split())
        self.assertEqual(pilot, set(ph.table()))

    def test_split_and_validate(self):
        self.assertEqual(ph.split("IY1"), ("IY", "1"))
        self.assertEqual(ph.split("T"), ("T", None))
        for bad in ("IY", "T1", "XX", "", "iy1"):
            with self.assertRaises(ph.PhoneError):
                ph.split(bad)
        with self.assertRaises(ph.PhoneError):
            ph.validate("M IH1")

    def test_respelling_marks_primary_stress(self):
        self.assertEqual(ph.respell(["M", "IH1", "R", "ER0"]), "m-IH-r-ur")


class ReverserTests(unittest.TestCase):
    def test_affricates_split_and_flip(self):
        self.assertEqual(rp.reverse_word(["CH", "IH1", "N"])["phones"], ["N", "IH1", "SH", "T"])
        self.assertEqual(rp.reverse_word(["JH", "AH1", "M"])["phones"], ["M", "AH1", "ZH", "D"])

    def test_diphthongs_flip_and_keep_stress_on_the_nucleus(self):
        self.assertEqual(rp.reverse_word(["M", "AY1"])["phones"], ["IY0", "AA1", "M"])
        self.assertEqual(rp.reverse_word(["S", "EY2"])["phones"], ["IY0", "EH2", "S"])
        self.assertEqual(rp.reverse_word(["B", "OY1"])["phones"], ["IY0", "AO1", "B"])
        self.assertEqual(rp.reverse_word(["N", "AW1"])["phones"], ["UW0", "AA1", "N"])
        self.assertEqual(rp.reverse_word(["N", "OW1"])["phones"], ["UW0", "AO1", "N"])

    def test_aspiration_moves_before_the_vowel(self):
        self.assertEqual(rp.reverse_word(["P", "AE1", "T"])["phones"], ["T", "HH", "AE1", "P"])
        # Unstressed vowel after the stop: no aspiration.
        self.assertEqual(rp.reverse_word(["S", "IH1", "T", "IY0"])["phones"], ["IY0", "T", "IH1", "S"])
        # Voiced stop: no aspiration.
        self.assertEqual(rp.reverse_word(["B", "AE1", "D"])["phones"], ["D", "AE1", "B"])

    def test_er_and_syllabic_l_are_kept_and_flagged(self):
        out = rp.reverse_word(["M", "IH1", "R", "ER0"])
        self.assertEqual(out["phones"], ["ER0", "R", "IH1", "M"])
        self.assertEqual(out["flags"], [{"index": 0, "phone": "ER0", "rule": "keep_flag"}])
        out = rp.reverse_word(["L", "IH1", "T", "AH0", "L"])
        self.assertEqual(out["flags"], [{"index": 0, "phone": "L", "rule": "syllabic_check"}])
        self.assertEqual(rp.reverse_word(["L", "IH1", "T"])["flags"], [])

    def test_override_and_line_order(self):
        out = rp.reverse_word(["N", "OW1"], override=["OW1", "N"])
        self.assertEqual((out["phones"], out["source"]), (["OW1", "N"], "override"))
        line = rp.reverse_line([("a", ["AH0"]), ("ring", ["R", "IH1", "NG"])], {"a": ["AH1"]})
        self.assertEqual([w["word"] for w in line], ["ring", "a"])
        self.assertEqual(line[0]["phones"], ["NG", "IH1", "R"])
        self.assertEqual(line[1]["phones"], ["AH1"])

    def test_literal_reversal_round_trips(self):
        seq = ["S", "T", "R", "IY1", "M"]
        self.assertEqual(rp.literal(rp.literal(seq)), seq)

    def test_rejects_unknown_phones(self):
        with self.assertRaises(ph.PhoneError):
            rp.reverse_word(["Q", "AA1"])

    def test_cli(self):
        self.assertEqual(rp.main(["Q"]), 2)


class VmkTests(unittest.TestCase):
    def test_full_syntax(self):
        items = vmk.parse("^Hello{HH AH0 L OW1}, / <rev>the <perf>room</perf></rev> // <f0 180><rate 0.8>red.")
        words = vmk.words(items)
        self.assertEqual([w["key"] for w in words], ["hello", "the", "room", "red"])
        self.assertTrue(words[0]["accent"])
        self.assertEqual(words[0]["override"], ["HH", "AH0", "L", "OW1"])
        self.assertEqual(words[0]["punct"], ",")
        self.assertEqual([w["mode"] for w in words], ["forward", "redroom", "redroom", "forward"])
        self.assertEqual([w["perf"] for w in words], [False, False, True, False])
        self.assertEqual((words[3]["f0"], words[3]["rate"], words[3]["punct"]), (180.0, 0.8, "."))
        self.assertEqual([i["length"] for i in items if i["type"] == "pause"], ["short", "long"])

    def test_settings_persist_until_changed(self):
        words = vmk.words(vmk.parse("<f0 150>a b <f0 auto>c <rate 2>d"))
        self.assertEqual([w["f0"] for w in words], [150.0, 150.0, None, None])
        self.assertEqual([w["rate"] for w in words], [1.0, 1.0, 1.0, 2.0])

    def test_mirror_mode(self):
        self.assertEqual(vmk.words(vmk.parse("<mirror>a</mirror> b"))[0]["mode"], "mirror")

    def test_errors_carry_offsets(self):
        bad = {"<rev>a": "never closed", "a</rev>": "does not close", "<rev><mirror>a</mirror></rev>": "cannot overlap",
               "<rev><rev>a</rev></rev>": "already open", "{AA1} a": "must follow a word", "a{QQ}": "unknown phone",
               "a{}": "empty", "a{AA1}{AA1}": "one phoneme override", "<f0 9000>a": "outside", "<rate x>a": "needs a number",
               "<loud>a</loud>": "unknown tag", "^ /": "directly before", "a ^": "end of the text", "a{AA1": "unclosed", "<rev a": "malformed tag",
               "<rev x>a</rev>": "takes no argument"}
        for text, message in bad.items():
            with self.subTest(text=text):
                with self.assertRaises(vmk.VmkError) as caught:
                    vmk.parse(text)
                self.assertIn(message, str(caught.exception))
                self.assertIsInstance(caught.exception.offset, int)

    def test_unknown_words(self):
        items = vmk.parse("Two words{W ER1 D Z} two more")
        self.assertEqual(vmk.unknown_words(items, {"more": ["M", "AO1", "R"]}), ["two"])

    def test_typographic_quotes_match_the_pronunciation_keys(self):
        words = vmk.words(vmk.parse("“Hello,” don’t ‘go’"))
        self.assertEqual([w["key"] for w in words], ["hello", "don't", "go"])
        self.assertEqual(words[0]["punct"], ",”")

    def test_edge_set_matches_the_pronunciation_pipeline(self):
        source = (ROOT / "tools" / "pronunciation.py").read_text(encoding="utf-8")
        line = next(l for l in source.splitlines() if l.startswith("EDGE = "))
        self.assertEqual(eval(line.split("=", 1)[1]), vmk.EDGE)

    def test_leading_punctuation_only(self):
        items = vmk.parse("— word")
        self.assertEqual(items[0], {"type": "punct", "text": "—", "offset": 0})


class ScriptGeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="voice-script-")
        cls.out = Path(cls.tmp.name) / "script"
        cls.result = make_script.write(cls.out, carrier="say {} again")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_target_is_covered(self):
        self.assertEqual(len(make_script.targets()), 40 * 40 + 80)
        self.assertEqual(self.result["uncovered"], 0)
        coverage = json.loads((self.out / "coverage.json").read_text())
        self.assertEqual(coverage["uncovered"], [])
        self.assertEqual(len(coverage["by_target"]), 1680)

    def test_prompt_count_in_the_spec_range(self):
        # The spec expects roughly 1,000-1,400 prompts; packing two C-C targets per word brings it lower.
        self.assertTrue(800 <= self.result["prompts"] <= 1400, self.result["prompts"])

    def test_csv_columns_and_words(self):
        with (self.out / "script.csv").open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(list(rows[0]), ["id", "word_phones", "spelling_hint", "targets", "session", "take", "filename", "isolated"])
        self.assertEqual(len(rows), self.result["prompts"])
        claimed = set()
        for row in rows:
            tokens = [t.upper() if t[-1] not in "012" else t[:-1].upper() + t[-1] for t in row["word_phones"].split()]
            tokens = [t.replace("DX", "dx").replace("PAU", "pau") for t in tokens]
            ph.validate(tokens)
            self.assertEqual(sum(t.endswith("1") for t in tokens), 1, row)
            self.assertTrue(row["filename"].startswith(f"fwd_{row['session']}_{row['id']}_t1"))
            self.assertRegex(row["spelling_hint"], r"^\S+\[[a-z ]+\]$")
            bases = [ph.base(t) for t in tokens]
            seq = (["pau"] + bases + ["pau"]) if row["isolated"] == "yes" else bases
            pairs = {f"{a}-{b}" for a, b in zip(seq, seq[1:])}
            for target in row["targets"].split():
                self.assertIn(target, pairs)
                self.assertNotIn(target, claimed)
                claimed.add(target)
        self.assertEqual(len(claimed), 1680)

    def test_prompt_packet_is_readable_by_the_prompter(self):
        packet = json.loads((self.out / "prompts.json").read_text())
        self.assertEqual(packet["schema_version"], 1)
        self.assertTrue(packet["packet_id"])
        self.assertEqual(len(packet["prompts"]), self.result["prompts"])
        for prompt in packet["prompts"][:20]:
            for key in ("id", "section", "label", "instruction", "target", "take_number", "requires_decisions"):
                self.assertIn(key, prompt)
        carried = [p for p in packet["prompts"] if not p["isolated"]]
        self.assertTrue(carried[0]["target"]["respelling"].startswith("say "))
        self.assertTrue(all(not p["target"]["respelling"].startswith("say ") for p in packet["prompts"] if p["isolated"]))
        self.assertEqual(packet["author_decisions"]["D02"]["author"], None)

    def test_sessions(self):
        packet = json.loads((self.out / "prompts.json").read_text())
        self.assertEqual(packet["recording_request"]["sessions"], -(-self.result["prompts"] // 350))

    def test_deterministic_and_carrier_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            again = make_script.write(Path(tmp) / "a", carrier="say {} again")
            self.assertEqual(again["sha256"], self.result["sha256"])
            bare = make_script.write(Path(tmp) / "b")
            packet = json.loads((Path(tmp) / "b" / "prompts.json").read_text())
            self.assertIsNone(packet["carrier"])
            self.assertIn("pending decision D02", packet["prompts"][0]["instruction"])
            self.assertEqual(bare["prompts"], self.result["prompts"])

    def test_refusals(self):
        with self.assertRaises(FileExistsError):
            make_script.write(self.out)
        for carrier in ("no slot", "{} {}", "{}"):
            with self.assertRaises(ValueError):
                make_script.script(carrier)
        with self.assertRaises(ValueError):
            make_script.script(None, 0)

    def test_decision_topics_match_the_pilot(self):
        source = (ROOT / "audio_build" / "render.py").read_text(encoding="utf-8")
        for key, topic in make_script.DECISIONS.items():
            self.assertIn(f'"{key}": "{topic}"', source)


if __name__ == "__main__":
    unittest.main()
