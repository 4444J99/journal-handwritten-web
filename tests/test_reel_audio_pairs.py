"""Reel and audio pairings (journal-handwritten-web #255): the timing maths, the audio cut to the
reel, and the pairing grid. Standard library only; the full render (Pillow, NumPy, ffmpeg) is
exercised by running the tool."""
import io
import json
import sys
import tempfile
import unittest
import wave
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import poem_audio as pa  # noqa: E402
import reel_audio_pairs as rp  # noqa: E402

MEAS = ROOT / "audio_build" / "measurements" / "diary1.json"


class Quarter(unittest.TestCase):
    def test_thirty_seconds_at_24_fps(self):
        # #207: "3/4 poem and 1/4 metadata", a ratio of duration
        self.assertEqual(rp.quarter(720), (540, 180))
        self.assertEqual(540 / 24, 22.5)
        self.assertEqual(180 / 24, 7.5)

    def test_thirty_seconds_at_30_fps(self):
        self.assertEqual(rp.quarter(900), (675, 225))

    def test_rounds_half_up_and_sums(self):
        self.assertEqual(rp.quarter(2), (2, 0))       # 1.5 -> 2
        self.assertEqual(rp.quarter(6), (5, 1))       # 4.5 -> 5
        self.assertEqual(rp.quarter(7), (5, 2))       # 5.25 -> 5
        for n in range(1, 2000):
            p, c = rp.quarter(n)
            self.assertEqual(p + c, n)
            self.assertLessEqual(abs(p - 0.75 * n), 0.5)

    def test_matches_media_options(self):
        try:
            import media_options as mo
        except ImportError:
            self.skipTest("media_options needs NumPy and Pillow")
        for n in range(1, 500):
            self.assertEqual(rp.quarter(n), mo.quarter(n))


class FramesSamplesTicks(unittest.TestCase):
    def test_reel_samples(self):
        self.assertEqual(rp.reel_samples(30), 30 * pa.SAMPLE_RATE)
        self.assertEqual(rp.reel_samples(30, 44100), 1323000)

    def test_frame_sample(self):
        self.assertEqual(rp.frame_sample(0, 24), 0)
        self.assertEqual(rp.frame_sample(720, 24), rp.reel_samples(30))
        self.assertEqual(rp.frame_sample(540, 24), int(22.5 * pa.SAMPLE_RATE + 0.5))
        self.assertEqual(rp.frame_sample(1, 24, 11025), 459)     # 459.375
        self.assertEqual(rp.frame_sample(1, 16, 11025), 689)     # 689.0625
        self.assertEqual(rp.frame_sample(1, 2, 11025), 5513)     # 5512.5 half up
        prev = -1
        for f in range(0, 721):
            s = rp.frame_sample(f, 24)
            self.assertGreater(s, prev)
            prev = s

    def test_ticks_in(self):
        # 30 s at 60 BPM is 30 beats; at 30 BPM 15 beats
        self.assertEqual(rp.ticks_in(30, 60), 30 * pa.PPQ)
        self.assertEqual(rp.ticks_in(30, 30), 15 * pa.PPQ)
        self.assertEqual(rp.ticks_in(1, 7), 56)                  # 56.0 exactly
        self.assertEqual(rp.ticks_in(1, 1), 8)                   # 8.0
        self.assertEqual(rp.ticks_in(1, 1, ppq=100), 2)          # 1.67 -> 2 (ceiling)

    def test_tick_at_frame(self):
        self.assertEqual(rp.tick_at_frame(0, 24, 60), 0)
        self.assertEqual(rp.tick_at_frame(720, 24, 60), rp.ticks_in(30, 60))
        self.assertEqual(rp.tick_at_frame(540, 24, 60), int(22.5 * pa.PPQ))     # beat 22.5
        self.assertEqual(rp.tick_at_frame(540, 24, 30), int(11.25 * pa.PPQ))
        self.assertEqual(rp.tick_at_frame(1, 24, 30), 10)                        # 10.0
        self.assertEqual(rp.tick_at_frame(1, 24, 7), 2)                          # 2.33 floor

    def test_card_window_is_a_quarter_of_the_ticks(self):
        for bpm in (30, 60):
            poem, card = rp.quarter(720)
            total = rp.tick_at_frame(720, 24, bpm)
            c = rp.tick_at_frame(720, 24, bpm) - rp.tick_at_frame(poem, 24, bpm)
            self.assertEqual(4 * c, total)

    def test_fade(self):
        self.assertEqual(rp.fade_samples(11025, 1.0), 11025)
        self.assertEqual(rp.fade_samples(11025, 0.5), 5512)      # 5512.5 to even


class Fade(unittest.TestCase):
    def test_linear_to_silence(self):
        pcm = array("h", [1000, -1000] * 10)
        out = rp.fade_out(pcm, 2, 4)
        self.assertEqual(list(out[:12]), [1000, -1000] * 6)       # untouched before the fade
        self.assertEqual(list(out[12:]), [750, -750, 500, -500, 250, -250, 0, 0])
        self.assertEqual(list(pcm), [1000, -1000] * 10)           # input not modified

    def test_fade_longer_than_audio(self):
        out = rp.fade_out(array("h", [800, 800]), 2, 10)
        self.assertEqual(list(out), [0, 0])


class Steps(unittest.TestCase):
    def test_counts_tiled_steps(self):
        steps = [{"start": 0}, {"start": 10}, {"start": 20}]
        self.assertEqual(rp.steps_in(steps, 30, 0, 30), 3)
        self.assertEqual(rp.steps_in(steps, 30, 0, 90), 9)
        self.assertEqual(rp.steps_in(steps, 30, 15, 45), 3)       # 20, 30, 40
        self.assertEqual(rp.steps_in(steps, 30, 10, 10), 0)
        self.assertEqual(rp.steps_in(steps, 30, 0, 1), 1)

    def test_completions(self):
        self.assertEqual(rp.completions(100, 40), 2.5)
        self.assertEqual(rp.completions(100, 0), 0.0)


class Audio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = pa.load_measurements(MEAS)

    def test_score_is_cut_to_the_reel(self):
        s = rp.reel_score(self.m, "1", 30, 60)
        self.assertEqual(s["timeline"]["ticks"], 30 * pa.PPQ)

    def test_wav_is_exactly_the_reel_and_ends_silent(self):
        data = rp.reel_wav(self.m, "3", 30, 60)
        with wave.open(io.BytesIO(data)) as w:
            self.assertEqual(w.getnchannels(), 2)
            self.assertEqual(w.getsampwidth(), 2)
            self.assertEqual(w.getframerate(), pa.SAMPLE_RATE)
            self.assertEqual(w.getnframes(), rp.reel_samples(30))
            w.setpos(w.getnframes() - 1)
            self.assertEqual(w.readframes(1), b"\0\0\0\0")
        self.assertEqual(data, rp.reel_wav(self.m, "3", 30, 60))   # deterministic

    def test_timing_under_the_card(self):
        poem, card = rp.quarter(720)
        t = rp.audio_timing(self.m, "1", 30, 60, 24, poem, card)
        self.assertEqual(t["ticks"], 30 * pa.PPQ)
        self.assertEqual(t["card_ticks"], [int(22.5 * pa.PPQ), 30 * pa.PPQ])
        self.assertLessEqual(t["pulse_steps_under_card"], t["pulse_steps_total"])
        self.assertGreater(t["pulse_steps_under_card"], 0)
        self.assertEqual(set(t["layer_completions"]), set(pa.OPTIONS["1"]["layers"]))
        # at 30 BPM half as much of the score sounds as at 60
        t30 = rp.audio_timing(self.m, "1", 30, 30, 24, poem, card)
        self.assertEqual(2 * t30["ticks"], t["ticks"])

    def test_card_at_start(self):
        poem, card = rp.quarter(720)
        t = rp.audio_timing(self.m, "2", 30, 30, 24, 0, card)
        self.assertEqual(t["card_ticks"], [0, int(3.75 * pa.PPQ)])


class Grid(unittest.TestCase):
    def test_stem(self):
        self.assertEqual(rp.pairing_stem("A-end-30s", "2", 30), "A-end-30s_option-2_030bpm")

    def test_defaults(self):
        self.assertEqual(rp.SECONDS, (30,))
        self.assertEqual(len(rp.BPMS), 2)

    def test_refuses_output_inside_the_repository(self):
        self.assertEqual(rp.main(["diary1", "--date", "2026-12-01", "--out", str(ROOT / "x")]), 64)

    def test_measurements_outside_the_repository_are_named_without_their_path(self):
        # #262: --measurements may point outside the checkout; the manifest names it, never its local path
        self.assertEqual(rp.input_name(MEAS), "audio_build/measurements/diary1.json")
        with tempfile.TemporaryDirectory() as t:   # sibling folders, whatever TMPDIR is
            repo, outside = Path(t) / "repo", Path(t) / "private" / "diary1.json"
            self.assertEqual(rp.input_name(repo / "audio_build" / "m.json", root=repo), "audio_build/m.json")
            self.assertEqual(rp.input_name(outside, root=repo), "external/diary1.json")
            self.assertNotIn(t, rp.input_name(outside, root=repo))

    def test_index_lists_every_row_and_marks_none_chosen(self):
        rows = []
        for k in ("1", "2"):
            for b in (30, 60):
                rows.append({"stem": rp.pairing_stem("A-end-30s", k, b), "reel": "A-end-30s", "move": "A",
                             "move_label": "m", "place": "end", "seconds": 30, "frames": 720, "poem_frames": 540,
                             "poem_s": 22.5, "card_frames": 180, "card_from_s": 22.5, "card_to_s": 30.0,
                             "option": k, "option_label": pa.option_label(k), "pulse": "pan", "bpm": b,
                             "wav": f"option-{k}_{b:03d}bpm.wav",
                             "audio": {"ticks": 1, "card_ticks": [0, 1], "pulse_steps_total": 1,
                                       "pulse_steps_under_card": 0, "layer_completions": {"line": 1.0}}})
        page = rp.index_html("vf-0001", rows, [30], [30, 60], 24)
        self.assertIn("none chosen", page)
        for r in rows:
            self.assertIn(f"pairs/{r['stem']}.mp4", page)
        self.assertEqual(page.count("<video"), 4)
        json.dumps(rows)


if __name__ == "__main__":
    unittest.main()
