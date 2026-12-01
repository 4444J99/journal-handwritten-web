"""Sharpness option samples (journal-handwritten-web #226): size rules, tracing, sheet, determinism."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402
import sharpness_options as so  # noqa: E402


def ring(size=(120, 80)):
    """A synthetic ink ring (outer ellipse with a hole) and a dot, on paper."""
    im = Image.new("RGB", size, (240, 236, 228))
    d = ImageDraw.Draw(im)
    d.ellipse((10, 10, 70, 70), fill=(30, 30, 40))
    d.ellipse((25, 25, 55, 55), fill=(240, 236, 228))
    d.rectangle((90, 30, 105, 45), fill=(30, 30, 40))
    return im


class Tracing(unittest.TestCase):
    def test_square_contour_is_closed_on_pixel_edges(self):
        m = np.zeros((6, 6), bool)
        m[2:4, 2:4] = True
        loops = so.marching_squares(m)
        self.assertEqual(len(loops), 1)
        xs, ys = loops[0][:, 0], loops[0][:, 1]
        # 2x2 ink block, pixel centres 2.5 and 3.5: the 0.5 level runs half a pixel outside them
        self.assertEqual((xs.min(), xs.max(), ys.min(), ys.max()), (2.0, 4.0, 2.0, 4.0))
        self.assertAlmostEqual(abs(so.area(loops[0])), 3.5)

    def test_saddle_joins_ink_diagonally(self):
        m = np.zeros((4, 4), bool)
        m[1, 1] = m[2, 2] = True
        self.assertEqual(len(so.marching_squares(m)), 1)
        m = np.ones((4, 4), bool)
        m[1, 1] = m[2, 2] = False
        # the two paper pixels stay apart: one outer boundary plus two holes
        self.assertEqual(len(so.marching_squares(m)), 3)

    def test_hole_survives_and_tiny_specks_drop(self):
        im = ring()
        im.putpixel((110, 70), (0, 0, 0))            # one-pixel speck: under MIN_AREA
        tr = so.trace(im, 128)
        self.assertEqual(len(tr["contours"]), 3)     # ring outside, ring hole, square
        self.assertEqual(tr["raw_contours"], 4)
        drawn = np.asarray(so.raster(tr, 1.0).convert("L"))
        self.assertGreater(drawn[40, 40], 200)        # the hole is paper (even-odd)
        self.assertLess(drawn[40, 15], 80)            # the ring is ink
        self.assertGreater(so.agreement(tr), 0.95)

    def test_colours_are_measured(self):
        tr = so.trace(ring(), 128)
        self.assertEqual(tr["paper"], (240, 236, 228))
        self.assertEqual(tr["ink"], (30, 30, 40))

    def test_vector_scales_without_pixel_steps(self):
        tr = so.trace(ring(), 128)
        big = so.raster(tr, 4.0)
        self.assertEqual(big.size, (480, 320))
        g = np.asarray(big.convert("L"))
        # antialiased edge: intermediate values exist, the edge is not a 4 px staircase of two values
        self.assertGreater(len(np.unique(g)), 10)

    def test_svg_is_one_even_odd_path_in_source_pixels(self):
        doc = so.svg(so.trace(ring(), 128))
        self.assertIn('viewBox="0 0 120 80"', doc)
        self.assertEqual(doc.count("<path"), 1)
        self.assertIn('fill-rule="evenodd"', doc)
        self.assertEqual(doc.count("M"), 3)

    def test_otsu_separates_two_levels(self):
        im = Image.new("L", (10, 10), 230)
        im.paste(40, (0, 0, 10, 3))
        t = so.otsu(im)
        self.assertTrue(40 < t <= 230)
        self.assertEqual(int((np.asarray(im) < t).sum()), 30)

    def test_simplify_keeps_corners(self):
        sq = np.array([(x, 0.0) for x in range(10)] + [(10.0, y) for y in range(10)]
                      + [(x, 10.0) for x in range(10, 0, -1)] + [(0.0, y) for y in range(10, 0, -1)])
        out = so.simplify(sq)
        self.assertEqual(len(out), 4)
        self.assertAlmostEqual(abs(so.area(out)), 100.0)


class SizeRules(unittest.TestCase):
    def check(self, art, frame):
        tr = so.trace(art, 128)
        fw, fh, bw, bh = so.FRAMES[frame]
        fit = so.fit_scale(art.size, (bw, bh))
        cover = so.cover_scale(art.size, (fw, fh))
        out = {}
        for k in so.APPROACHES:
            im, m = so.sample(k, art, tr, frame)
            self.assertEqual(im.size, (fw, fh))
            self.assertLessEqual(m["subject"][0], bw)
            self.assertLessEqual(m["subject"][1], bh)
            out[k] = m
        # a: neither layer ever above true size
        self.assertLessEqual(out["a"]["subject_scale"], 1.0)
        self.assertLessEqual(out["a"]["backdrop_scale"], 1.0)
        self.assertEqual(out["a"]["subject_scale"], round(min(1.0, fit), 4))
        self.assertFalse(out["a"]["subject_raster_enlarged"] or out["a"]["backdrop_raster_enlarged"])
        # b: the vector is drawn at the fitting scale, whatever it is; no raster is enlarged
        self.assertEqual(out["b"]["subject_scale"], round(fit, 4))
        self.assertTrue(out["b"]["vector"])
        self.assertFalse(out["b"]["subject_raster_enlarged"] or out["b"]["backdrop_raster_enlarged"])
        # c: subject as a; only the backdrop may be enlarged, to the covering scale
        self.assertEqual(out["c"]["subject"], out["a"]["subject"])
        self.assertLessEqual(out["c"]["subject_scale"], 1.0)
        self.assertEqual(out["c"]["backdrop_scale"], round(cover, 4))
        self.assertEqual(out["c"]["backdrop_raster_enlarged"], cover > 1.0)
        return out

    def test_small_subject_in_both_frames(self):
        for frame in so.FRAMES:
            out = self.check(ring(), frame)
            self.assertEqual(out["a"]["subject"], [120, 80])           # stays at true size
            self.assertGreater(out["b"]["subject_scale"], 1.0)          # the vector is enlarged
            self.assertTrue(out["c"]["backdrop_raster_enlarged"])

    def test_large_subject_is_only_reduced(self):
        big = ring().resize((2400, 1600), Image.NEAREST)
        for frame in so.FRAMES:
            out = self.check(big, frame)
            for k in so.APPROACHES:
                self.assertLess(out[k]["subject_scale"], 1.0)

    def test_frames(self):
        self.assertEqual(so.FRAMES["square"], (1080, 1080, 900, 900))
        self.assertEqual(so.FRAMES["reader"][:2], (1135, 1600))
        with Image.open(ROOT / "site" / "img" / "p" / "diary1.jpg") as im:
            self.assertEqual(im.size, so.FRAMES["reader"][:2])


class Diary1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = fp.Inputs(ROOT)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "vf-0001"
        cls.m = so.build(cls.inp, "diary1", cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_source_is_true_size_page(self):
        self.assertEqual(self.m["source"]["file"], "production/assets/diary1.jpg")
        self.assertEqual(self.m["source"]["size"], [1390, 1959])

    def test_every_sample_is_written_at_its_frame(self):
        self.assertEqual(len(self.m["samples"]), 3 * len(so.FRAMES) * 3)
        for s in self.m["samples"]:
            with Image.open(self.out / s["file"]) as im:
                self.assertEqual(list(im.size), s["frame"])
            if s["approach"] in "ac":
                self.assertLessEqual(s["subject_scale"], 1.0)
            if s["approach"] == "a":
                self.assertLessEqual(s["backdrop_scale"], 1.0)

    def test_manifest_hashes_match(self):
        for rel, digest in self.m["files"].items():
            self.assertEqual(hashlib.sha256((self.out / rel).read_bytes()).hexdigest(), digest, rel)
        on_disk = json.loads((self.out / "manifest.json").read_text())
        self.assertEqual(on_disk["files"], self.m["files"])

    def test_sheet_shows_pixel_dimensions_and_no_poem_text(self):
        sheet = (self.out / "index.html").read_text()
        self.assertIn("1390 x 1959", sheet)
        for s in self.m["samples"]:
            self.assertIn(s["file"], sheet)
            self.assertIn("frame %d x %d" % tuple(s["frame"]), sheet)
            self.assertIn("subject %d x %d" % tuple(s["subject"]), sheet)
        lines = [fp.line_text(self.inp, ln)[0] for ls in fp.page_blocks(self.inp, "diary1") for ln in ls]
        texts = [sheet, (self.out / "manifest.json").read_text()] + [
            p.read_text() for p in (self.out / "trace").glob("*.svg")]
        for body in texts:
            for line in lines:
                t = " ".join(line.lower().split())
                if len(t) >= 8:
                    self.assertNotIn(t, body.lower())

    def test_traces_agree_with_the_ink(self):
        for name, t in self.m["traces"].items():
            self.assertGreater(t["agreement"], 0.9, name)

    def test_deterministic(self):
        art = Image.open(ROOT / "production" / "assets" / "diary1.jpg").convert("RGB")
        box = so.subject_boxes(self.inp, "diary1", art.size)["line1"]
        sub = art.crop(box)
        t = self.m["source"]["threshold"]
        one = so._png(so.sample("b", sub, so.trace(sub, t), "square")[0])
        two = so._png(so.sample("b", sub, so.trace(sub, t), "square")[0])
        self.assertEqual(one, two)
        self.assertEqual(hashlib.sha256(one).hexdigest(), self.m["files"]["b/square-line1.png"])

    def test_refuses_inside_repo_and_unknown_page(self):
        self.assertEqual(so.main(["diary1", "--out", str(ROOT / "tmp-sharpness")]), 64)
        self.assertFalse((ROOT / "tmp-sharpness").exists())
        with self.assertRaises(so.Refused):
            so.build(self.inp, "nope", Path(self.tmp.name) / "x")

    def test_refuses_poem_text(self):
        lines = [fp.line_text(self.inp, ln)[0] for ls in fp.page_blocks(self.inp, "diary1") for ln in ls]
        long = next(l for l in lines if len(l) >= 8)
        with self.assertRaises(so.Refused):
            so.no_poem_text(self.inp, "diary1", {"index.html": "x " + long + " y"})


if __name__ == "__main__":
    unittest.main()
