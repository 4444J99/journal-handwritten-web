"""Roots-and-glyphs contract (JHW #12): exact-source packets and span proofs."""
from __future__ import annotations

import copy
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import linguistic_packet as lp

COMMIT = "b" * 40
CONFIG = "sha256:" + "c" * 64


def first_version():
    data = json.loads((ROOT / "site/data/j.json").read_text(encoding="utf-8"))
    piece = data["pieces"][0]
    return piece["id"], piece["V"][0]["id"]


def fixture_packet(lines):
    return {
        "contract": lp.INPUT_CONTRACT, "sourceRepository": lp.SOURCE_REPOSITORY,
        "sourceCommit": "a" * 40, "sourceFiles": [], "pieceId": "p999", "versionId": "p999-x-0",
        "sourceFingerprint": "sha256:" + "d" * 64, "language": "en", "script": "Latn",
        "lines": [{"sourceLineId": f"L{i}", "text": t} for i, t in enumerate(lines)],
        "processor": {"repository": lp.PROCESSOR_REPOSITORY, "commit": COMMIT, "configSha256": CONFIG},
    }


def diagnostics_for(packet, spans):
    return {"contract": lp.OUTPUT_CONTRACT,
            "input": {"packetSha256": lp.packet_digest(packet), "sourceFingerprint": packet["sourceFingerprint"]},
            "processor": copy.deepcopy(packet["processor"]), "spans": spans}


def span(packet, line, start, end, unit="word", **extra):
    text = packet["lines"][line]["text"]
    return {"sourceLineId": packet["lines"][line]["sourceLineId"], "start": start, "end": end,
            "text": text[start:end], "unit": unit, **extra}


class GraphemeBoundaryTests(unittest.TestCase):
    def test_ascii_every_offset_is_a_boundary(self):
        self.assertTrue(all(lp.is_boundary("word", i) for i in range(5)))

    def test_combining_mark_stays_with_its_base(self):
        text = "café x"
        self.assertFalse(lp.is_boundary(text, 4))
        self.assertTrue(lp.is_boundary(text, 5))

    def test_crlf_zwj_and_variation_selector(self):
        self.assertFalse(lp.is_boundary("a\r\nb", 2))
        family = "\U0001F468‍\U0001F469"
        self.assertFalse(lp.is_boundary(family, 1))
        self.assertFalse(lp.is_boundary(family, 2))
        self.assertFalse(lp.is_boundary("❤️", 1))

    def test_regional_indicator_pairs(self):
        flags = "\U0001F1FA\U0001F1F8\U0001F1EC\U0001F1E7"
        self.assertFalse(lp.is_boundary(flags, 1))
        self.assertTrue(lp.is_boundary(flags, 2))
        self.assertFalse(lp.is_boundary(flags, 3))

    def test_hangul_jamo_sequence(self):
        self.assertFalse(lp.is_boundary("각", 1))
        self.assertFalse(lp.is_boundary("각", 2))
        self.assertFalse(lp.is_boundary("각", 1))
        self.assertTrue(lp.is_boundary("각ᄀ", 1))
        self.assertFalse(lp.is_boundary("क्ष", 2))
        # a word-final virama before a space or punctuation ends its cluster
        self.assertTrue(lp.is_boundary("वाक् शक्ति", 4))
        self.assertTrue(lp.is_boundary("वाक्,", 4))
        # an independent vowel after a virama starts a new cluster
        self.assertTrue(lp.is_boundary("क्अ", 2))
        # the conjunct rule needs a consonant before the virama too
        self.assertTrue(lp.is_boundary("अ्क", 2))
        # ZWNJ ends a conjunct: क्\u200cष is two clusters
        self.assertTrue(lp.is_boundary("क्\u200cष", 3))
        self.assertTrue(lp.is_boundary("क्\u200cक", 3))
        self.assertFalse(lp.is_boundary("क्\u200cक", 2))
        # ZWJ is Indic_Conjunct_Break=Extend and keeps the conjunct
        self.assertFalse(lp.is_boundary("क्\u200dष", 3))
        # only the six InCB=Linker viramas join conjuncts (ICU: அக்கா -> 1, 3, 5)
        self.assertEqual([i for i in range(1, 5) if lp.is_boundary("அக்கா", i)], [1, 3])
        self.assertTrue(lp.is_boundary("ਕ੍ਕ", 2))   # Gurmukhi
        self.assertTrue(lp.is_boundary("ಕ್ಕ", 2))   # Kannada
        self.assertFalse(lp.is_boundary("ক্ষ", 2))  # Bengali
        self.assertFalse(lp.is_boundary("క్క", 2))  # Telugu


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.packet = fixture_packet(["one two", "café three"])

    def test_exact_spans_are_accepted_and_counted(self):
        spans = [span(self.packet, 0, 0, 3), span(self.packet, 0, 4, 7, "root", atomId="a1"),
                 span(self.packet, 1, 0, 5, "word", parentAtomId="l1", label="n"),
                 span(self.packet, 1, 3, 5, "grapheme")]
        result = lp.verify_diagnostics(self.packet, diagnostics_for(self.packet, spans))
        self.assertEqual(result["spans"], 4)
        self.assertEqual(result["units"], {"grapheme": 1, "root": 1, "word": 2})

    def test_rejections(self):
        good = span(self.packet, 0, 0, 3)
        cases = {
            "substring": dict(good, text="ONE"),
            "outside": dict(good, end=99),
            "empty": dict(good, end=0),
            "bool": dict(good, start=False),
            "unknown line": dict(good, sourceLineId="nope"),
            "unit": dict(good, unit="vibe"),
            "extra key": dict(good, rewritten="x"),
            "missing key": {k: v for k, v in good.items() if k != "text"},
            "split cluster": span(self.packet, 1, 0, 4),
            "label": dict(good, label=""),
        }
        for name, bad in cases.items():
            with self.subTest(name), self.assertRaises(lp.Invalid):
                lp.verify_diagnostics(self.packet, diagnostics_for(self.packet, [bad]))

    def test_identity_must_match_the_packet(self):
        diag = diagnostics_for(self.packet, [span(self.packet, 0, 0, 3)])
        for mutate in (
            lambda d: d["processor"].update(commit="e" * 40),
            lambda d: d["input"].update(packetSha256="sha256:" + "0" * 64),
            lambda d: d.update(contract="other"),
            lambda d: d.update(spans=[]),
            lambda d: d.update(extra=1),
        ):
            bad = copy.deepcopy(diag)
            mutate(bad)
            with self.assertRaises(lp.Invalid):
                lp.verify_diagnostics(self.packet, bad)

    def test_packet_edits_invalidate_old_diagnostics(self):
        diag = diagnostics_for(self.packet, [span(self.packet, 0, 0, 3)])
        edited = copy.deepcopy(self.packet)
        edited["lines"][0]["text"] = "one too"
        with self.assertRaises(lp.Invalid):
            lp.verify_diagnostics(edited, diag)

    def test_packet_structure(self):
        for mutate in (
            lambda p: p.update(language="english language"),
            lambda p: p.update(script="latn"),
            lambda p: p["processor"].update(repository="someone/else"),
            lambda p: p["lines"].append(dict(p["lines"][0])),
            lambda p: p.update(lines=[]),
            lambda p: p.pop("sourceFiles"),
        ):
            bad = copy.deepcopy(self.packet)
            mutate(bad)
            with self.assertRaises(lp.Invalid):
                lp.check_packet(bad)


class RepositoryPacketTests(unittest.TestCase):
    def setUp(self):
        self.piece, self.version = first_version()
        self.tmp = tempfile.TemporaryDirectory(prefix="ling-packet-")
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def build(self, **kw):
        args = dict(language="en", script="Latn", processor_commit=COMMIT, config_sha256=CONFIG, commit="f" * 40)
        args.update(kw)
        return lp.build_packet(ROOT, self.piece, self.version, **args)

    def test_packet_copies_the_current_exact_reading(self):
        import script_realizations as realizations
        packet = self.build()
        snap = realizations.source_snapshot(ROOT, self.piece, self.version)
        self.assertEqual(packet["sourceFingerprint"], snap["versionFingerprint"])
        self.assertEqual([l["text"] for l in packet["lines"]], [r["text"] for r in snap["lines"]])
        self.assertEqual(lp.check_packet(packet).keys(), {r["lineId"] for r in snap["lines"]})
        lp.check_current(packet, ROOT)

    def test_language_script_and_processor_are_required_choices(self):
        for kw in ({"language": ""}, {"script": "Latin"}, {"processor_commit": "main"},
                   {"config_sha256": "c" * 64}, {"commit": "HEAD"}):
            with self.subTest(kw), self.assertRaises(lp.Invalid):
                self.build(**kw)

    def test_unknown_version_and_stale_packet(self):
        with self.assertRaises(lp.Invalid):
            lp.build_packet(ROOT, self.piece, "no-such-version", language="en", script="Latn",
                            processor_commit=COMMIT, config_sha256=CONFIG, commit="f" * 40)
        packet = self.build()
        packet["sourceFingerprint"] = "sha256:" + "0" * 64
        with self.assertRaises(lp.Invalid):
            lp.check_current(packet, ROOT)

    def test_private_destination(self):
        for bad in (ROOT / "site" / "x.json", self.dir / "release" / "x.json", self.dir / "missing" / "x.json"):
            with self.subTest(str(bad)), self.assertRaises(lp.Invalid):
                lp.private_destination(bad)
        existing = self.dir / "here.json"
        existing.write_text("{}")
        with self.assertRaises(lp.Invalid):
            lp.private_destination(existing)

    def test_private_destination_resolves_symlinked_parent(self):
        public = self.dir / "public"
        public.mkdir()
        alias = self.dir / "alias"
        alias.symlink_to(public, target_is_directory=True)
        with self.assertRaises(lp.Invalid):
            lp.private_destination(alias / "packet.json")

    def test_cli_round_trip(self):
        config = self.dir / "config.json"
        config.write_text('{"levels": ["word", "letter"]}')
        out = self.dir / "packet.json"
        with redirect_stdout(io.StringIO()):
            code = lp.main(["export", self.piece, self.version, "--language", "en", "--script", "Latn",
                            "--processor-commit", COMMIT, "--config", str(config), "--out", str(out)])
        self.assertEqual(code, 0)
        self.assertEqual(os.stat(out).st_mode & 0o777, 0o600)
        packet = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(packet["processor"]["configSha256"], lp.sha(config.read_bytes()))
        line = next(l for l in packet["lines"] if l["text"])
        diag = diagnostics_for(packet, [{"sourceLineId": line["sourceLineId"], "start": 0,
                                         "end": len(line["text"]), "text": line["text"], "unit": "line"}])
        diag_path = self.dir / "diag.json"
        diag_path.write_text(json.dumps(diag, ensure_ascii=False), encoding="utf-8")
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(lp.main(["verify", str(out), str(diag_path)]), 0)
        self.assertEqual(json.loads(stdout.getvalue())["units"], {"line": 1})
        diag["spans"][0]["text"] = line["text"] + "!"
        diag_path.write_text(json.dumps(diag, ensure_ascii=False), encoding="utf-8")
        with redirect_stderr(io.StringIO()):
            self.assertEqual(lp.main(["verify", str(out), str(diag_path)]), 2)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(lp.main(["export", self.piece, self.version, "--language", "en", "--script", "Latn",
                                      "--processor-commit", COMMIT, "--config", str(config), "--out", str(out)]), 2)


if __name__ == "__main__":
    unittest.main()
