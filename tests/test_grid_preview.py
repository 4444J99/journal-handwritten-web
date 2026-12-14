"""tools/grid_preview.py: the profile-grid mock-up of the next posts, one grid per frame option (#47)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

try:
    from PIL import Image
    import facsimile_post as fp
    import grid_preview as gp
except ImportError as exc:  # pragma: no cover - the gate's environment has Pillow
    raise unittest.SkipTest(f"Pillow unavailable: {exc}")


class Geometry(unittest.TestCase):
    def test_crop_of_a_4x5_post_cuts_the_sides(self):
        self.assertEqual(gp.profile_crop((1080, 1350)), (34, 0, 1046, 1350))

    def test_crop_of_a_square_cuts_the_sides(self):
        self.assertEqual(gp.profile_crop((1080, 1080)), (135, 0, 945, 1080))

    def test_crop_of_a_tall_post_cuts_top_and_bottom(self):
        self.assertEqual(gp.profile_crop((900, 1600)), (0, 200, 900, 1400))

    def test_crop_of_an_exact_3x4_post_is_the_whole_post(self):
        self.assertEqual(gp.profile_crop((300, 400)), (0, 0, 300, 400))

    def test_outside_counts_each_side(self):
        self.assertEqual(gp.outside((10, 0, 100, 50), (20, 0, 90, 60)),
                         {"left": 10, "top": 0, "right": 10, "bottom": 0})
        self.assertEqual(set(gp.outside((30, 5, 80, 40), (20, 0, 90, 60)).values()), {0})


class GreyPost(unittest.TestCase):
    def test_page_centred_on_mid_grey_and_never_enlarged(self):
        small = Image.new("RGB", (200, 300), (250, 250, 250))
        post, drawn = gp.grey_post(small, (1080, 1350))
        self.assertEqual(post.size, (1080, 1350))
        self.assertEqual(drawn, (200, 300))
        self.assertEqual(post.getpixel((0, 0)), gp.GREY)
        self.assertEqual(post.getpixel((540, 675)), (250, 250, 250))

    def test_large_page_fits_inside_the_margins(self):
        big = Image.new("RGB", (3000, 4000), (250, 250, 250))
        post, drawn = gp.grey_post(big, (1080, 1350))
        self.assertLessEqual(drawn[0], 1080 - 2 * gp.MARGIN)
        self.assertLessEqual(drawn[1], 1350 - 2 * gp.MARGIN)

    def test_shadow_is_soft_and_below_the_page(self):
        img = Image.new("RGB", (400, 600), (255, 255, 255))
        post, drawn = gp.grey_post(img, (1080, 1350))
        x0, y0, x1, y1 = gp.page_box(post.size, drawn)
        below = post.getpixel((540, y1 + 6))
        above = post.getpixel((540, y0 - 6))
        self.assertLess(below[0], gp.GREY[0])          # darker below
        self.assertGreater(below[0], 0)                 # but not a hard black edge
        self.assertGreater(above[0], below[0])          # the light falls from above

    def test_treatment_9_needs_the_square(self):
        with self.assertRaises(gp.Refused):
            gp.treatment9_post(Image.new("RGB", (100, 100)), (1080, 1350))


class FakeInputs:
    def __init__(self, order, flagged=(), decisions=None):
        self.order = list(order)
        self.pages = {p: {} for p in order}
        self.flagged = set(flagged)
        self.db = {"decisions": decisions or {}}


class Selection(unittest.TestCase):
    ORDER = ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8"]

    def test_posted_first_then_the_next_pages_with_flagged_held(self):
        s = gp.select_pages(FakeInputs(self.ORDER, {"p3"}), 4, posted={"p1": "2026-11-30"})
        self.assertEqual(s["pages"], ["p1", "p2", "p4", "p5"])
        self.assertEqual(s["posted"], ["p1"])
        self.assertEqual([h["page"] for h in s["held"]], ["p3"])

    def test_a_flagged_page_marked_public_is_slated(self):
        inp = FakeInputs(self.ORDER, {"p3"}, {"vis-p3": {"choice": "public"}})
        s = gp.select_pages(inp, 4, posted={"p1": "2026-11-30"})
        self.assertEqual(s["pages"], ["p1", "p2", "p3", "p4"])
        self.assertEqual(s["held"], [])

    def test_withdrawn_pages_are_neither_shown_nor_slated(self):
        posted = {"p1": "2026-11-30", "p2": "withdrawn 2026-12-01"}
        s = gp.select_pages(FakeInputs(self.ORDER), 4, posted=posted)
        self.assertEqual(s["pages"], ["p1", "p3", "p4", "p5"])
        self.assertEqual(s["posted"], ["p1"])
        s = gp.select_pages(FakeInputs(self.ORDER), 3, pages=["p1", "p2"], posted=posted)
        self.assertEqual(s["posted"], ["p1"])

    def test_the_newest_posts_not_the_oldest(self):
        posted = {p: "2026-12-%02d" % (i + 1) for i, p in enumerate(self.ORDER[:6])}
        s = gp.select_pages(FakeInputs(self.ORDER), 4, posted=posted)
        # one row of the newest current posts, then the next pages
        self.assertEqual(s["pages"], ["p4", "p5", "p6", "p7"])
        self.assertEqual(s["posted"], ["p4", "p5", "p6"])

    def test_posting_day_orders_the_profile(self):
        posted = {"p1": "2026-12-05", "p2": "2026-12-01"}   # p1 re-posted after p2
        s = gp.select_pages(FakeInputs(self.ORDER), 3, posted=posted, upcoming=0)
        self.assertEqual(s["pages"], ["p2", "p1"])

    def test_recent_posts_fill_in_when_few_pages_are_left(self):
        posted = {p: "2026-12-%02d" % (i + 1) for i, p in enumerate(self.ORDER[:7])}
        s = gp.select_pages(FakeInputs(self.ORDER), 5, posted=posted)
        self.assertEqual(s["pages"], ["p4", "p5", "p6", "p7", "p8"])

    def test_next_and_start(self):
        s = gp.select_pages(FakeInputs(self.ORDER), 4, posted={"p1": "2026-11-30"}, upcoming=2, start="p5")
        self.assertEqual(s["pages"], ["p1", "p5", "p6"])
        s = gp.select_pages(FakeInputs(self.ORDER), 2, start="p4")
        self.assertEqual(s["pages"], ["p4", "p5"])

    def test_explicit_pages_in_the_order_given(self):
        s = gp.select_pages(FakeInputs(self.ORDER, {"p2"}), 9, pages=["p5", "p2"], posted={"p2": "x"})
        self.assertEqual(s["pages"], ["p5", "p2"])
        self.assertEqual(s["posted"], ["p2"])

    def test_refusals(self):
        inp = FakeInputs(self.ORDER)
        for kw in ({"pages": ["nope"]}, {"pages": ["p1", "p1"]}, {"start": "nope"}, {"upcoming": 4}, {"upcoming": -1}):
            with self.assertRaises(gp.Refused):
                gp.select_pages(inp, 3, **kw)
        with self.assertRaises(gp.Refused):
            gp.select_pages(inp, 0)


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = fp.Inputs(fp.ROOT)
        cls.pages = [p for p in cls.inp.order if p not in cls.inp.flagged][:4]
        cls.sel = {"pages": cls.pages, "posted": cls.pages[:1], "held": []}
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "a"
        cls.m = gp.build(cls.inp, cls.sel, cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_files_and_nothing_chosen(self):
        self.assertIsNone(self.m["chosen"])
        for name in gp.OPTIONS:
            self.assertTrue((self.out / name / "grid.jpg").exists())
            for pid in self.pages:
                self.assertTrue((self.out / name / f"{self.inp.vf(pid)}.jpg").exists())
        for f in ("index.html", "sheet.jpg", "manifest.json"):
            self.assertTrue((self.out / f).exists())
        self.assertIn("release/facsimile/palette.json", self.m["inputs"])
        self.assertEqual(self.m["options"]["treatment-9"]["palette"], "release/facsimile/palette.json")
        on_disk = json.loads((self.out / "manifest.json").read_text())
        self.assertEqual(on_disk["files"], self.m["files"])

    def test_grid_shape_newest_first(self):
        with Image.open(self.out / "grey-4x5" / "grid.jpg") as g:
            self.assertEqual(g.size, (3 * gp.TILE_W + 2 * gp.GUTTER, 2 * gp.TILE_H + gp.GUTTER))
        page = (self.out / "index.html").read_text()
        newest = self.inp.vf(self.pages[-1])
        self.assertIn(f"<td>row 1, column 1</td><td>{newest}</td>", page)

    def test_post_sizes_and_report(self):
        for pid in self.pages:
            r = self.m["report"]["grey-4x5"][pid]
            self.assertEqual(r["size"], [1080, 1350])
            self.assertEqual(r["crop"], [34, 0, 1046, 1350])
            self.assertEqual(self.m["report"]["treatment-9"][pid]["size"], [1080, 1080])
            for name in gp.OPTIONS:
                with Image.open(self.inp.scan_path(pid)) as im:
                    d = self.m["report"][name][pid]["drawn"]
                    self.assertLessEqual(d[0], im.width)   # never above true size
                    self.assertLessEqual(d[1], im.height)

    def test_deterministic(self):
        out2 = Path(self.tmp.name) / "b"
        m2 = gp.build(self.inp, self.sel, out2)
        self.assertEqual(m2["files"], self.m["files"])

    def test_refuses_poem_text(self):
        line = next(fp.line_text(self.inp, ln)[0] for pid in self.pages for ls in fp.page_blocks(self.inp, pid)
                    for ln in ls if len(" ".join(fp.line_text(self.inp, ln)[0].split())) >= 8)
        with self.assertRaises(gp.Refused):
            gp.no_poem_text(self.inp, self.pages, {"x": "before " + line + " after"})

    def test_out_inside_the_repository_is_refused(self):
        self.assertEqual(gp.main(["--out", str(fp.ROOT / "release" / "grid-test"), "--count", "1"]), 64)
        self.assertFalse((fp.ROOT / "release" / "grid-test").exists())

    def test_main_writes_outside(self):
        out = Path(self.tmp.name) / "c"
        self.assertEqual(gp.main(["--out", str(out), "--pages", ",".join(self.pages[:2])]), 0)
        self.assertEqual(json.loads((out / "manifest.json").read_text())["pages"], self.pages[:2])
        self.assertEqual(gp.main(["--out", str(out), "--pages", "nope"]), 64)


if __name__ == "__main__":
    unittest.main()
