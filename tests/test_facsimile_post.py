"""Facsimile post package and the lighter four-check gate (journal-handwritten-web #207)."""
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_gate as gate  # noqa: E402
import facsimile_post as fp  # noqa: E402


def tree(d):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(d).iterdir())}


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = ROOT / "exports" / "studio-db-delta-2026-11-14"
        cls.inp = fp.Inputs(ROOT, cls.db)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.a = Path(cls.tmp.name) / "a"
        cls.b = Path(cls.tmp.name) / "b"
        cls.res = fp.build(cls.inp, "diary1", "2026-11-30", cls.a)
        fp.build(fp.Inputs(ROOT, cls.db), "diary1", "2026-11-30", cls.b)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_deterministic_bytes(self):
        self.assertEqual(tree(self.a), tree(self.b))

    def test_files(self):
        names = set(tree(self.a))
        self.assertTrue({"caption.txt", "alt.txt", "tags.txt", "card.json", "gate.txt", "manifest.json"} <= names)
        self.assertEqual(sorted(n for n in names if n.endswith(".jpg")), [f"vf-0001_{i:02d}.jpg" for i in range(1, 8)])
        for n in names:
            if n.endswith(".jpg"):
                with Image.open(self.a / n) as im:
                    self.assertEqual(im.size, (1080, 1080))

    def test_card_measurements_match_the_record(self):
        card = json.loads((self.a / "card.json").read_text())
        # #207's record for diary1: 6 stanzas, 22 lines, 90 words, 357 characters, related vf-0121
        self.assertEqual(card["text"]["stanzas"], "6")
        self.assertEqual(card["text"]["lines"], "22")
        self.assertEqual(card["text"]["words"], "90")
        self.assertEqual(card["text"]["characters"], "357")
        self.assertEqual(card["text"]["related"], "vf-0121")
        self.assertEqual(card["object"]["frame.page"], "1390 x 1959 px")
        self.assertEqual(card["time"]["entered"], "2026-11-30")

    def test_numbering_is_notebook_order(self):
        self.assertEqual(self.inp.vf("diary1"), "vf-0001")
        self.assertEqual(self.inp.vf("diary62a"), "vf-0121")

    def test_gate_passes_and_report_has_four_lines(self):
        lines = (self.a / "gate.txt").read_text().splitlines()
        self.assertEqual(len(lines), 4)
        self.assertTrue(all("PASS" in l for l in lines), lines)

    def test_no_poem_text_in_caption_or_alt(self):
        texts = (self.a / "caption.txt").read_text() + (self.a / "alt.txt").read_text()
        for l in self.inp.canon["lines"]:
            if l["pageId"] == "diary1" and len(l["originalText"].split()) > 1:
                self.assertNotIn(l["originalText"], texts)

    def test_caption_is_card_then_tags(self):
        cap = (self.a / "caption.txt").read_text()
        self.assertTrue(cap.startswith("domain  object\nid  vf-0001\n"))
        self.assertTrue(cap.rstrip().endswith("#manuscript #handwriting #poetry #archive"))
        self.assertNotIn("#versforms", cap)

    def test_without_export_exposure_fails(self):
        with tempfile.TemporaryDirectory() as d:
            res = fp.build(fp.Inputs(ROOT), "diary1", "2026-11-30", Path(d))
            self.assertFalse(res["gate"]["exposure"][0])

    def test_tampered_caption_fails(self):
        with tempfile.TemporaryDirectory() as d:
            fp.build(self.inp, "diary1", "2026-11-30", Path(d))
            cap = (Path(d) / "caption.txt").read_text()
            (Path(d) / "caption.txt").write_text(cap.replace("unlocated", "located"))
            ok, _ = gate.check_caption((Path(d) / "caption.txt").read_text(), fp.caption_from_files(Path(d)),
                                       {"time": {"written": "2014/2015 est.", "written.basis": "null"}}, [])
            self.assertFalse(ok)

    def test_rebuild_removes_stale_slides(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "vf-0001_09.jpg").write_bytes(b"stale")
            fp.build(self.inp, "diary1", "2026-11-30", Path(d))
            self.assertFalse((Path(d) / "vf-0001_09.jpg").exists())

    def test_backdrop_never_enlarged(self):
        small = Image.new("RGB", (300, 400), "white")
        self.assertEqual(fp.backdrop(small).size, (1080, 1080))

    def test_page_never_enlarged(self):
        small = Image.new("RGB", (300, 400), "white")
        self.assertEqual(fp.contain_no_enlarge(small, (900, 900)).size, (300, 400))
        big = Image.new("RGB", (1135, 1600), "white")
        out = fp.contain_no_enlarge(big, (900, 900))
        self.assertLessEqual(out.width, 900)
        self.assertEqual(out.height, 900)

    def test_manifest_has_no_absolute_paths(self):
        m = (self.a / "manifest.json").read_text()
        self.assertNotIn(str(ROOT), m)
        self.assertIn('"pillow"', m)


class Gate(unittest.TestCase):
    def jpeg(self, **kw):
        b = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(b, "JPEG", **kw)
        return b.getvalue()

    def test_metadata_clean_jpeg(self):
        self.assertEqual(gate.jpeg_metadata_segments(self.jpeg()), [])

    def test_metadata_exif_found(self):
        exif = Image.Exif()
        exif[0x010F] = "maker"
        self.assertIn("APP1 (Exif/XMP)", gate.jpeg_metadata_segments(self.jpeg(exif=exif.tobytes())))

    def test_metadata_comment_and_icc_found(self):
        segs = gate.jpeg_metadata_segments(self.jpeg(comment=b"hello", icc_profile=b"\0" * 16))
        self.assertIn("COM (comment)", segs)
        self.assertIn("APP2 (ICC profile)", segs)

    def test_metadata_check_fails_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.jpg"
            p.write_bytes(self.jpeg(comment=b"x"))
            ok, why = gate.check_metadata([p])
            self.assertFalse(ok)
            self.assertIn("COM", why)

    def test_people_flagged_page_fails_unless_public(self):
        self.assertFalse(gate.check_people("diary19", {"diary19"}, {})[0])
        self.assertFalse(gate.check_people("diary19", {"diary19"}, {"vis-diary19": {"choice": "later"}})[0])
        self.assertTrue(gate.check_people("diary19", {"diary19"}, {"vis-diary19": {"choice": "public"}})[0])
        self.assertFalse(gate.check_people("diary2", set(), {"vis-diary2": {"choice": "private"}})[0])
        self.assertTrue(gate.check_people("diary2", set(), {})[0])

    def test_exposure(self):
        page = {"reader": {"sp": {"s": "right", "cb": [1, 2, 3, 4]}}}
        self.assertTrue(gate.check_exposure(page, [], {"p001": "series", "p002": "unsorted"})[0])
        self.assertFalse(gate.check_exposure({"reader": {"sp": {"s": "whole spread", "cb": None}}}, [], {})[0])
        self.assertFalse(gate.check_exposure(page, ["diary9"], {})[0])
        self.assertFalse(gate.check_exposure(page, [], {"p001": "archive"})[0])
        self.assertFalse(gate.check_exposure(page, [], {"p001": "unknown"})[0])

    def test_caption(self):
        card = {"time": {"written": "2014/2015 est.", "written.basis": "null"}}
        tags = ["#a", "#b"]
        self.assertTrue(gate.check_caption("x", "x", card, tags)[0])
        self.assertFalse(gate.check_caption("x", "y", card, tags)[0])
        self.assertFalse(gate.check_caption("x", "x", {"time": {"written": "2014-05-01", "written.basis": "null"}}, tags)[0])
        self.assertFalse(gate.check_caption("x", "x", {"time": {"written": "2014/2015 est."}}, tags)[0])
        self.assertFalse(gate.check_caption("x", "x", card, ["#a"] * 6)[0])
        self.assertFalse(gate.check_caption("x", "x", card, ["#versforms"])[0])
        self.assertFalse(gate.check_caption("see https://e.x", "see https://e.x", card, tags)[0])
        self.assertFalse(gate.check_caption("x" * 2201, "x" * 2201, card, tags)[0])

    def test_report_lines(self):
        r = {n: (True, "ok") for n in gate.NAMES}
        r["people"] = (False, "flagged")
        lines = gate.report_lines(r)
        self.assertEqual(len(lines), 4)
        self.assertIn("FAIL", lines[1])
        self.assertFalse(gate.passed(r))


class Queue(unittest.TestCase):
    def test_queue_skips_flagged_and_posted_and_paces(self):
        inp = fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14")
        with tempfile.TemporaryDirectory() as d:
            res = fp.queue(inp, "2026-12-01", 2, 5, Path(d))
            pages = [s["page"] for s in res["slots"]]
            self.assertEqual(pages[0], "diary1")
            self.assertTrue(all(p not in inp.flagged for p in pages))
            self.assertEqual([s["day"] for s in res["slots"]][:3], ["2026-12-01", "2026-12-01", "2026-12-02"])
            # a package folder marked POSTED moves the queue on
            (Path(res["slots"][0]["dir"]) / "POSTED").write_text("")
            res2 = fp.queue(inp, "2026-12-02", 2, 2, Path(d))
            self.assertNotIn("diary1", [s["page"] for s in res2["slots"]])


if __name__ == "__main__":
    unittest.main()
