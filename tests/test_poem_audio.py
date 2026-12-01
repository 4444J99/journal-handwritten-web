"""Audio and MIDI from a page's measurements (journal-handwritten-web #219): mappings, the #207 audio
decisions, MIDI structure, determinism, committed outputs, numbers only."""
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import poem_audio as pa  # noqa: E402

MEAS = ROOT / "audio_build" / "measurements" / "diary1.json"
OUT = ROOT / "audio_build" / "options" / "diary1"


def load():
    return json.loads(MEAS.read_text())


class Measurements(unittest.TestCase):
    def test_diary1_totals_match_the_record(self):
        m = load()
        pa.check_measurements(m)
        t = m["totals"]
        # #207, "Page measurements, diary1"
        self.assertEqual((t["stanzas"], t["lines"], t["words"], t["characters"], t["syllables"]), (6, 22, 90, 357, 103))
        self.assertEqual(m["syllables_by_stanza"],
                         [[2, 5, 3], [2, 2, 6, 1], [7, 6, 6, 1], [2, 7, 6, 6], [7, 7, 7], [4, 7, 2, 7]])
        self.assertEqual(m["vf"], "vf-0001")

    def test_measure_reproduces_the_committed_file(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow is needed to re-measure")
        self.assertEqual(pa.dump(pa.measure("diary1")), MEAS.read_bytes())

    def test_refuses_text_in_measurements(self):
        m = load()
        m["lines"][0]["text"] = "anything"
        with self.assertRaises(pa.Refused):
            pa.check_measurements(m)
        m = load()
        m["schema"] = "other"
        with self.assertRaises(pa.Refused):
            pa.check_measurements(m)
        m = load()
        m["syllables_by_stanza"][0][0] += 1
        with self.assertRaises(pa.Refused):
            pa.check_measurements(m)

    def test_no_line_of_the_page_in_any_written_text(self):
        import facsimile_post as fp
        inp = fp.Inputs(ROOT)
        texts = []
        for ls in fp.page_blocks(inp, "diary1"):
            for ln in ls:
                texts.append(" ".join(fp.line_text(inp, ln)[0].lower().split()))
                texts.append(" ".join((ln.get("originalText") or "").lower().split()))
        files = [MEAS, Path(pa.__file__), ROOT / "docs" / "audio" / "poem-audio.md"] + sorted(OUT.rglob("*.json"))
        for f in files:
            body = f.read_text().lower()
            for t in texts:
                if len(t) >= 8:
                    self.assertNotIn(t, body, f"{f.name} carries a line of the page")


class Loops(unittest.TestCase):
    def setUp(self):
        self.m = load()

    def test_pulse_steps(self):
        steps, length = pa.loop_pulse(self.m)
        self.assertEqual(len(steps), 103)
        self.assertEqual(sum(s["accent"] for s in steps), 22)
        # 103 syllables + 22 line rests + 3 x 6 stanza rests
        self.assertEqual(length, (103 + 22 + 18) * pa.STEP)

    def test_line_loop_mapping(self):
        ev, length = pa.loop_line(self.m)
        self.assertEqual(len(ev), 22)
        ln0 = self.m["lines"][0]
        self.assertEqual(ev[0]["duration"], ln0["words"] * 2 * pa.STEP)
        self.assertEqual(ev[0]["pitch"], pa.degree(ln0["syllables"] + 2, 45))
        self.assertEqual(max(e["velocity"] for e in ev), 127)
        self.assertEqual(length, (90 * 2 + 6 * 4) * pa.STEP)

    def test_stanza_loop_spans_the_pulse(self):
        self.assertEqual(pa.loop_stanza(self.m)[1], pa.loop_pulse(self.m)[1])

    def test_fixity_is_the_checksum(self):
        ev, _ = pa.loop_fixity(self.m)
        self.assertEqual(len(ev), 32)
        b = bytes.fromhex(self.m["scan_sha256"])[0]
        self.assertEqual(ev[0]["velocity"], 40 + (b & 15) * 5)

    def test_every_event_is_complete(self):
        for name, layer in pa.LAYERS.items():
            ev, length = layer[0](self.m)
            # diary1 has no struck, inserted, illegible or uncertain passage, so its revisions layer is
            # silent; tests/test_poem_audio_variorum.py checks the layer on a page that has them
            if name != "revisions" or any(self.m["variorum"]["totals"].values()):
                self.assertTrue(ev, name)
            for e in ev:
                for k in ("start", "duration", "pitch", "velocity", "release_velocity"):
                    self.assertIsInstance(e[k], int, f"{name}.{k}")
                self.assertTrue(0 <= e["pitch"] <= 127 and 1 <= e["velocity"] <= 127)
                self.assertGreater(e["duration"], 0)
                self.assertLessEqual(e["start"] + e["duration"], length, name)


class Decisions(unittest.TestCase):
    """#207 "Audio": stacked loops that each complete more than once; pulse not a kick; tempo open."""

    def test_timeline_and_completions(self):
        for key in pa.OPTIONS:
            s = pa.build_score(load(), key)
            self.assertEqual(s["timeline"]["ticks"], 2 * s["timeline"]["longest_loop_ticks"])
            comps = [v["completions"] for v in s["layers"].values()] + [s["pulse"]["completions"]]
            self.assertTrue(all(c >= 2 for c in comps), key)
            self.assertIn(2.0, comps)
            self.assertFalse(s["tempo"]["decided"])
            self.assertEqual(s["status"], "option; not chosen")
            self.assertTrue(s["label"].startswith(f"OPTION {key}: "))

    def test_pulse_makes_no_sound_and_ducks_or_pans(self):
        for key in pa.OPTIONS:
            s = pa.build_score(load(), key)
            p = pa.parse_midi(pa.midi_file(s, 40))
            pulse = p["tracks"][-1]
            self.assertEqual(pulse["notes"], 0)
            self.assertIn(10, pulse["cc"])
            if s["pulse"]["mode"] != "pan":
                self.assertIn(11, pulse["cc"])
                self.assertLess(min(pulse["cc"][11]), 64)

    def test_pulse_curves(self):
        self.assertAlmostEqual(pa.pulse_gain("duck-pan", True, 0.0), 0.15)
        self.assertAlmostEqual(pa.pulse_gain("duck-pan", False, 0.0), 0.5)
        self.assertEqual(pa.pulse_gain("duck-pan", True, 0.97), 1.0)
        self.assertAlmostEqual(pa.pulse_gain("lfo", True, 0.5), 1.0)
        self.assertEqual(pa.pulse_gain("pan", True, 0.0), 1.0)
        self.assertEqual((pa.pan_cc(-pa.PAN_AMOUNT), pa.pan_cc(pa.PAN_AMOUNT)), (24, 104))


class Midi(unittest.TestCase):
    def test_vlq(self):
        self.assertEqual(pa.vlq(0), b"\x00")
        self.assertEqual(pa.vlq(0x80), b"\x81\x00")
        self.assertEqual(pa.vlq(0x200000), b"\x81\x80\x80\x00")

    def test_every_parameter_is_set(self):
        s = pa.build_score(load(), "4")
        data = pa.midi_file(s, 30)
        self.assertEqual(struct.unpack(">IHHH", data[4:14]), (6, 1, len(s["layers"]) + 2, pa.PPQ))
        p = pa.parse_midi(data)
        tempo = [d for k, d in p["tracks"][0]["meta"] if k == 0x51][0]
        self.assertEqual(int.from_bytes(tempo, "big"), 2_000_000)
        for tr in p["tracks"][1:-1]:
            for c in (0, 32, 7, 10, 11, 91, 93, 100, 101, 6, 38):
                self.assertIn(c, tr["cc"])
            self.assertEqual(tr["end"], s["timeline"]["ticks"])
        notes = sum(tr["notes"] for tr in p["tracks"])
        expect = sum(len(pa.tiled(v["events"], v["length_ticks"], s["timeline"]["ticks"])) for v in s["layers"].values())
        self.assertEqual(notes, expect)

    def test_expression_returns_to_full_after_each_step(self):
        for key in ("1", "2", "4"):
            s = pa.build_score(load(), key)
            pts = pa.pulse_points(s)
            resets = [p for p in pts if p[3]]
            self.assertTrue(resets and all(p[1] == 1.0 for p in resets), key)
            # the first step's points end with a full-expression point one step after its start
            first = s["pulse"]["steps"][0]["start"]
            self.assertIn((first + pa.STEP, 1.0, None, True), pts)
            p = pa.parse_midi(pa.midi_file(s, 40))
            self.assertIn(127, p["tracks"][-1]["cc"][11])

    def test_midi_tempo_floor(self):
        s = pa.build_score(load(), "3")
        with self.assertRaises(pa.Refused):
            pa.midi_file(s, 3)
        pa.midi_file(s, pa.MIDI_MIN_BPM)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(pa.Refused):
                pa.write_option(load(), "3", Path(d), midi_bpm=(3,), wav_bpm=())
            self.assertEqual(list(Path(d).iterdir()), [])
            self.assertEqual(pa.main(["render", str(MEAS), "--option", "3", "--bpm", "3", "--wav-bpm",
                                      "--out", str(Path(d) / "o")]), 64)

    def test_tiled_stays_inside_the_timeline(self):
        ev = [pa.note(0, 100, 60, 64), pa.note(100, 100, 62, 64)]
        t = pa.tiled(ev, 200, 450)
        self.assertEqual([e["start"] for e in t], [0, 100, 200, 300, 400])
        self.assertEqual(t[-1]["duration"], 50)


class Outputs(unittest.TestCase):
    def test_committed_outputs_match_their_index(self):
        idx = json.loads((OUT / "index.json").read_text())
        self.assertEqual(idx["measurements_sha256"], hashlib.sha256(pa.canonical_json(load())).hexdigest())
        self.assertEqual([o["option"] for o in idx["options"]], list(pa.OPTIONS))
        for o in idx["options"]:
            d = OUT / f"option-{o['option']}"
            self.assertEqual(sorted(o["files"]), sorted(p.name for p in d.iterdir()))
            for name, digest in o["files"].items():
                self.assertEqual(hashlib.sha256((d / name).read_bytes()).hexdigest(), digest, name)

    def test_score_and_midi_reproduce(self):
        m = load()
        for key in pa.OPTIONS:
            d = OUT / f"option-{key}"
            s = pa.build_score(m, key)
            s["tempo"]["wav_bpm"] = list(pa.OPTIONS[key]["wav_bpm"])
            s["timeline"]["seconds_by_bpm"] = {str(b): round(s["timeline"]["ticks"] / pa.PPQ * 60.0 / b, 3)
                                               for b in sorted(set(pa.MIDI_TEMPOS) | set(pa.OPTIONS[key]["wav_bpm"]))}
            self.assertEqual(pa.dump(s), (d / "score.json").read_bytes(), key)
            for b in pa.MIDI_TEMPOS:
                self.assertEqual(pa.midi_file(s, b), (d / f"vf-0001_option-{key}_{b:03d}bpm.mid").read_bytes())

    def test_wav_is_deterministic_and_well_formed(self):
        m = load()
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            ra = pa.write_option(m, "3", Path(a), midi_bpm=(240,), wav_bpm=(240,))
            rb = pa.write_option(m, "3", Path(b), midi_bpm=(240,), wav_bpm=(240,))
            self.assertEqual(ra, rb)
            with wave.open(str(Path(a) / "vf-0001_option-3_240bpm.wav")) as w:
                self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (2, 2, pa.SAMPLE_RATE))
                s = pa.build_score(m, "3")
                secs = s["timeline"]["ticks"] / pa.PPQ * 60 / 240 + pa.TAIL_SECONDS
                self.assertAlmostEqual(w.getnframes() / pa.SAMPLE_RATE, secs, places=2)
                frames = w.readframes(w.getnframes())
            peak = max(abs(v) for v in struct.unpack("<%dh" % (len(frames) // 2), frames))
            self.assertEqual(peak, round(pa.PEAK * 32767))

    def test_wav_applies_pitch_bend(self):
        cache = {}
        a = pa.render_note("pad", 60, 0.2, cache)
        b = pa.render_note("pad", 60, 0.2, cache, 4096)
        self.assertNotEqual(a.tobytes(), b.tobytes())
        self.assertEqual(a.tobytes(), pa.render_note("pad", 60, 0.2, {}, 0).tobytes())
        up = pa.render_note("soft", 60, 0.5, {}, 8191)
        tone = pa.render_note("soft", 62, 0.5, {})
        flat = pa.render_note("soft", 60, 0.5, {})
        # a full bend (8191 of 8192) is two semitones up: close to the note two semitones higher
        self.assertLess(max(abs(x - y) for x, y in zip(up, tone)), 0.05)
        self.assertGreater(max(abs(x - y) for x, y in zip(up, flat)), 0.5)

    def test_render_uses_only_the_standard_library(self):
        code = ("import sys; sys.path.insert(0, 'tools'); import poem_audio as pa, json; "
                "s = pa.build_score(json.load(open('audio_build/measurements/diary1.json')), '1'); "
                "pa.midi_file(s, 40); bad = [m for m in ('numpy', 'PIL', 'mido') if m in sys.modules]; print(bad)")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "[]")

    def test_cli_usage_and_refusal(self):
        self.assertEqual(pa.main(["render"]), 64)
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "m.json"
            bad.write_text("{}")
            self.assertEqual(pa.main(["options", str(bad), "--out", str(Path(d) / "o")]), 64)


if __name__ == "__main__":
    unittest.main()
