"""The facsimile colour system as data (release/facsimile/palette.json) and its option samples (#249)."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402
import palette_options as po  # noqa: E402

RAW = json.loads((ROOT / "release" / "facsimile" / "palette.json").read_text())


def write(doc, d):
    p = Path(d) / "palette.json"
    p.write_text(json.dumps(doc))
    return p


class PaletteFile(unittest.TestCase):
    def test_loads_and_matches_the_author_decisions(self):
        pal = fp.load_palette()
        # page set: red for the full page; the two halves get a smaller sliver (decisions.md, Look, 2026-11-29)
        self.assertEqual(pal["page"]["frame"], (214, 52, 40))
        self.assertEqual(len(pal["page"]["subset"]["slivers"]), 2)
        # card set: one shared colour around the set plus a smaller sliver per card
        self.assertEqual(len(set(pal["card"]["subset"]["slivers"])), len(fp.DOMAINS))
        for which in ("page", "card"):
            sub = pal[which]["subset"]
            self.assertLess(sub["sliver_offset"], sub["offset"])

    def test_module_constants_follow_the_palette(self):
        pal = fp.load_palette()
        self.assertEqual(fp.RED, pal["page"]["frame"])
        self.assertEqual(fp.CYAN, pal["card"]["frame"])
        self.assertEqual(fp.CARD_BG, pal["card"]["background"])
        self.assertEqual(fp.HALF_SLIVERS, pal["page"]["subset"]["slivers"][:2])
        self.assertEqual(fp.CARD_SLIVERS, pal["card"]["subset"]["slivers"][:len(fp.DOMAINS)])

    def test_defaults_are_among_the_open_options_and_nothing_else_is_marked(self):
        opts = RAW["card_set"]["options"]
        self.assertIn(RAW["card_set"]["background"], [o["rgb"] for o in opts["background"]])
        self.assertIn(RAW["card_set"]["frame"], [o["rgb"] for o in opts["frame"]])
        for axis in ("background", "frame"):
            self.assertGreaterEqual(len(opts[axis]), 2, "an open choice needs alternatives to show")
            for o in opts[axis]:
                self.assertEqual(set(o), {"label", "rgb"}, "an option carries no chosen/preferred flag")

    def test_refuses_malformed_palettes(self):
        def broken(mut):
            doc = copy.deepcopy(RAW)
            mut(doc)
            with tempfile.TemporaryDirectory() as d, self.assertRaises(fp.Refused):
                fp.load_palette(write(doc, d))

        broken(lambda d: d.update(schema="other"))
        broken(lambda d: d["page_set"].update(frame=[256, 0, 0]))
        broken(lambda d: d["page_set"].update(frame=[1, 2]))
        broken(lambda d: d["page_set"].update(frame=[True, 0, 0]))
        broken(lambda d: d["page_set"].update(offset=0))
        broken(lambda d: d["page_set"]["subset"].update(sliver_rule="random"))
        broken(lambda d: d["page_set"]["subset"].update(slivers=[]))
        broken(lambda d: d["page_set"]["subset"].update(sliver_offset=22))   # must sit inside the shared colour
        broken(lambda d: d["card_set"]["subset"].update(slivers=d["card_set"]["subset"]["slivers"][:3]))
        broken(lambda d: d["card_set"]["options"]["background"].pop(0))     # default must be among the options
        broken(lambda d: d["card_set"]["options"]["frame"].append({"label": "cyan", "rgb": [1, 2, 3]}))
        broken(lambda d: d["card_set"]["options"]["frame"].append({"label": " ", "rgb": [1, 2, 3]}))
        broken(lambda d: d.pop("card_set"))
        with tempfile.TemporaryDirectory() as d, self.assertRaises(fp.Refused):
            p = Path(d) / "palette.json"
            p.write_text("{not json")
            fp.load_palette(p)


class Rules(unittest.TestCase):
    def setUp(self):
        self.pal = fp.load_palette()

    def test_sliver_by_position_cycles(self):
        sub = {"slivers": [(1, 1, 1), (2, 2, 2), (3, 3, 3)]}
        self.assertEqual([fp.sliver_for(sub, n) for n in range(1, 8)],
                         [(1, 1, 1), (2, 2, 2), (3, 3, 3), (1, 1, 1), (2, 2, 2), (3, 3, 3), (1, 1, 1)])
        for bad in (0, -1, None):
            with self.assertRaises(ValueError):
                fp.sliver_for(sub, bad)

    def test_full_page_has_the_shared_colour_only(self):
        s = fp.frame_spec(self.pal, "page")
        self.assertEqual(s, {"colour": (214, 52, 40), "offset": 14, "sliver": None, "sliver_offset": None})

    def test_halves_are_subsets_of_the_page_set(self):
        top, bottom = fp.frame_spec(self.pal, "page", 1), fp.frame_spec(self.pal, "page", 2)
        for s in (top, bottom):
            self.assertEqual(s["colour"], self.pal["page"]["frame"])          # the red stays around them
            self.assertGreater(s["offset"], self.pal["page"]["offset"])      # the red reads beyond the sliver
            self.assertLess(s["sliver_offset"], s["offset"])                  # the sliver is smaller
        self.assertNotEqual(top["sliver"], bottom["sliver"])

    def test_cards_share_one_colour_and_differ_by_sliver(self):
        specs = [fp.frame_spec(self.pal, "card", n) for n in range(1, len(fp.DOMAINS) + 1)]
        self.assertEqual({s["colour"] for s in specs}, {self.pal["card"]["frame"]})
        self.assertEqual(len({s["sliver"] for s in specs}), len(specs))
        with self.assertRaises(ValueError):
            fp.frame_spec(self.pal, "card")

    def test_drawn_colours_land_where_the_rule_says(self):
        fg = Image.new("RGB", (100, 100), (0, 0, 0))
        spec = {"colour": (10, 200, 30), "offset": 22, "sliver": (250, 5, 5), "sliver_offset": 8}
        im = fp.framed_by(Image.new("RGB", (300, 300), (255, 255, 255)), fg, spec)
        # fg at (100,100)-(199,199); sliver band x 200..208, shared colour band x 209..222
        self.assertEqual(im.getpixel((150, 150)), (0, 0, 0))
        self.assertEqual(im.getpixel((204, 150)), (250, 5, 5))
        self.assertEqual(im.getpixel((215, 150)), (10, 200, 30))
        self.assertEqual(im.getpixel((230, 150)), (255, 255, 255))
        plain = fp.framed_by(Image.new("RGB", (300, 300), (255, 255, 255)), fg, fp.frame_spec(self.pal, "page"))
        self.assertEqual(plain.getpixel((205, 150)), (214, 52, 40))

    def test_card_slide_takes_background_and_colour_overrides(self):
        rows = [("domain", "object"), ("id", "vf-0001")]
        a = fp.card_slide(rows, 1, self.pal)
        b = fp.card_slide(rows, 1, self.pal, background=(96, 96, 96), colour=(240, 240, 240))
        self.assertEqual(a.getpixel((2, 2)), self.pal["card"]["background"])
        self.assertEqual(b.getpixel((2, 2)), (96, 96, 96))
        self.assertNotEqual(a.tobytes(), b.tobytes())

    def test_a_changed_palette_changes_the_slides(self):
        doc = copy.deepcopy(RAW)
        doc["page_set"]["frame"] = [0, 0, 255]
        with tempfile.TemporaryDirectory() as d:
            pal = fp.load_palette(write(doc, d))
        img = Image.new("RGB", (400, 600), (255, 255, 255))
        s = fp.page_slides(img, None, pal)[0]
        x = (fp.W - 400) // 2 + 400 + 5
        self.assertEqual(s.getpixel((x, fp.H // 2)), (0, 0, 255))


class OptionSamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "a"
        cls.inp = fp.Inputs(ROOT)
        cls.m = po.build(cls.inp, "diary1", cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_default_first_then_every_alternative_once(self):
        opts = self.m["options"]
        self.assertTrue(opts[0]["default"])
        self.assertEqual(opts[0]["background"], list(self.inp.palette["card"]["background"]))
        self.assertEqual(opts[0]["frame"], list(self.inp.palette["card"]["frame"]))
        self.assertEqual(sum(o["default"] for o in opts), 1)
        self.assertIsNone(self.m["chosen"])
        alts = RAW["card_set"]["options"]
        n = sum(1 for o in alts["background"] if o["rgb"] != RAW["card_set"]["background"]) + \
            sum(1 for o in alts["frame"] if o["rgb"] != RAW["card_set"]["frame"])
        self.assertEqual(len(opts), 1 + n)
        for o in opts[1:]:
            other = "frame" if o["axis"] == "background" else "background"
            self.assertEqual(o[other], RAW["card_set"][other], "one axis varies at a time, beside the default")

    def test_files_labelled_and_full_size(self):
        files = self.m["files"]
        self.assertIn("index.html", files)
        self.assertIn("sheet.jpg", files)
        jpgs = [k for k in files if k.endswith(".jpg") and k != "sheet.jpg"]
        self.assertEqual(len(jpgs), len(self.m["options"]) * len(fp.DOMAINS))
        for k in jpgs:
            with Image.open(self.out / k) as im:
                self.assertEqual(im.size, (fp.W, fp.H))
        page = (self.out / "index.html").read_text()
        for o in RAW["card_set"]["options"]["background"] + RAW["card_set"]["options"]["frame"]:
            self.assertIn(o["label"], page)
        self.assertNotIn("chosen", page.replace("none is chosen", ""))

    def test_default_samples_equal_the_card_slides(self):
        # the post carries no card slides since #253; the samples equal treatment 9's card slides
        inp = fp.Inputs(ROOT)
        scan = inp.scan_path("diary1")
        with Image.open(scan) as im:
            img = im.convert("RGB")
        card = fp.build_card(inp, "diary1", po.DATE, scan.read_bytes(), img)
        with tempfile.TemporaryDirectory() as d:
            for i, slide in enumerate(fp.card_slides(card, inp.palette)):
                p = Path(d) / f"{i}.jpg"
                fp.save_jpeg(slide, p)
                self.assertEqual(p.read_bytes(), (self.out / f"default/default/vf-0001_card-{i + 1}.jpg").read_bytes())

    def test_deterministic(self):
        with tempfile.TemporaryDirectory() as d:
            m2 = po.build(fp.Inputs(ROOT), "diary1", Path(d))
        self.assertEqual(self.m["files"], m2["files"])

    def test_manifest_covers_every_card_input(self):
        inputs = self.m["inputs"]
        for path in ("release/facsimile/set-C.json", "studio/data/review.json",
                     "release/facsimile/weather-cache.json", "source/prosody/diary1.json",
                     "tools/fonts/DejaVuSansMono.ttf"):
            self.assertIn(path, inputs)

    def test_refuses_output_inside_the_repository(self):
        self.assertEqual(po.main(["diary1", "--out", str(ROOT / "release" / "posts" / "x")]), 64)
        self.assertEqual(po.main(["nosuchpage", "--out", str(Path(self.tmp.name) / "b")]), 64)


if __name__ == "__main__":
    unittest.main()
