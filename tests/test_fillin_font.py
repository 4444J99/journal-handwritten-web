"""Font fill-in sheet ingest (#15): sheet layout, mark finding, ink tracing and the test font.

The photographs here are synthetic: the blank sheet rendered from the PDF's own layout, letters
from the bundled DejaVu Sans Mono written on the cells' baselines, then the page tilted in
perspective on a darker table, shaded, blurred, noised and saved as JPEG.
"""
from __future__ import annotations

import io
import json
import random
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import fillin_font as ff

MONO = ROOT / "tools" / "fonts" / "DejaVuSansMono.ttf"
BASE = ROOT / "site" / "fonts" / "handwriting.woff2"
LAYOUT = ff.read_layout()
PAGES = {p["page"]: p for p in LAYOUT["pages"]}


def write_on(page, fill, dpi):
    """The blank page with `fill` {(char, sample)} written in their cells, x-height on the dotted line."""
    im = ff.render_blank(page, dpi)
    d = ImageDraw.Draw(im)
    k = dpi / 72.0
    probe = ImageFont.truetype(str(MONO), 200)
    xh_ratio = (probe.getbbox("x", anchor="ls")[3] - probe.getbbox("x", anchor="ls")[1]) / 200
    for cell in page["cells"]:
        if (cell["char"], cell["sample"]) not in fill:
            continue
        xh_px = (cell["xheight"] - cell["baseline"]) * k
        font = ImageFont.truetype(str(MONO), max(8, round(xh_px / xh_ratio)))
        x = (cell["x"] + 7) * k
        y = (page["height"] - cell["baseline"]) * k
        d.text((x, y), cell["char"], font=font, fill=25, anchor="ls")
    return im


def photograph(sheet_im, seed=1, tilt=True):
    """Put the page on a table, tilt it in perspective, shade, blur, add noise; JPEG bytes."""
    rnd = random.Random(seed)
    W, H = sheet_im.size
    cw, ch = int(W * 1.18), int(H * 1.14)
    table = Image.new("L", (cw, ch), 105)
    ox, oy = (cw - W) // 2, (ch - H) // 2
    table.paste(sheet_im, (ox, oy))
    if tilt:
        corners = [(ox, oy), (ox + W, oy), (ox + W, oy + H), (ox, oy + H)]
        jitter = [(x + rnd.uniform(-0.03, 0.03) * W, y + rnd.uniform(-0.025, 0.025) * H) for x, y in corners]
        coeffs = ff.perspective_coeffs(jitter, corners)
        table = table.transform((cw, ch), Image.PERSPECTIVE, coeffs, Image.BICUBIC, fillcolor=105)
    shade = np.linspace(0.86, 1.0, cw)[None, :] * np.linspace(1.0, 0.9, ch)[:, None]
    arr = np.asarray(table.filter(ImageFilter.GaussianBlur(0.7)), float) * shade
    arr += np.random.default_rng(seed).normal(0, 3.0, arr.shape)
    buf = io.BytesIO()
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(buf, "JPEG", quality=88)
    return buf.getvalue()


class LayoutTests(unittest.TestCase):
    def test_sheet_pages_cells_and_samples(self):
        self.assertEqual([len(p["cells"]) for p in LAYOUT["pages"]], [116, 57])
        self.assertEqual(LAYOUT["samples"]["X"], 4)
        self.assertEqual(LAYOUT["samples"]["x"], 3)
        self.assertEqual("".join(LAYOUT["characters"][:7]), "XQZVKGJ")
        self.assertIn(",", LAYOUT["characters"])
        self.assertEqual(len(LAYOUT["characters"]), 29 + 19)
        for page in LAYOUT["pages"]:
            self.assertEqual(len(page["marks"]), 4)
            for c in page["cells"]:
                self.assertTrue(c["y"] < c["baseline"] < c["xheight"] < c["label_y"] < c["y"] + c["h"])

    def test_cells_read_in_writing_order(self):
        p1 = PAGES[1]["cells"]
        self.assertEqual([c["char"] for c in p1[:5]], ["X", "X", "X", "X", "Q"])
        self.assertEqual([c["sample"] for c in p1[:5]], [1, 2, 3, 4, 1])

    def test_blank_render_has_page_size(self):
        im = ff.render_blank(PAGES[1], 72)
        self.assertEqual(im.size, (612, 792))

    def test_not_a_sheet(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "x.pdf"
            bad.write_bytes(b"%PDF-1.3\n1 0 obj\n<< /Type /Catalog >>\nendobj\n")
            with self.assertRaises(ff.FillinError):
                ff.read_layout(bad)


class TraceTests(unittest.TestCase):
    def test_ring_gives_outline_and_hole_with_opposite_turns(self):
        m = np.zeros((10, 10), bool)
        m[2:8, 2:8] = True
        m[4:6, 4:6] = False
        loops = ff.trace(m)
        self.assertEqual(len(loops), 2)
        areas = sorted(ff.loop_area(lp) for lp in loops)
        self.assertEqual(areas, [-4.0, 36.0])

    def test_diagonal_pixels_join(self):
        m = np.zeros((4, 4), bool)
        m[1, 1] = m[2, 2] = True
        loops = ff.trace(m)
        self.assertEqual(len(loops), 1)
        self.assertEqual(ff.loop_area(loops[0]), 2.0)

    def test_glyph_contours_run_clockwise_for_truetype(self):
        m = np.zeros((40, 30), bool)
        m[5:35, 5:25] = True
        m[12:28, 12:18] = False
        made = ff.glyph_from_mask(m, 35, 10.0, min_area_px=4)
        glyph, advance, info = made
        self.assertEqual(info["contours"], 2)
        self.assertEqual(advance, 200 + 2 * ff.SIDE_BEARING)
        from fontTools.pens.recordingPen import RecordingPen
        from fontTools.pens.areaPen import AreaPen
        rec = RecordingPen()
        glyph.draw(rec, None)
        area = AreaPen()
        rec.replay(area)
        self.assertLess(area.value, 0)  # net area negative = outer clockwise in y-up (TrueType)

    def test_specks_are_dropped(self):
        m = np.zeros((20, 20), bool)
        m[3, 3] = True
        self.assertIsNone(ff.glyph_from_mask(m, 15, 10.0, min_area_px=4))


class IngestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="fillin-test-")
        cls.root = Path(cls.tmp.name)
        cls.fill1 = {("X", 1), ("X", 2), ("Q", 1), ("Z", 3), ("0", 1), ("7", 2), ("!", 1), ("(", 1), ("?", 4), (",", 1)}
        cls.fill2 = {("x", 1), ("B", 2), ("j", 1), ("q", 1)}
        cls.photo1 = cls.root / "p1.jpg"
        cls.photo1.write_bytes(photograph(write_on(PAGES[1], cls.fill1, 150), seed=3))
        cls.photo2 = cls.root / "p2.jpg"
        cls.photo2.write_bytes(photograph(write_on(PAGES[2], cls.fill2, 150), seed=5))
        cls.out = cls.root / "font"
        cls.manifest = ff.ingest([cls.photo1, cls.photo2], cls.out, dpi=200, picks=["X=2"])
        cls.font = TTFont(str(cls.out / cls.manifest["font_file"]))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_pages_detected_and_cells_classified(self):
        self.assertEqual([p["page"] for p in self.manifest["photos"]], [1, 2])
        filled = {(c["char"], c["sample"]) for c in self.manifest["cells"] if c["status"] == "filled"}
        self.assertEqual(filled, self.fill1 | self.fill2)
        self.assertEqual(len(self.manifest["cells"]), 116 + 57)
        self.assertEqual(self.manifest["pages_missing"], [])

    def test_font_maps_every_written_character(self):
        cmap = self.font.getBestCmap()
        for ch in {c for c, _ in self.fill1 | self.fill2}:
            self.assertIn(ord(ch), cmap, ch)
        self.assertNotIn(ord("K"), cmap)
        self.assertIn("K", self.manifest["characters_without_sample"])
        self.assertEqual(self.font["name"].getDebugName(1), ff.DEFAULT_FAMILY)

    def test_picks_and_default_are_recorded(self):
        g = {r["char"]: r for r in self.manifest["glyphs"]}
        self.assertEqual((g["X"]["sample"], g["X"]["basis"]), (2, "author --pick"))
        self.assertEqual(g["Z"]["sample"], 3)
        self.assertTrue(g["Z"]["basis"].startswith("first-filled"))

    def test_glyphs_sit_on_the_baseline_at_scale(self):
        mono = TTFont(str(MONO))
        m_cmap, m_glyf = mono.getBestCmap(), mono["glyf"]
        scale = ff.DEFAULT_XHEIGHT_UNITS / m_glyf[m_cmap[ord("x")]].yMax  # the dotted line is the x-height
        glyf, cmap = self.font["glyf"], self.font.getBestCmap()
        for ch in "XQ0xB":
            ours = glyf[cmap[ord(ch)]]
            ref = m_glyf[m_cmap[ord(ch)]]
            self.assertAlmostEqual(ours.yMin, ref.yMin * scale, delta=25, msg=ch)
            self.assertAlmostEqual(ours.yMax, ref.yMax * scale, delta=30, msg=ch)
            self.assertAlmostEqual(ours.xMax - ours.xMin, (ref.xMax - ref.xMin) * scale, delta=30, msg=ch)
        # descenders go below the baseline
        self.assertLess(glyf[cmap[ord("q")]].yMin, -80)
        self.assertLess(glyf[cmap[ord("(")]].yMin, -60)

    def test_outputs_and_manifest_carry_no_paths(self):
        names = sorted(p.name for p in self.out.iterdir())
        self.assertEqual(names, sorted([self.manifest["font_file"], "manifest.json", "proof.png"]))
        text = (self.out / "manifest.json").read_text()
        self.assertNotIn(str(self.root), text)
        self.assertNotIn("p1.jpg", text)
        self.assertEqual(json.loads(text)["sheet"]["sha256"], LAYOUT["sheet_sha256"])
        with Image.open(self.out / "proof.png") as im:
            self.assertGreater(im.size[1], 100)

    def test_existing_or_published_output_refused(self):
        with self.assertRaises(ff.FillinError):
            ff.ingest([self.photo1], self.out)
        with self.assertRaises(ff.FillinError):
            ff.ingest([self.photo1], ROOT / "site" / "fillin-test-never")
        self.assertFalse((ROOT / "site" / "fillin-test-never").exists())

    def test_bad_picks_refused(self):
        for pick in (["K=1"], ["X=9"], ["@=1"], ["X"]):
            with self.assertRaises(ff.FillinError, msg=pick):
                ff.ingest([self.photo1], self.root / ("bad-" + str(abs(hash(pick[0])))), dpi=120, picks=pick)

    def test_same_page_twice_refused(self):
        with self.assertRaises(ff.FillinError):
            ff.ingest([self.photo1, self.photo1], self.root / "twice", dpi=120)

    def test_photo_without_marks_refused(self):
        blank = self.root / "plain.png"
        Image.new("L", (600, 800), 230).save(blank)
        with self.assertRaises(ff.FillinError):
            ff.ingest([blank], self.root / "plain-out", dpi=120)


@unittest.skipUnless(BASE.exists(), "site font not present")
class BaseFontTests(unittest.TestCase):
    def test_base_glyphs_kept_and_sheet_glyphs_replace(self):
        with tempfile.TemporaryDirectory(prefix="fillin-base-") as tmp:
            root = Path(tmp)
            photo = root / "p1.jpg"
            photo.write_bytes(photograph(write_on(PAGES[1], {("X", 1), ("7", 1)}, 150), seed=9))
            m = ff.ingest([photo], root / "out", base=BASE, dpi=200, family="Trial Hand")
            font = TTFont(str(root / "out" / m["font_file"]))
            base = TTFont(str(BASE))
            self.assertEqual(font["name"].getDebugName(1), "Trial Hand")
            self.assertEqual(set(base.getBestCmap()), set(font.getBestCmap()))
            self.assertIn("GSUB", font)
            self.assertEqual(m["base"]["kept_tables"], ["GSUB"])
            self.assertEqual(m["xheight_units"], base["OS/2"].sxHeight)
            g = {r["char"]: r for r in m["glyphs"]}
            self.assertTrue(g["X"]["replaces_base"])
            # an untouched base glyph keeps its outline extent
            from fontTools.pens.boundsPen import BoundsPen
            bp = BoundsPen(base.getGlyphSet())
            base.getGlyphSet()["a"].draw(bp)
            op = BoundsPen(font.getGlyphSet())
            font.getGlyphSet()["a"].draw(op)
            for ours, theirs in zip(op.bounds, bp.bounds):
                self.assertAlmostEqual(ours, theirs, delta=3)
            self.assertNotEqual(font["glyf"]["X"].numberOfContours, 0)
            self.assertEqual(font["hmtx"]["X"][0], g["X"]["advance"])
            # the base font file itself is untouched and the result is a different font
            self.assertNotEqual(m["font_sha256"], m["base"]["sha256"])


class ReviewFindingTests(unittest.TestCase):
    """Review findings on #324: two-level photographs, composite base glyphs, GSUB at another scale."""

    def test_two_level_sheet_registers(self):
        im = ff.render_blank(PAGES[1], 80)
        self.assertLessEqual(max(im.size), 1000)               # no resize, so no intermediate shades
        bw = im.convert("L").point(lambda v: 0 if v < 128 else 255)
        self.assertEqual(np.unique(np.asarray(bw)).tolist(), [0, 255])
        self.assertEqual(ff._otsu(np.asarray(bw)), 0.0)          # every split scores the same; the first wins
        marks = ff.find_marks(bw)
        self.assertEqual(len(marks), 4)
        (x0, y0), (x1, _), (_, y2), _ = marks
        self.assertLess(x0, bw.width / 2)
        self.assertGreater(x1, bw.width / 2)
        self.assertLess(y0, bw.height / 2)
        self.assertGreater(y2, bw.height / 2)

    def test_composite_base_glyphs_and_substitutions_at_another_scale(self):
        mono = TTFont(str(MONO))
        self.assertNotEqual(mono["head"].unitsPerEm, ff.UPM)
        self.assertTrue(mono["glyf"]["Aacute"].isComposite())
        self.assertIn("GSUB", mono)
        base = ff._load_base(MONO)
        self.assertEqual(sorted(base["layout"]), ["GDEF", "GSUB"])
        # the composite is decomposed once and scaled once: its extent matches the source glyph's, rescaled
        from fontTools.pens.boundsPen import BoundsPen
        k = ff.UPM / mono["head"].unitsPerEm
        src = BoundsPen(mono.getGlyphSet())
        mono.getGlyphSet()["Aacute"].draw(src)
        g = base["glyphs"]["Aacute"]
        self.assertGreater(g.numberOfContours, 0)
        g.recalcBounds(None)
        for ours, theirs in zip((g.xMin, g.yMin, g.xMax, g.yMax), src.bounds):
            self.assertAlmostEqual(ours, theirs * k, delta=3)
        with tempfile.TemporaryDirectory(prefix="fillin-mono-") as tmp:
            root = Path(tmp)
            photo = root / "p1.jpg"
            photo.write_bytes(photograph(write_on(PAGES[1], {("X", 1)}, 150), seed=11))
            m = ff.ingest([photo], root / "out", base=MONO, dpi=200)
            font = TTFont(str(root / "out" / m["font_file"]))
            self.assertEqual(m["base"]["kept_tables"], ["GDEF", "GSUB"])
            self.assertIn("GSUB", font)
            self.assertEqual(font["GSUB"].table.LookupList.LookupCount, mono["GSUB"].table.LookupList.LookupCount)
            carets = font["GDEF"].table.LigCaretList
            if carets is not None and carets.LigGlyphCount:
                ours = [cv.Coordinate for lig in carets.LigGlyph for cv in lig.CaretValue if hasattr(cv, "Coordinate")]
                theirs = [cv.Coordinate for lig in mono["GDEF"].table.LigCaretList.LigGlyph
                          for cv in lig.CaretValue if hasattr(cv, "Coordinate")]
                self.assertEqual(ours, [round(c * k) for c in theirs])


class CaretTests(unittest.TestCase):
    def test_rescaled_format_3_caret_becomes_format_1(self):
        # Review finding on #475: a format-3 caret without its device table is invalid GDEF.
        from fontTools.ttLib.tables import otTables as ot
        dev = ot.Device()
        dev.StartSize, dev.EndSize, dev.DeltaFormat, dev.DeltaValue = 12, 12, 1, [1]
        c1, c3 = ot.CaretValue(), ot.CaretValue()
        c1.Format, c1.Coordinate = 1, 400
        c3.Format, c3.Coordinate, c3.DeviceTable = 3, 1000, dev
        lig = ot.LigGlyph()
        lig.CaretValue, lig.CaretCount = [c1, c3], 2
        gdef = ot.GDEF()
        gdef.LigCaretList = ot.LigCaretList()
        gdef.LigCaretList.LigGlyph = [lig]
        ff._rescale_carets(gdef, 0.5)
        self.assertEqual([(c.Format, c.Coordinate) for c in lig.CaretValue], [(1, 200), (1, 500)])
        self.assertFalse(hasattr(c3, "DeviceTable"))


class CliTests(unittest.TestCase):
    def test_layout_and_blank_commands(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(ff.main(["layout"]), 0)
        self.assertEqual(len(json.loads(out.getvalue())["pages"]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "b.png"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(ff.main(["blank", str(png), "--page", "2", "--dpi", "36"]), 0)
            with Image.open(png) as im:
                self.assertEqual(im.size, (306, 396))
            err = io.StringIO()
            with redirect_stderr(err), redirect_stdout(io.StringIO()):
                self.assertEqual(ff.main(["blank", str(png) + "x", "--page", "3"]), 2)
            self.assertIn("pages [1, 2]", err.getvalue())


if __name__ == "__main__":
    unittest.main()
