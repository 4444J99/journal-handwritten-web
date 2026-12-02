"""Reel, audio and MIDI option sheets (journal-handwritten-web #207): structure, determinism, no poem text."""
import hashlib
import json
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


class Timing(unittest.TestCase):
    """The reel timing maths, without a page."""

    def test_split(self):
        self.assertEqual(mo.split(10, 3), [4, 3, 3])
        self.assertEqual(sum(mo.split(481, 4)), 481)
        self.assertEqual(mo.split(2, 4), [1, 1, 0, 0])

    def test_quarter_is_duration(self):
        self.assertEqual(mo.quarter(15 * 24), (270, 90))
        self.assertEqual(mo.quarter(30 * 24), (540, 180))
        self.assertEqual(mo.quarter(30 * 30), (675, 225))
        self.assertEqual(mo.quarter(10), (8, 2))       # 7.5 rounds half up
        self.assertEqual(mo.quarter(9), (7, 2))        # 6.75
        for n in range(1, 2000):
            poem, card = mo.quarter(n)
            self.assertEqual(poem + card, n)
            self.assertLessEqual(abs(4 * poem - 3 * n), 2)

    def test_proportional(self):
        self.assertEqual(mo.proportional(270, 1, 2), 135)
        self.assertEqual(mo.proportional(270, 7, 12), 158)   # 157.5 rounds half up
        self.assertEqual(mo.proportional(540, 5, 13), 208)   # 207.69

    def test_options_cover_every_movement_placement_and_length(self):
        opts = mo.reel_options()
        self.assertEqual(len(opts), 6 * 3 * 2)
        self.assertEqual({(m, pl, s) for _, m, pl, s in opts},
                         {(m, pl, s) for m in "ABCDEV" for pl in ("end", "between", "start") for s in (15, 30)})
        self.assertEqual(len({stem for stem, *_ in opts}), len(opts))
        self.assertIn(("C-between-30s", "C", "between", 30), opts)

    def test_cut_segment_continues_the_movement(self):
        seen = []
        seg = mo.Segment(10, lambda i, m: seen.append((i, m)), False, "x")
        head, tail = mo.cut_segment(seg, 4)
        self.assertEqual((head.frames, tail.frames, head.brk, tail.brk), (4, 6, True, False))
        for i in range(head.frames):
            head.render(i, head.frames)
        for i in range(tail.frames):
            tail.render(i, tail.frames)
        self.assertEqual(seen, [(i, 10) for i in range(10)])
        self.assertEqual(mo.cut_segment(seg, 0), [seg])
        self.assertEqual(mo.cut_segment(seg, 10), [seg])

    def test_version_shots(self):
        holds, d = mo.version_shots(270, 2)
        self.assertEqual((holds, d), ([119, 118], 33))     # 270 // 8 = 33; 237 split in two
        holds, d = mo.version_shots(540, 3)
        self.assertEqual(d, 45)
        self.assertEqual(sum(holds) + 2 * d, 540)
        self.assertEqual(mo.version_shots(5, 2), ([3, 2], 0))
        with self.assertRaises(mo.Refused):
            mo.version_shots(270, 1)

    def test_schedule_and_card_span(self):
        segs = [mo.Segment(6, None, True, "full page"), mo.Segment(2, None, True, "card object"),
                mo.Segment(2, None, True, "card time"), mo.Segment(6, None, True, "half")]
        self.assertEqual(mo.schedule(segs, 4), [("full page", 0, 6, 0.0, 1.5), ("card object", 6, 2, 1.5, 2.0),
                                                ("card time", 8, 2, 2.0, 2.5), ("half", 10, 6, 2.5, 4.0)])
        self.assertEqual(mo.card_span(segs, 4), {"card_first_frame": 6, "card_frames": 4,
                                                 "card_from_s": 1.5, "card_to_s": 2.5})


class Reels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = mo.measure(fp.Inputs(ROOT, DB), "diary1", "2026-11-30")
        cls.before = mo.lines_before_break(cls.page)

    def test_diary1_has_a_stanza_break(self):
        self.assertIsNotNone(self.page.cut)
        self.assertTrue(0 < self.before < len(self.page.lines))

    def test_every_option_fills_its_frames(self):
        for fps in (24, 30):
            for stem, move, place, secs in mo.reel_options():
                n = secs * fps
                segs = mo.Reel(self.page, move, place, n).segments()
                self.assertEqual(sum(s.frames for s in segs), n, stem)
                span = mo.card_span(segs, fps)
                poem, card = mo.quarter(n)
                self.assertEqual(span["card_frames"], card, stem)
                # the card's quarter is one block of every domain, never interrupted
                labels = [s.label for s in segs]
                first = labels.index("card object")
                self.assertEqual(labels[first:first + len(fp.DOMAINS)], ["card " + d for d in fp.DOMAINS], stem)
                self.assertEqual(sum(1 for x in labels if x.startswith("card ")), len(fp.DOMAINS), stem)
                want = {"start": 0, "end": poem}.get(place)
                if want is not None:
                    self.assertEqual(span["card_first_frame"], want, stem)
                    self.assertEqual(span["card_from_s"], round(want / fps, 3), stem)

    def test_between_sits_at_the_stanza_break(self):
        n = 15 * 24
        poem_n, _ = mo.quarter(n)
        lines = len(self.page.lines)
        for move in "ABCDE":
            segs = mo.Reel(self.page, move, "between", n).segments()
            at = mo.card_span(segs, 24)["card_first_frame"]
            self.assertTrue(0 < at < poem_n, move)
            before = [s for s in segs if not s.label.startswith("card ")]
            poem_before = sum(s.frames for s in segs[:segs.index(next(s for s in segs if s.label == "card object"))])
            self.assertEqual(poem_before, at)
            if move in "BD":
                self.assertEqual(at, mo.proportional(poem_n, self.before, lines), move)
            self.assertTrue(before, move)
        a = mo.Reel(self.page, "A", "between", n).segments()
        self.assertEqual([s.label for s in a[:2]], ["full page", "half"])
        self.assertEqual(a[2].label, "card object")
        c = mo.Reel(self.page, "C", "between", n).segments()
        self.assertEqual(c[[s.label for s in c].index("card object") - 1].label, f"{self.before} lines")

    def test_between_matches_end_order_of_shots(self):
        for move in "ABCDE":
            end = mo.Reel(self.page, move, "end", 720).segments()
            between = mo.Reel(self.page, move, "between", 720).segments()
            poem = lambda segs: [(s.label) for s in segs if not s.label.startswith("card ")]  # noqa: E731
            self.assertEqual(sum(s.frames for s in end if not s.label.startswith("card ")),
                             sum(s.frames for s in between if not s.label.startswith("card ")), move)
            self.assertEqual(set(poem(end)), set(poem(between)), move)

    def test_one_shot_page_skips_between_only(self):
        import copy
        page = copy.copy(self.page)
        page.cut = None
        for move in "ABCDE":
            with self.assertRaises(mo.Refused):
                mo.Reel(page, move, "between", 96).segments()
            for place in ("end", "start"):
                self.assertEqual(sum(s.frames for s in mo.Reel(page, move, place, 96).segments()), 96)

    def test_versions_in_piece_order(self):
        self.assertEqual([v[0] for v in self.page.versions], ["diary1", "diary62a"])
        inp = fp.Inputs(ROOT, DB)
        self.assertEqual(mo.version_pages(inp, "diary62a"), ["diary1", "diary62a"])
        self.assertEqual(self.page.versions[1][1], inp.vf("diary62a"))
        # Review finding on #340: diary49a's first item (p092) is a single-version piece; the two-version
        # piece p091 (diary49, then diary49a) sets the order from either page.
        self.assertEqual([len(it["versions"]) for it in inp.items_on("diary49a")][:2], [1, 2])
        self.assertEqual(mo.version_pages(inp, "diary49a"), ["diary49", "diary49a"])
        self.assertEqual(mo.version_pages(inp, "diary49"), ["diary49", "diary49a"])

    def test_versions_reel(self):
        n = 15 * 24
        poem_n, _ = mo.quarter(n)
        end = mo.Reel(self.page, "V", "end", n).segments()
        labels = [s.label for s in end]
        a, b = (v[1] for v in self.page.versions)
        self.assertEqual(labels[:3], [f"version {a}", f"dissolve {a} to {b}", f"version {b}"])
        self.assertEqual(end[1].frames, poem_n // 8)
        between = mo.Reel(self.page, "V", "between", n).segments()
        self.assertEqual([s.label for s in between][:2], [f"version {a}", "card object"])
        self.assertEqual(between[len(fp.DOMAINS) + 1].label, f"dissolve {a} to {b}")
        # the dissolve starts near the first version and ends near the second, never at either
        dis = end[1]
        first, last = dis.render(0, dis.frames), dis.render(dis.frames - 1, dis.frames)
        va, vb = np.asarray(end[0].render(0, 1), float), np.asarray(end[2].render(0, 1), float)
        self.assertLess(np.abs(np.asarray(first, float) - va).mean(), np.abs(np.asarray(first, float) - vb).mean())
        self.assertLess(np.abs(np.asarray(last, float) - vb).mean(), np.abs(np.asarray(last, float) - va).mean())
        self.assertEqual(first.size, (mo.FW, mo.FH))

    def test_single_version_page_has_no_versions_reel(self):
        import copy
        page = copy.copy(self.page)
        page.versions = page.versions[:1]
        for place in mo.PLACES:
            with self.assertRaises(mo.Refused):
                mo.Reel(page, "V", place, 96).segments()

    def test_unknown_option_refused(self):
        with self.assertRaises(mo.Refused):
            mo.Reel(self.page, "F", "end", 96)
        with self.assertRaises(mo.Refused):
            mo.Reel(self.page, "A", "top", 96)

    def test_degree_stays_in_midi_range(self):
        self.assertTrue(all(0 <= mo.degree(d) <= 127 for d in range(200)))

    def test_never_enlarged(self):
        reel = mo.Reel(self.page, "E", "end", 8)
        self.assertLessEqual(reel.full.width, self.page.img.width)
        frame = reel.segments()[0].render(0, 1)
        self.assertEqual(frame.size, (mo.FW, mo.FH))


class Build(unittest.TestCase):
    def test_deterministic_and_text_free(self):
        with tempfile.TemporaryDirectory() as t:
            a, b = Path(t) / "a", Path(t) / "b"
            for d in (a, b):
                mo.build(fp.Inputs(ROOT, DB), "diary1", "2026-11-30", d, lengths=(4, 8), fps=2, bpms=(120,),
                         video=False)
            self.assertEqual(tree(a), tree(b))
            names = set(tree(a))
            self.assertIn("index.html", names)
            self.assertIn("midi/vf-0001_loops_120bpm.mid", names)
            self.assertEqual(len([n for n in names if n.startswith("reel/") and n.endswith(".jpg")]),
                             len(mo.reel_options((4, 8))))
            rows = json.loads((a / "reel" / "reels.json").read_text())
            self.assertEqual([r["stem"] for r in rows], [o[0] for o in mo.reel_options((4, 8))])
            for r in rows:
                self.assertNotIn("skipped", r)
                self.assertEqual(r["frames"], r["length"] * 2)
                self.assertEqual(r["poem_frames"] + r["card_frames"], r["frames"])
                self.assertEqual(sum(x[2] for x in r["shots"]), r["frames"])
            html_body = (a / "index.html").read_text()
            for stem, *_ in mo.reel_options((4, 8)):
                self.assertIn(f'src="reel/{stem}.jpg"', html_body)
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
