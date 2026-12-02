#!/usr/bin/env python3
"""Tests for the Key Sheet / page:line:word book cipher tool (issue #52).

    python3 -m unittest tests.test_key_sheet -v

Every key here is synthetic (marked `synthetic-fixture-not-authored`) and
every sentence is a run of placeholder symbols `a`, `b`, `c`: no author key,
no hidden sentence, no clue and no poem text is read or written.
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import key_sheet as ks  # noqa: E402
import source_regions as sr  # noqa: E402

PILOT = ROOT / "docs/pilots/t08-p001/p001.source-regions.json"
POLICY = ROOT / "docs/pilots/t08-p001/visibility-policy.json"
FIXTURES = ROOT / "docs/pilots/t08-p001/fixtures"
TOOL = ROOT / "tools/key_sheet.py"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def words(manifest: dict) -> list[dict]:
    return [a for a in manifest["atoms"] if a["unit"] == "word"]


def entry(atom: dict, symbol: str) -> dict:
    return {"symbol": symbol, "page_id": atom["page_id"], "line_id": atom["source_ids"]["line_id"],
            "word_ordinal": atom["source_ids"]["word_ordinal"], "atom_id": atom["atom_id"]}


def synthetic_key(manifest: dict, **extra) -> dict:
    w = words(manifest)
    key = {"schema": ks.KEY_SCHEMA, "key_id": "synthetic-key-test", "status": ks.SYNTHETIC_STATUS,
           "source_piece_id": "p001", "source_version_id": "p001-diary1-0",
           "alphabet": ["a", "b", "c"],
           "entries": [entry(w[0], "a"), entry(w[1], "b"), entry(w[2], "c")]}
    key.update(extra)
    return key


class KeySheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = load(PILOT)
        cls.policy = load(POLICY)

    def test_a_synthetic_key_validates_privately(self):
        report = ks.validate_key(synthetic_key(self.manifest), self.manifest, self.policy)
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual([e["ref"] for e in report["entries"]], ["diary1:1:1", "diary1:1:2", "diary1:2:1"])
        self.assertEqual(report["missing_symbols"], [])

    def test_encipher_returns_references_and_never_the_sentence(self):
        cipher = ks.encipher("ab  ca\n", synthetic_key(self.manifest), self.manifest, self.policy)
        self.assertEqual(cipher["groups"], [["diary1:1:1", "diary1:1:2"], ["diary1:2:1", "diary1:1:1"]])
        self.assertEqual(cipher["symbols"], 4)
        self.assertEqual(cipher["manifest_sha256"], sr.manifest_digest(self.manifest))
        self.assertEqual(ks.forbidden_fields(cipher), [])
        flat = json.dumps(cipher)
        self.assertNotIn("ab  ca", flat)
        # Decoding by the references gives back the key's atoms in order.
        resolved = ks.resolve(self.manifest, [r for g in cipher["groups"] for r in g])
        self.assertEqual([r["atom_id"] for r in resolved], [a for g in cipher["atom_ids"] for a in g])

    def test_a_symbol_without_an_entry_stops_and_reports_the_gap(self):
        key = synthetic_key(self.manifest, alphabet=["a", "b", "c", "d"])
        with self.assertRaises(ks.KeySheetError) as ctx:
            ks.encipher("ab dz", key, self.manifest, self.policy)
        self.assertEqual(ctx.exception.report["gaps"], [{"offset": 3, "symbol": "d"}, {"offset": 4, "symbol": "z"}])
        self.assertIn("1 alphabet symbol(s) have no entry",
                      ks.validate_key(key, self.manifest, self.policy)["warnings"][0])

    def test_case_folding_is_the_authors_switch(self):
        key = synthetic_key(self.manifest)
        with self.assertRaises(ks.KeySheetError):
            ks.encipher("AB", key, self.manifest, self.policy)
        key["case_fold"] = True
        self.assertEqual(ks.encipher("AB", key, self.manifest, self.policy)["groups"], [["diary1:1:1", "diary1:1:2"]])

    def test_multi_character_symbols_match_longest_first(self):
        key = synthetic_key(self.manifest, alphabet=["a", "b", "ab"])
        key["entries"][2]["symbol"] = "ab"
        cipher = ks.encipher("aba", key, self.manifest, self.policy)
        self.assertEqual(cipher["groups"], [["diary1:2:1", "diary1:1:1"]])

    def test_duplicate_symbols_need_a_recorded_rule(self):
        w = words(self.manifest)
        key = synthetic_key(self.manifest)
        key["entries"].append(entry(w[3], "a"))
        report = ks.validate_key(key, self.manifest, self.policy)
        self.assertFalse(report["ok"])
        self.assertTrue(any("duplicate_rule" in e for e in report["errors"]))
        key["duplicate_rule"] = "cycle"
        self.assertEqual(ks.encipher("aaa", key, self.manifest, self.policy)["groups"],
                         [["diary1:1:1", "diary1:2:2", "diary1:1:1"]])
        key["duplicate_rule"] = "first"
        self.assertEqual(ks.encipher("aaa", key, self.manifest, self.policy)["groups"],
                         [["diary1:1:1", "diary1:1:1", "diary1:1:1"]])
        key["duplicate_rule"] = "random"
        self.assertFalse(ks.validate_key(key, self.manifest, self.policy)["ok"])

    def test_entries_must_agree_with_their_atoms(self):
        line = next(a for a in self.manifest["atoms"] if a["unit"] == "line")
        cases = {
            "line_id disagrees": lambda e: e.update(line_id="diary1-9-9"),
            "word_ordinal disagrees": lambda e: e.update(word_ordinal=7),
            "page_id disagrees": lambda e: e.update(page_id="diary2"),
            "not in the manifest": lambda e: e.update(atom_id="vf:atom:p001/missing"),
            "a key entry must be a word or glyph": lambda e: e.update(atom_id=line["atom_id"]),
            "not in the alphabet": lambda e: e.update(symbol="z"),
        }
        for message, change in cases.items():
            with self.subTest(message):
                key = synthetic_key(self.manifest)
                change(key["entries"][0])
                report = ks.validate_key(key, self.manifest, self.policy)
                self.assertFalse(report["ok"])
                self.assertTrue(any(message in e for e in report["errors"]), report["errors"])

    def test_a_key_from_another_piece_or_version_is_refused(self):
        key = synthetic_key(self.manifest, source_version_id="p001-diary1-9")
        self.assertTrue(any("not the key's source version" in e
                            for e in ks.validate_key(key, self.manifest, self.policy)["errors"]))
        key = synthetic_key(self.manifest, source_piece_id="p126")
        self.assertTrue(any("not the key's source piece" in e
                            for e in ks.validate_key(key, self.manifest, self.policy)["errors"]))

    def test_glyph_entries_and_glyph_references(self):
        glyph = next(a for a in self.manifest["atoms"] if a["unit"] == "glyph"
                     and a["source_ids"]["glyph_ordinal"] == 1)
        key = synthetic_key(self.manifest)
        key["entries"][0] = {**entry(glyph, "a"), "glyph_ordinal": 1}
        report = ks.validate_key(key, self.manifest, self.policy)
        self.assertTrue(report["ok"], report["errors"])
        ref = report["entries"][0]["ref"]
        self.assertEqual(ref.count(":"), 3)
        self.assertTrue(ref.endswith(":2"))
        self.assertEqual(ks.resolve(self.manifest, [ref])[0]["atom_id"], glyph["atom_id"])
        key["entries"][0]["glyph_ordinal"] = 0
        self.assertFalse(ks.validate_key(key, self.manifest, self.policy)["ok"])

    def test_text_fields_are_refused_in_a_key(self):
        for field in ("plaintext", "hints", "solution", "text", "clue"):
            with self.subTest(field):
                key = synthetic_key(self.manifest)
                key[field] = "x"
                report = ks.validate_key(key, self.manifest, self.policy)
                self.assertFalse(report["ok"])
                self.assertTrue(any("text field not allowed" in e for e in report["errors"]))
        key = synthetic_key(self.manifest)
        key["entries"][0]["word_text"] = "x"
        self.assertFalse(ks.validate_key(key, self.manifest, self.policy)["ok"])

    def test_cipher_public_refuses_an_unassigned_piece(self):
        report = ks.validate_key(synthetic_key(self.manifest), self.manifest, self.policy, "cipher-public")
        self.assertFalse(report["ok"])
        self.assertTrue(any("cipher:pool-unassigned-never-enciphered" in e for e in report["errors"]))
        with self.assertRaises(ks.KeySheetError):
            ks.encipher("abc", synthetic_key(self.manifest), self.manifest, self.policy, "cipher-public")

    def test_cipher_public_accepts_cleared_material_with_its_release_evidence(self):
        # Review finding on #333: the public scope needs the release evidence the engine checks.
        sys.path.insert(0, str(ROOT / "tests"))
        import release_fixtures as rf
        from test_source_regions import cleared_policy
        policy, context = cleared_policy(self.manifest), rf.regions(self.manifest)
        self.assertTrue(sr.evaluate(self.manifest, policy, "cipher-public", release_context=context)["allowed"])
        key = synthetic_key(self.manifest)
        without = ks.validate_key(key, self.manifest, policy, "cipher-public")
        self.assertFalse(without["ok"])
        self.assertIn("cipher-public: release-contract:unsupported-output-manifest", without["errors"])
        report = ks.validate_key(key, self.manifest, policy, "cipher-public", context)
        self.assertTrue(report["ok"], report["errors"])
        cipher = ks.encipher("cab", key, self.manifest, policy, "cipher-public", context)
        self.assertEqual(cipher["scope"], "cipher-public")
        self.assertEqual(cipher["groups"], [["diary1:2:1", "diary1:1:1", "diary1:1:2"]])
        with self.assertRaises(ks.KeySheetError):
            ks.encipher("cab", key, self.manifest, policy, "cipher-public")
        # The evidence does not weaken the gate: a pool the policy refuses stays refused.
        reserve = load(FIXTURES / "policy-reserve.json")
        self.assertFalse(ks.validate_key(key, self.manifest, reserve, "cipher-public", context)["ok"])

    def test_reserve_may_be_keyed_privately_but_never_enciphered_publicly(self):
        policy = load(FIXTURES / "policy-reserve.json")
        self.assertTrue(ks.validate_key(synthetic_key(self.manifest), self.manifest, policy)["ok"])
        public = ks.validate_key(synthetic_key(self.manifest), self.manifest, policy, "cipher-public")
        self.assertTrue(any("cipher:pool-reserve-never-enciphered" in e for e in public["errors"]))

    def test_a_withheld_page_is_refused_even_for_a_private_key(self):
        report = ks.validate_key(synthetic_key(self.manifest), self.manifest,
                                 load(FIXTURES / "policy-withheld-asset.json"))
        self.assertFalse(report["ok"])
        self.assertTrue(any("page:withheld:diary1" in e for e in report["errors"]))

    def test_a_strike_through_veto_removes_its_line_from_the_key(self):
        policy = load(FIXTURES / "policy-strike-veto.json")
        report = ks.validate_key(synthetic_key(self.manifest), self.manifest, policy)
        self.assertFalse(report["ok"])
        self.assertTrue(all("strike-through-veto" in e for e in report["errors"]), report["errors"])
        # A key that avoids the vetoed line is fine under the same policy.
        later = [a for a in words(self.manifest) if a["source_ids"]["line_id"] != "diary1-0-0"][:3]
        key = synthetic_key(self.manifest)
        key["entries"] = [entry(a, s) for a, s in zip(later, "abc")]
        self.assertTrue(ks.validate_key(key, self.manifest, policy)["ok"])

    def test_cipher_combinations_close_their_lineage_and_carry_no_text(self):
        cipher = ks.encipher("abc", synthetic_key(self.manifest), self.manifest, self.policy)
        combos = ks.cipher_combinations(self.manifest, cipher)
        self.assertTrue(sr.verify_manifest(combos)["ok"], sr.verify_manifest(combos)["errors"])
        added = [a for a in combos["atoms"] if a["unit"] == "combination"]
        self.assertEqual(len(added), 3)
        for atom, source in zip(added, cipher["atom_ids"][0]):
            self.assertEqual(atom["combination"]["operation"], "cipher")
            self.assertEqual(atom["combination"]["input_atom_ids"], [source])
            closure = sr.lineage_closure(combos, atom["atom_id"])
            self.assertEqual(closure["root_source_asset_ids"], ["scan:p/diary1"])
        self.assertEqual(ks.forbidden_fields(combos), [])
        self.assertIn(ks.METHOD_ID, {m["method_id"] for m in combos["methods"]})

    def test_every_word_reference_resolves_back_to_its_atom(self):
        index = ks._index(self.manifest)
        for atom in words(self.manifest):
            ref = ks.reference(self.manifest, atom["atom_id"], index)
            self.assertEqual(ks.resolve(self.manifest, [ref])[0]["atom_id"], atom["atom_id"])

    def test_bad_references_are_refused(self):
        for ref in ("diary1:1", "diary1:0:1", "diary1:x:1", "diary9:1:1", "diary1:99:1", "diary1:1:99",
                    "diary1:1:1:99"):
            with self.subTest(ref):
                with self.assertRaises((ValueError, KeyError)):
                    ks.resolve(self.manifest, [ref])


class KeySheetCliTests(unittest.TestCase):
    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True)

    def test_cli_enciphers_from_private_files(self):
        manifest = load(PILOT)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            key = synthetic_key(manifest)
            key["status"] = "author-key"
            (tmp / "key.json").write_text(json.dumps(key))
            (tmp / "sentence.txt").write_text("cab")
            done = self.run_tool("encipher", "--manifest", PILOT, "--policy", POLICY, "--key", tmp / "key.json",
                                 "--plaintext-file", tmp / "sentence.txt", "--out", tmp / "cipher.json",
                                 "--combinations-out", tmp / "combos.json")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertNotIn("cab", done.stdout)
            cipher = load(tmp / "cipher.json")
            self.assertEqual(cipher["groups"], [["diary1:2:1", "diary1:1:1", "diary1:1:2"]])
            self.assertTrue(sr.verify_manifest(load(tmp / "combos.json"))["ok"])
            done = self.run_tool("validate", "--manifest", PILOT, "--policy", POLICY, "--key", tmp / "key.json")
            self.assertEqual(done.returncode, 0, done.stderr)
            done = self.run_tool("resolve", "--manifest", PILOT, "diary1:2:1")
            self.assertEqual(json.loads(done.stdout)[0]["atom_id"], cipher["atom_ids"][0][0])

    def test_cli_keeps_the_sentence_the_key_and_the_output_out_of_the_repository(self):
        manifest = load(PILOT)
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory(dir=ROOT) as inside:
            tmp, inside = Path(tmp), Path(inside)
            key = synthetic_key(manifest)
            (tmp / "key.json").write_text(json.dumps(key))
            (tmp / "sentence.txt").write_text("ab")
            (inside / "sentence.txt").write_text("ab")
            base = ["encipher", "--manifest", PILOT, "--policy", POLICY]
            done = self.run_tool(*base, "--key", tmp / "key.json", "--plaintext-file", inside / "sentence.txt",
                                 "--out", tmp / "c.json")
            self.assertEqual(done.returncode, 1)
            self.assertIn("inside the repository", done.stderr)
            done = self.run_tool(*base, "--key", tmp / "key.json", "--plaintext-file", tmp / "sentence.txt",
                                 "--out", inside / "c.json")
            self.assertEqual(done.returncode, 1)
            self.assertFalse((inside / "c.json").exists())
            # A synthetic key may live in the repository; an authored one may not.
            (inside / "key.json").write_text(json.dumps(key))
            done = self.run_tool("validate", "--manifest", PILOT, "--policy", POLICY, "--key", inside / "key.json")
            self.assertEqual(done.returncode, 0, done.stderr)
            key["status"] = "author-key"
            (inside / "key.json").write_text(json.dumps(key))
            done = self.run_tool("validate", "--manifest", PILOT, "--policy", POLICY, "--key", inside / "key.json")
            self.assertEqual(done.returncode, 1)
            self.assertIn("inside the repository", done.stderr)

    def test_cli_passes_release_evidence_to_the_engine(self):
        sys.path.insert(0, str(ROOT / "tests"))
        import release_fixtures as rf
        from test_source_regions import cleared_policy
        manifest = load(PILOT)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "key.json").write_text(json.dumps(synthetic_key(manifest)))
            (tmp / "policy.json").write_text(json.dumps(cleared_policy(manifest)))
            (tmp / "context.json").write_text(json.dumps(rf.regions(manifest)))
            base = ["validate", "--manifest", PILOT, "--policy", tmp / "policy.json", "--key", tmp / "key.json",
                    "--scope", "cipher-public"]
            without = json.loads(self.run_tool(*base).stdout)
            self.assertIn("cipher-public: release-contract:unsupported-output-manifest", without["errors"])
            done = self.run_tool(*base, "--release-context", tmp / "context.json")
            report = json.loads(done.stdout)
            # The output manifest now reaches the engine. Its synthetic source snapshots are dropped, as in
            # tools/source_regions.py evaluate, so the current source of this checkout is compared with them.
            self.assertNotIn("cipher-public: release-contract:unsupported-output-manifest", report["errors"])
            self.assertIn("cipher-public: source-binding:declared-current-source-mismatch", report["errors"])

    def test_cli_refuses_a_release_context_that_is_not_an_object(self):
        manifest = load(PILOT)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "key.json").write_text(json.dumps(synthetic_key(manifest)))
            for body in ("[]", "null", "3"):
                (tmp / "context.json").write_text(body)
                done = self.run_tool("validate", "--manifest", PILOT, "--policy", POLICY, "--key", tmp / "key.json",
                                     "--scope", "cipher-public", "--release-context", tmp / "context.json")
                self.assertEqual(done.returncode, 2, body)
                self.assertIn("must hold a JSON object", done.stderr)
                self.assertNotIn("Traceback", done.stderr)

    def test_cli_reports_an_invalid_key(self):
        manifest = load(PILOT)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            key = synthetic_key(manifest)
            key["entries"][0]["word_ordinal"] = 9
            (tmp / "key.json").write_text(json.dumps(key))
            done = self.run_tool("validate", "--manifest", PILOT, "--policy", POLICY, "--key", tmp / "key.json")
            self.assertEqual(done.returncode, 1)
            self.assertFalse(json.loads(done.stdout)["ok"])


if __name__ == "__main__":
    unittest.main()
