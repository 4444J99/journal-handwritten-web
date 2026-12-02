"""Avatar candidates side by side with the review set (journal-handwritten-web #70, D13)."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import avatar_options as av  # noqa: E402

PAPER = (236, 228, 210)


def figure(size=1200, reach=0.30, width=10, exif=False):
    """A stick figure on paper; `reach` is how far the arms run from the centre (share of the side)."""
    im = Image.new("RGB", (size, size), PAPER)
    d = ImageDraw.Draw(im)
    c = size // 2
    d.ellipse((c - 60, c - 300, c + 60, c - 180), outline=(20, 20, 20), width=3)   # faint head
    d.line((c, c - 180, c, c + 100), fill=(10, 10, 10), width=width)
    d.line((c, c + 100, c - 200, c + 380), fill=(10, 10, 10), width=width)
    d.line((c, c + 100, c + 200, c + 380), fill=(10, 10, 10), width=width)
    r = int(size * reach)
    d.line((c, c - 100, c - r, c - r), fill=(10, 10, 10), width=width)
    d.line((c, c - 100, c + r, c - r), fill=(10, 10, 10), width=width)
    buf = io.BytesIO()
    kw = {}
    if exif:
        e = Image.Exif()
        e[0x010F] = "Camera"
        kw["exif"] = e.tobytes()
    im.save(buf, "JPEG", quality=95, **kw)
    return buf.getvalue()


class Options(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / "own.jpg").write_bytes(figure(reach=0.30))
        (self.d / "wide.jpg").write_bytes(figure(reach=0.49, exif=True))
        self.out = self.d / "sheet"

    def tearDown(self):
        self.tmp.cleanup()

    def run_build(self, **kw):
        return av.build([self.d / "own.jpg", self.d / "wide.jpg"], self.out,
                        kw.get("labels", {"own": "own angle", "wide": "wide"}))

    def test_review_set_per_candidate(self):
        m = self.run_build()
        for key in ("01-own", "02-wide"):
            with Image.open(self.out / key / "square.png") as im:
                self.assertEqual(im.size, (1080, 1080))
            for s in (540, 110):
                with Image.open(self.out / key / f"circle-{s}.png") as im:
                    self.assertEqual(im.size, (s, s))
                    self.assertEqual(im.mode, "RGBA")
                    self.assertEqual(im.getpixel((0, 0))[3], 0)          # outside the circle: transparent
                    self.assertEqual(im.getpixel((s // 2, s // 2))[3], 255)
        self.assertIsNone(m["chosen"])
        html = (self.out / "index.html").read_text()
        self.assertIn("none is chosen", html)
        self.assertIn("own angle", html)
        self.assertIn('content=noindex', html)

    def test_measurements(self):
        m = self.run_build()
        own, wide = (c["measurements"] for c in m["candidates"])
        self.assertEqual(own["clipped_ink"], 0)
        self.assertGreater(own["edge_clearance_px"], 0)
        self.assertGreater(wide["clipped_ink"], 0)           # arms reaching the corners leave the circle
        self.assertLess(wide["edge_clearance_px"], 0)
        x0, y0, x1, y1 = own["ink_bbox"]
        self.assertTrue(0 < x0 < x1 <= 1080 and 0 < y0 < y1 <= 1080)
        self.assertEqual(own["paper"], [v for v in own["paper"]])
        self.assertTrue(all(abs(a - b) <= 3 for a, b in zip(own["paper"], PAPER)))
        self.assertGreater(own["ink_share_1080"], 0)
        self.assertIsNotNone(own["ink_share_ratio_110"])

    def test_metadata_reported_and_previews_clean(self):
        m = self.run_build()
        self.assertEqual(m["candidates"][0]["metadata"], [])
        self.assertIn("exif", m["candidates"][1]["metadata"])
        for p in self.out.rglob("*.png"):
            with Image.open(p) as im:
                self.assertFalse(im.getexif())
                self.assertNotIn("icc_profile", im.info)

    def test_deterministic_and_manifest(self):
        self.run_build()
        first = {p.relative_to(self.out): p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        self.run_build()
        second = {p.relative_to(self.out): p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        self.assertEqual(first, second)
        man = json.loads((self.out / "manifest.json").read_text())
        self.assertEqual(set(man["files"]), {str(p) for p in first if str(p) != "manifest.json"})
        self.assertEqual(man["candidates"][0]["sha256"], av.sha256((self.d / "own.jpg").read_bytes()))

    def test_candidates_never_edited(self):
        before = [(self.d / n).read_bytes() for n in ("own.jpg", "wide.jpg")]
        self.run_build()
        self.assertEqual(before, [(self.d / n).read_bytes() for n in ("own.jpg", "wide.jpg")])

    def test_small_or_oblong_candidate_is_not_enlarged_or_cropped(self):
        im = Image.new("RGB", (400, 300), PAPER)
        ImageDraw.Draw(im).line((50, 150, 350, 150), fill=(0, 0, 0), width=6)
        im.save(self.d / "small.png")
        m = av.build([self.d / "small.png"], self.out, {})
        notes = m["candidates"][0]["notes"]
        self.assertTrue(any("not square" in n for n in notes))
        self.assertTrue(any("not enlarged" in n for n in notes))
        x0, y0, x1, y1 = m["candidates"][0]["measurements"]["ink_bbox"]
        self.assertLessEqual(x1 - x0, 300 + 6)               # true size: the 300 px line stays 300 px

    def test_out_inside_the_repository_is_refused(self):
        with self.assertRaises(av.Refused):
            av.build([self.d / "own.jpg"], ROOT / "docs" / "avatar-sheet", {})
        self.assertFalse((ROOT / "docs" / "avatar-sheet").exists())
        av.check_out(ROOT / "release" / "avatar" / "x")      # the git-ignored folder is allowed

    def test_transparent_candidate_is_refused_and_an_opaque_alpha_is_not(self):
        # Review finding on #346: converting to RGB dropped alpha, so a black figure on transparent black
        # pixels became a black square. The tool refuses rather than choosing a background.
        im = Image.new("RGBA", (600, 600), (0, 0, 0, 0))
        ImageDraw.Draw(im).line((100, 300, 500, 300), fill=(0, 0, 0, 255), width=8)
        im.save(self.d / "clear.png")
        with self.assertRaises(av.Refused) as cm:
            av.build([self.d / "clear.png"], self.out, {})
        self.assertIn("transparent", str(cm.exception))
        self.assertFalse(self.out.exists())
        keyed = Image.new("P", (40, 40), 0)
        keyed.info["transparency"] = 0
        keyed.save(self.d / "keyed.png", transparency=0)
        with self.assertRaises(av.Refused):
            av.build([self.d / "keyed.png"], self.out, {})
        opaque = Image.new("RGBA", (400, 400), PAPER + (255,))
        ImageDraw.Draw(opaque).line((50, 200, 350, 200), fill=(0, 0, 0, 255), width=6)
        opaque.save(self.d / "opaque.png")
        m = av.build([self.d / "opaque.png"], self.out, {})
        self.assertIsNotNone(m["candidates"][0]["measurements"]["ink_bbox"])

    def test_colour_key_counts_only_where_the_key_is_used(self):
        # Review finding on #475: a 16-bit key compared after 8-bit conversion matched unused values.
        im = Image.new("I;16", (8, 8), 0)
        im.putpixel((1, 1), 65535)
        im.info["transparency"] = 255
        self.assertFalse(av.transparent(im), "key 255 is not a sample of this image")
        im.putpixel((2, 2), 255)
        self.assertTrue(av.transparent(im))
        grey = Image.new("L", (8, 8), 200)
        grey.info["transparency"] = 10
        self.assertFalse(av.transparent(grey))
        grey.putpixel((0, 0), 10)
        self.assertTrue(av.transparent(grey))
        rgb = Image.new("RGB", (8, 8), (250, 240, 230))
        rgb.info["transparency"] = (0, 0, 0)
        self.assertFalse(av.transparent(rgb))
        rgb.putpixel((3, 3), (0, 0, 0))
        self.assertTrue(av.transparent(rgb))
        # and through a saved 16-bit PNG with an unused key, the build accepts the candidate
        opaque = Image.new("I;16", (400, 400), 60000)
        ImageDraw.Draw(opaque).line((50, 200, 350, 200), fill=0, width=6)
        opaque.save(self.d / "deep.png", transparency=255)
        av.build([self.d / "deep.png"], self.out, {})

    def test_output_that_would_overwrite_a_candidate_is_refused(self):
        # Review finding on #346: a candidate at a generated destination was replaced by its preview.
        key = av.key_for(0, Path("square.png"))
        (self.out / key).mkdir(parents=True)
        cand = self.out / key / "square.png"
        cand.write_bytes((self.d / "own.jpg").read_bytes())
        before = cand.read_bytes()
        with self.assertRaises(av.Refused):
            av.build([cand], self.out, {})
        self.assertEqual(cand.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.out.rglob("*")), [key, "square.png"], "nothing written")
        # the same through a symlink in the output folder
        other, own_key = self.d / "other", av.key_for(0, self.d / "own.jpg")
        (other / own_key).mkdir(parents=True)
        (other / own_key / "square.png").symlink_to(self.d / "own.jpg")
        own = (self.d / "own.jpg").read_bytes()
        with self.assertRaises(av.Refused):
            av.build([self.d / "own.jpg"], other, {})
        self.assertEqual((self.d / "own.jpg").read_bytes(), own)
        self.assertEqual(av.main([str(cand), "--out", str(self.out)]), 64)

    def test_unreadable_candidate_and_bad_label(self):
        (self.d / "bad.jpg").write_bytes(b"not an image")
        with self.assertRaises(av.Refused):
            av.build([self.d / "bad.jpg"], self.out, {})
        with self.assertRaises(av.Refused):
            av.parse_labels(["nolabel"])
        self.assertEqual(av.main([str(self.d / "bad.jpg"), "--out", str(self.out)]), 64)

    def test_cli(self):
        self.assertEqual(av.main([str(self.d / "own.jpg"), "--out", str(self.out), "--label", "own=own angle"]), 0)
        self.assertTrue((self.out / "index.html").is_file())


if __name__ == "__main__":
    unittest.main()
