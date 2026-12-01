"""Reel, audio and MIDI option sheets (journal-handwritten-web #207): structure, determinism, no poem text."""
import hashlib
import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402
import media_options as mo  # noqa: E402

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"


def tree(d):
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(d).rglob("*")) if p.is_file()}


class Midi(unittest.TestCase):
    def test_vlq(self):
        self.assertEqual(mo.vlq(0), b"\x00")
        self.assertEqual(mo.vlq(0x7F), b"\x7f")
        self.assertEqual(mo.vlq(0x80), b"\x81\x00")
        self.assertEqual(mo.vlq(0x3FFF), b"\xff\x7f")
        self.assertEqual(mo.vlq(0x200000), b"\x81\x80\x80\x00")

    def test_track_chunk_orders_and_ends(self):
        body = mo.track_chunk([(120, 5, b"\x90\x3c\x40"), (0, 0, b"\x90\x40\x40"), (120, 0, b"\x80\x40\x00")])
        self.assertEqual(body[:4], b"MTrk")
        size = struct.unpack(">I", body[4:8])[0]
        self.assertEqual(size, len(body) - 8)
        # note-off before note-on at the same tick; end-of-track last
        self.assertEqual(body[8:], b"\x00\x90\x40\x40" + b"\x78\x80\x40\x00" + b"\x00\x90\x3c\x40" + b"\x00\xff\x2f\x00")

    def test_end_of_track_at_loop_boundary(self):
        body = mo.track_chunk([(0, 0, b"\x90\x40\x40"), (60, 0, b"\x80\x40\x00")], end=480)
        self.assertTrue(body.endswith(mo.vlq(420) + b"\xff\x2f\x00"))

    def test_duck_reaches_stack_channels(self):
        page = mo.measure(fp.Inputs(ROOT, DB), "diary1", "2026-11-30")
        ev = mo.duck_events(mo.loops(page)["A"][0], [mo.CHANNEL[k] for k in mo.STACK])
        chans = {d[0] & 0x0F for _, _, d in ev if d[0] & 0xF0 == 0xB0}
        self.assertEqual(chans, {mo.CHANNEL[k] for k in mo.STACK})

    def test_file_structure_and_tempo(self):
        page = mo.measure(fp.Inputs(ROOT, DB), "diary1", "2026-11-30")
        lp = mo.loops(page)
        data = mo.midi_file(lp, page, 40)
        info = mo.parse_midi(data)
        self.assertEqual(info, {"format": 1, "tracks": 9, "division": 480})
        self.assertIn(b"\xff\x51\x03" + (1_500_000).to_bytes(3, "big"), data)
        self.assertEqual(data, mo.midi_file(mo.loops(page), page, 40))
        with self.assertRaises(mo.Refused):
            mo.parse_midi(data[:-1])


class Events(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = mo.measure(fp.Inputs(ROOT, DB), "diary1", "2026-11-30")
        cls.lp = mo.loops(cls.page)

    def test_syllable_grid(self):
        notes, length = self.lp["A"]
        lines = self.page.lines
        self.assertEqual(sum(1 for n in notes if n.accent), len(lines))
        stanzas = len({ln.stanza for ln in lines})
        self.assertEqual(length, len(notes) + len(lines) + 2 * stanzas)

    def test_card_loop_follows_card(self):
        notes, length = self.lp["D"]
        fields = mo.card_fields(self.page.card)
        self.assertEqual(len(notes), len(fields))
        self.assertEqual([n.noise for n in notes], [v == "null" for _, v in fields])
        self.assertEqual(length, 3.0 * len(fields))

    def test_ranges(self):
        for k, (notes, length) in self.lp.items():
            for n in notes:
                self.assertTrue(0 <= n.pitch <= 127 and 0 <= n.vel <= 127, k)
                self.assertTrue(n.start + n.dur <= length + 1e-9, k)
                if n.pan is not None:
                    self.assertTrue(0 <= n.pan <= 127)
                if n.bend is not None:
                    self.assertTrue(-8192 <= n.bend <= 8191)

    def test_page_as_score_is_256_steps(self):
        self.assertEqual(self.lp["C"][1], 256.0)
        self.assertTrue(self.lp["C"][0])

    def test_duck_and_pan(self):
        grid, glen = self.lp["A"]
        total = int(round(2 * glen * mo.step_seconds(120) * mo.SR))
        gain, pan = mo.duck_pan(grid, glen, 120, total)
        first = int(round(grid[0].start * mo.step_seconds(120) * mo.SR))
        self.assertAlmostEqual(gain[first], 0.15)
        self.assertGreater(gain[first + int(mo.step_seconds(120) * mo.SR) - 1], 0.95)
        self.assertEqual(round(float(gain.min()), 2), 0.15)
        self.assertTrue(np.all((pan >= 0.25 - 1e-9) & (pan <= 0.75 + 1e-9)))
        self.assertGreater(pan.max(), 0.7)
        self.assertLess(pan.min(), 0.3)


class Reels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = mo.measure(fp.Inputs(ROOT, DB), "diary1", "2026-11-30")

    def test_split(self):
        self.assertEqual(mo.split(10, 3), [4, 3, 3])
        self.assertEqual(sum(mo.split(481, 4)), 481)

    def test_every_option_fills_its_frames(self):
        for stem, move, layout, place in mo.REELS:
            reel = mo.Reel(self.page, move, layout, place, 96)
            segs = reel.segments()
            self.assertEqual(sum(s.frames for s in segs), 96, stem)
            if layout == "time":
                meta = sum(s.frames for s in segs if s.label.startswith("card "))
                self.assertEqual(meta, 24, stem)

    def test_placement(self):
        start = mo.Reel(self.page, "A", "time", "start", 96).segments()
        self.assertTrue(start[0].label.startswith("card "))
        between = mo.Reel(self.page, "A", "time", "between", 96).segments()
        self.assertFalse(between[0].label.startswith("card "))
        self.assertFalse(between[-1].label.startswith("card "))

    def test_one_shot_page_skips_between_only(self):
        import copy
        page = copy.copy(self.page)
        page.cut = None
        with self.assertRaises(mo.Refused):
            mo.Reel(page, "A", "time", "between", 96).segments()
        self.assertEqual(sum(s.frames for s in mo.Reel(page, "A", "time", "end", 96).segments()), 96)

    def test_long_card_domain_fits_band(self):
        rows = [("domain", "text")] + [(f"k{i}", "v") for i in range(15)]
        band = mo.card_band(rows, (mo.FW, mo.SPACE_META_H))
        self.assertEqual(band.size, (mo.FW, mo.SPACE_META_H))
        with self.assertRaises(mo.Refused):
            mo.card_band([(f"k{i}", "v") for i in range(40)], (mo.FW, mo.SPACE_META_H))

    def test_degree_stays_in_midi_range(self):
        self.assertTrue(all(0 <= mo.degree(d) <= 127 for d in range(200)))

    def test_never_enlarged(self):
        reel = mo.Reel(self.page, "E", "time", "end", 8)
        self.assertLessEqual(reel.full.width, self.page.img.width)
        frame = reel.segments()[0].render(0, 1)
        self.assertEqual(frame.size, (mo.FW, mo.FH))


class Build(unittest.TestCase):
    def test_deterministic_and_text_free(self):
        with tempfile.TemporaryDirectory() as t:
            a, b = Path(t) / "a", Path(t) / "b"
            for d in (a, b):
                mo.build(fp.Inputs(ROOT, DB), "diary1", "2026-11-30", d, seconds=4, fps=2, bpms=(120,), video=False)
            self.assertEqual(tree(a), tree(b))
            names = set(tree(a))
            self.assertIn("index.html", names)
            self.assertIn("midi/vf-0001_loops_120bpm.mid", names)
            self.assertEqual(len([n for n in names if n.startswith("reel/")]), len(mo.REELS))
            page = mo.measure(fp.Inputs(ROOT, DB), "diary1", "2026-11-30")
            body = (a / "index.html").read_text().lower()
            for line in page.texts:
                t = " ".join(line.lower().split())
                if len(t) >= 8:
                    self.assertNotIn(t, body)
            self.assertIn('"chosen": null', (a / "manifest.json").read_text())

    def test_guard_refuses_a_line(self):
        page = mo.measure(fp.Inputs(ROOT, DB), "diary1", "2026-11-30")
        line = max(page.texts, key=len)
        with self.assertRaises(mo.Refused):
            mo.no_poem_text(page, {"x.html": "<p>" + line + "</p>"})

    def test_refuses_output_inside_repo(self):
        self.assertEqual(mo.main(["diary1", "--date", "2026-11-30", "--out", str(ROOT / "release" / "x"),
                                  "--no-video"]), 64)


if __name__ == "__main__":
    unittest.main()
