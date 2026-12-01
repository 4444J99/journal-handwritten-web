"""Reference diphone engine (issue #24): pitch marks, cutting, TD-PSOLA, joins, prosody, render.

Every signal here is synthetic (pulse trains through two resonators, noise, silence); none is a voice.
"""
import unittest

import numpy as np

from voice_build import engine as E, phones as ph, reverse_phones as rp

SR = 16000
FORMANTS = {"AA": (730, 1090), "IY": (270, 2290)}


def resonate(x, freq, bandwidth):
    r = np.exp(-np.pi * bandwidth / SR)
    a1, a2 = 2 * r * np.cos(2 * np.pi * freq / SR), -r * r
    y = np.zeros_like(x)
    for n in range(len(x)):
        y[n] = x[n] + a1 * (y[n - 1] if n else 0.0) + a2 * (y[n - 2] if n > 1 else 0.0)
    return y


def pulses(seconds, f0):
    x = np.zeros(int(seconds * SR))
    x[::int(round(SR / f0))] = 1.0
    return x


def segment(phone, seconds, rng, f0=120.0):
    cls = "silence" if phone == "pau" else ph.table()[phone]["class"]
    n = int(seconds * SR)
    if cls in ("vowel", "nasal"):
        f1, f2 = FORMANTS.get(phone, (300, 1200))
        y = resonate(resonate(pulses(seconds, f0), f1, 80), f2, 120)
        return y / np.max(np.abs(y)) * (0.5 if cls == "vowel" else 0.25)
    if cls == "fricative":
        return rng.normal(0, 0.1, n)
    if cls == "stop":
        y = np.zeros(n)
        y[int(n * 0.6):int(n * 0.6) + 80] = rng.normal(0, 0.3, 80)
        return y
    return np.zeros(n)


def take(identifier, sequence, rng):
    parts, labels, pos = [], [], 0
    for phone in sequence:
        s = segment(phone, 0.12, rng)
        parts.append(s)
        labels.append({"phone": phone, "start_frame": pos, "end_frame": pos + len(s)})
        pos += len(s)
    return {"id": identifier, "samples": np.concatenate(parts), "labels": labels}


LEXICON = {"mass": ["M", "AA1", "S"], "see": ["S", "IY1"], "me": ["M", "IY1"], "seem": ["S", "IY1", "M"],
           "miss": {"pron": ["M", "IY1", "S"], "rev": ["S", "AA1", "M"]}}


class EngineFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(7)
        sequences = [["pau", "M", "AA", "S", "IY", "pau"], ["pau", "S", "AA", "M", "IY", "M", "pau"],
                     ["pau", "IY", "S", "pau"], ["pau", "AA", "M", "AA", "pau"], ["S", "M", "IY", "AA", "S", "S"]]
        cls.bank = E.build_bank([take(f"t{i}", s, rng) for i, s in enumerate(sequences)], SR)
        cls.voice = E.Voice(cls.bank, LEXICON)


class AnalysisTests(unittest.TestCase):
    def test_marks_follow_the_glottal_period_when_voiced(self):
        x = resonate(pulses(0.3, 100.0), 700, 80)
        marks, voiced = E.pitch_marks(x, SR)
        inner = np.diff(marks[voiced])[3:-3]
        self.assertTrue(len(inner) > 10)
        self.assertLess(np.max(np.abs(inner - SR / 100.0)), 4)

    def test_unvoiced_regions_get_ten_millisecond_marks(self):
        x = np.random.default_rng(3).normal(0, 0.1, SR // 5)
        marks, voiced = E.pitch_marks(x, SR)
        self.assertFalse(voiced.any())
        self.assertTrue(np.all(np.diff(marks) == SR // 100))

    def test_mean_f0(self):
        self.assertAlmostEqual(E.mean_f0(resonate(pulses(0.3, 150.0), 700, 80), SR), 150.0, delta=3)
        self.assertIsNone(E.mean_f0(np.zeros(SR // 4), SR))

    def test_cut_points(self):
        labels = [{"phone": "S", "start_frame": 0, "end_frame": 100},
                  {"phone": "AA1", "start_frame": 100, "end_frame": 300},
                  {"phone": "T", "start_frame": 300, "end_frame": 400}]
        cuts = E.cut_diphones(labels)
        self.assertEqual(cuts[0], {"key": "S-AA", "start": 50, "mid": 100, "end": 200})
        # A stop's cut point sits in its closure, before the release.
        self.assertEqual(cuts[1], {"key": "AA-T", "start": 200, "mid": 300, "end": 335})

    def test_bad_labels(self):
        with self.assertRaises(E.EngineError):
            E.cut_diphones([{"phone": "S", "start_frame": 0, "end_frame": 10}, {"phone": "AA", "start_frame": 12, "end_frame": 20}])
        with self.assertRaises(E.EngineError):
            E.cut_diphones([{"phone": "S", "start_frame": 10, "end_frame": 10}, {"phone": "AA", "start_frame": 10, "end_frame": 20}])
        with self.assertRaises(E.EngineError):
            E.cut_diphones([{"phone": "Q", "start_frame": 0, "end_frame": 10}, {"phone": "AA", "start_frame": 10, "end_frame": 20}])
        with self.assertRaises(E.EngineError):
            E.cut_diphones([])


class SynthesisTests(unittest.TestCase):
    def setUp(self):
        self.x = resonate(pulses(0.2, 120.0), 700, 80)
        self.marks, self.voiced = E.pitch_marks(self.x, SR)

    def test_psola_reaches_the_planned_f0_and_duration(self):
        for f0, seconds in ((150.0, 0.2), (95.0, 0.3), (130.0, 0.12)):
            y = E.td_psola(self.x, self.marks, self.voiced, SR, duration=seconds, f0=f0)
            self.assertEqual(len(y), int(round(seconds * SR)))
            self.assertAlmostEqual(E.mean_f0(y, SR), f0, delta=f0 * 0.05)
            self.assertTrue(np.isfinite(y).all())

    def test_psola_without_f0_keeps_the_source_pitch(self):
        y = E.td_psola(self.x, self.marks, self.voiced, SR, duration=0.4)
        self.assertAlmostEqual(E.mean_f0(y, SR), 120.0, delta=6)

    def test_each_half_takes_its_own_planned_duration(self):
        voiced = resonate(pulses(0.1, 120.0), 700, 80)
        unit = np.concatenate((voiced / np.max(np.abs(voiced)), np.zeros(int(0.1 * SR))))
        marks, flags = E.pitch_marks(unit, SR)
        mid = int(0.1 * SR)
        # A short first phone and a long second one: the boundary must land at 0.04 s, not halfway.
        y = E.td_psola(unit, marks, flags, SR, duration=0.3, f0=120.0, mid=mid, first=0.04)
        edge = int(0.04 * SR)
        period = int(SR / 120)
        self.assertGreater(np.max(np.abs(y[:edge - period])), 0.2)
        self.assertLess(np.max(np.abs(y[edge + 2 * period:])), 0.05)
        uniform = E.td_psola(unit, marks, flags, SR, duration=0.3, f0=120.0)
        self.assertGreater(np.max(np.abs(uniform[int(0.1 * SR):int(0.14 * SR)])), 0.2)
        for kw in ({"mid": 0, "first": 0.04}, {"mid": mid, "first": 0.3}):
            with self.assertRaises(E.EngineError):
                E.td_psola(unit, marks, flags, SR, duration=0.3, **kw)

    def test_join_is_equal_power_and_click_free(self):
        a = resonate(pulses(0.1, 120.0), 700, 80)
        b = resonate(pulses(0.1, 120.0), 750, 80)
        out, overlap = E.join(a, b, SR, period=SR / 120)
        self.assertTrue(int(SR * E.JOIN_MIN_SECONDS) <= overlap <= int(SR * E.JOIN_MAX_SECONDS))
        self.assertEqual(len(out), len(a) + len(b) - overlap)
        seam = slice(len(a) - overlap - 40, len(a) + 40)
        jump = np.max(np.abs(np.diff(out[seam])))
        self.assertLessEqual(jump, 1.5 * max(np.max(np.abs(np.diff(a))), np.max(np.abs(np.diff(b)))))

    def test_mirror_unit_is_the_reversed_forward_unit(self):
        unit = {"samples": self.x, "mid": 1000, "marks": self.marks, "voiced": self.voiced, "f0": 120.0}
        m = E.mirror_unit(unit)
        self.assertTrue(np.array_equal(m["samples"], self.x[::-1]))
        self.assertEqual(m["mid"], len(self.x) - 1000)
        self.assertTrue(np.all(np.diff(m["marks"]) > 0))
        self.assertEqual(sorted(m["marks"].tolist()), sorted((len(self.x) - 1 - self.marks).tolist()))


class PlanTests(unittest.TestCase):
    def word(self, phones, i, **kw):
        return {"phones": phones, "word_index": i, "accent": kw.get("accent", False), "punct": kw.get("punct", ""),
                "f0": kw.get("f0"), "rate": kw.get("rate", 1.0)}

    def test_final_lengthening_declination_and_accent(self):
        p = E.plan([self.word(["M", "AA1"], 0), self.word(["M", "AA1"], 1)], base_f0=100.0, seed=1)
        self.assertGreater(p[3]["seconds"], p[1]["seconds"] * 1.2)  # last syllable lengthened
        self.assertLess(p[3]["f0"], p[1]["f0"])  # declination
        q = E.plan([self.word(["M", "AA1"], 0, accent=True), self.word(["M", "AA1"], 1)], base_f0=100.0, seed=1)
        self.assertGreater(q[1]["f0"], p[1]["f0"])

    def test_final_fall_and_rise(self):
        flat = E.plan([self.word(["M", "AA1"], 0)], base_f0=100.0, seed=1)
        fall = E.plan([self.word(["M", "AA1"], 0, punct=".")], base_f0=100.0, seed=1)
        rise = E.plan([self.word(["M", "AA1"], 0, punct="?")], base_f0=100.0, seed=1)
        self.assertLess(fall[1]["f0"], flat[1]["f0"])
        self.assertGreater(rise[1]["f0"], flat[1]["f0"])

    def test_markup_overrides_and_seed(self):
        slow = E.plan([self.word(["M", "AA1"], 0, rate=0.5, f0=200.0)], base_f0=100.0, seed=1)
        base = E.plan([self.word(["M", "AA1"], 0)], base_f0=100.0, seed=1)
        self.assertAlmostEqual(slow[0]["seconds"], base[0]["seconds"] * 2, places=9)
        self.assertGreater(slow[0]["f0"], 190)
        self.assertEqual(base, E.plan([self.word(["M", "AA1"], 0)], base_f0=100.0, seed=1))
        self.assertNotEqual(base, E.plan([self.word(["M", "AA1"], 0)], base_f0=100.0, seed=2))


class RenderTests(EngineFixture):
    def test_determinism(self):
        a = self.voice.render("^mass, see me / seem?", seed=3)
        b = self.voice.render("^mass, see me / seem?", seed=3)
        self.assertTrue(np.array_equal(a[0], b[0]))
        self.assertEqual(a[1], b[1])
        c = self.voice.render("^mass, see me / seem?", seed=4)
        self.assertFalse(np.array_equal(a[0], c[0]))

    def test_timing_map(self):
        buf, timing, warnings = self.voice.render("mass see / me", seed=1)
        self.assertEqual([w["key"] for w in timing["words"]], ["mass", "see", "me"])
        starts = [w["start"] for w in timing["words"]]
        self.assertEqual(starts, sorted(starts))
        self.assertLess(starts[-1], len(buf) / SR)
        self.assertEqual([p["phone"] for p in timing["phones"]], ["M", "AA1", "S", "S", "IY1", "M", "IY1"])
        # The short pause sits between "see" and "me".
        self.assertGreater(starts[2] - timing["phones"][4]["start"], E.PAUSE_SECONDS["short"])
        self.assertEqual(warnings, [])

    def test_every_pause_is_kept(self):
        plain, t0, _ = self.voice.render("me", seed=1)
        lead, t1, _ = self.voice.render("/ me", seed=1)
        short = int(E.PAUSE_SECONDS["short"] * SR)
        self.assertEqual(len(lead), len(plain) + short)
        self.assertTrue(np.array_equal(lead[short:], plain))
        self.assertAlmostEqual(t1["words"][0]["start"], t0["words"][0]["start"] + short / SR, places=5)
        one, _, _ = self.voice.render("me / me", seed=1)
        both, _, _ = self.voice.render("me / // me", seed=1)
        self.assertEqual(len(both) - len(one), int(E.PAUSE_SECONDS["long"] * SR))

    def test_mirror_mode(self):
        buf, timing, _ = self.voice.render("mass see", mode="mirror", seed=1)
        self.assertTrue(np.isfinite(buf).all())
        self.assertEqual([p["phone"] for p in timing["phones"]], ["M", "AA1", "S", "S", "IY1"])

    def test_red_room_reversed_again_matches_the_reversed_phone_order(self):
        red, timing, _ = self.voice.render("mass see", mode="redroom", seed=5)
        reversed_line = rp.reverse_line([("mass", LEXICON["mass"]), ("see", LEXICON["see"])])
        markup = " ".join(f"{w['word']}{{{' '.join(w['phones'])}}}" for w in reversed_line)
        forward, ftiming, _ = self.voice.render(markup, seed=5)
        self.assertTrue(np.array_equal(red[::-1], forward))
        order = [p["phone"] for p in reversed(timing["phones"])]
        self.assertEqual(order, [t for w in reversed_line for t in w["phones"]])

    def test_lexicon_rev_override(self):
        _, timing, _ = self.voice.render("<rev>miss</rev>", seed=1)
        self.assertEqual([p["phone"] for p in timing["phones"]], ["M", "AA1", "S"])

    def test_mixed_spans(self):
        buf, timing, warnings = self.voice.render("mass <rev>see</rev> <perf>me</perf>", seed=2)
        self.assertEqual([w["key"] for w in timing["words"]], ["mass", "see", "me"])
        self.assertIn({"code": "no_performed_units", "word": "me"}, warnings)

    def test_refusals(self):
        with self.assertRaises(E.EngineError) as caught:
            self.voice.render("mass unknownword")
        self.assertEqual(caught.exception.context["words"], ["unknownword"])
        self.assertEqual(self.voice.unknown_words("mass unknownword"), ["unknownword"])
        with self.assertRaises(E.EngineError) as caught:
            self.voice.render("mass{M AA1 Z}")
        self.assertEqual(caught.exception.context["units"], ["AA-Z", "Z-pau"])
        for kwargs in ({"mode": "backwards"}, {"rate": 9}):
            with self.assertRaises(E.EngineError):
                self.voice.render("mass", **kwargs)
        with self.assertRaises(E.EngineError):
            self.voice.render("/ //")

    def test_bank_metadata(self):
        unit = self.bank["units"]["AA-S"]
        self.assertAlmostEqual(unit["f0"], 120.0, delta=4)
        self.assertEqual(unit["take"], "t0")
        self.assertTrue(unit["voiced"].any() and not unit["voiced"].all())
        self.assertAlmostEqual(self.voice.base_f0, 120.0, delta=6)


if __name__ == "__main__":
    unittest.main()
