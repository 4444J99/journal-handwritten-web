"""Photo witness as a second slide: option samples (journal-handwritten-web #451; Left open 23).

The photos are synthetic, made in the test; no real photo is in the repository.
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_gate as fg  # noqa: E402
import facsimile_post as fp  # noqa: E402
import witness_slide_options as ws  # noqa: E402

PAGE = "diary1"
DATE = "2026-12-02"
METADATA_MARKERS = {0xE1, 0xE2, 0xED}   # APP1 Exif/XMP (GPS lives in Exif), APP2 ICC, APP13 IPTC


def segments(data: bytes) -> list[int]:
    """The JPEG's marker bytes up to the start of scan."""
    out, i = [], 2
    while i < len(data) and data[i] == 0xFF:
        m = data[i + 1]
        out.append(m)
        if m == 0xDA:
            break
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return out


def synthetic_photo(path: Path, size=(3000, 2000), orientation=6) -> None:
    """A large photo with Exif (device, GPS IFD pointer, orientation), XMP and an ICC profile."""
    img = Image.new("RGB", size, (200, 180, 160))
    for x in range(0, size[0], 50):
        img.paste((40, 40, 40), (x, 0, x + 5, size[1]))
    ex = Image.Exif()
    ex[0x0110] = "TestPhone"
    ex[0x0112] = orientation
    ex.get_ifd(0x8825)[2] = (40.0, 44.0, 0.0)   # GPSLatitude
    xmp = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"></x:xmpmeta>'
    img.save(path, "JPEG", exif=ex.tobytes(), icc_profile=b"\0" * 300, xmp=xmp)


class WitnessSlideOptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name)
        cls.big = t / "big.jpg"
        synthetic_photo(cls.big)
        cls.small = t / "small.png"
        Image.new("RGB", (500, 700), (90, 90, 90)).save(cls.small)
        cls.register = t / "witnesses.json"
        cls.register.write_text(json.dumps({"format": "versforms-witnesses", "formatVersion": 1, "witnesses": [
            {"id": "wit-test-photo", "kind": "photo", "captured": {"value": None, "precision": "unknown", "source": None},
             "device": None, "place": None, "link": {"pieceId": "p001", "versionId": None, "relation": "shows"},
             "status": "pending_review", "region": {"x": 0.1, "y": 0.2, "w": 0.5, "h": 0.6}},
            {"id": "wit-other-piece", "kind": "photo", "captured": {"value": None, "precision": "unknown", "source": None},
             "device": None, "place": None, "link": {"pieceId": "p999", "versionId": None, "relation": "shows"},
             "status": "pending_review"}]}))
        cls.out = t / "out"
        with redirect_stdout(io.StringIO()):
            cls.m = ws.build(PAGE, [cls.big, cls.small], cls.out, ["wit-test-photo", "wit-test-photo"], DATE,
                             cls.register)
        cls.plain = t / "plain"
        with redirect_stdout(io.StringIO()):
            cls.m_plain = ws.build(PAGE, [cls.small], cls.plain, None, DATE)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def slides(self, m=None, out=None):
        m, out = m or self.m, out or self.out
        return [(o, out / s["file"]) for o in m["options"] for s in o["slides"]]

    def test_option_keys(self):
        keys = [o["key"] for o in self.m["options"]]
        self.assertEqual(keys, ["00"] + [f"p{n}-{order}-{fit}" for n in (1, 2) for fit in ("whole", "region")
                                         for order in ("after", "before")])
        self.assertEqual([o["key"] for o in self.m_plain["options"]], ["00", "p1-after-whole", "p1-before-whole"])
        self.assertEqual(self.m_plain["unavailable"], [{"photo": 1, "fit": "region",
                                                        "why": "no --witness given for this photo"}])

    def test_every_slide_is_1080_by_1350(self):
        for _, p in self.slides() + self.slides(self.m_plain, self.plain):
            with Image.open(p) as im:
                self.assertEqual(im.size, (1080, 1350), p)
            self.assertEqual(fg._jpeg_size(p.read_bytes()), (1080, 1350))

    def test_never_above_true_size(self):
        for o in self.m["options"]:
            for s in o["slides"]:
                g = s["geometry"]
                self.assertLessEqual(g["drawn"][0], g["source"][0])
                self.assertLessEqual(g["drawn"][1], g["source"][1])
                self.assertLessEqual(g["source"][0], g["scan"][0])
                self.assertLessEqual(g["source"][1], g["scan"][1])
            self.assertTrue(o["limits"]["scale"]["ok"], o["limits"]["scale"])
        # The small photo fits inside the margins, so it is shown at exactly its true size.
        small = next(o for o in self.m["options"] if o["key"] == "p2-after-whole")["parameters"]
        self.assertEqual(small["photo_shown_px"], [500, 700])
        self.assertEqual(small["photo_captured_px"], [500, 700])

    def test_exif_orientation_and_region(self):
        p = next(o for o in self.m["options"] if o["key"] == "p1-after-whole")["parameters"]
        self.assertEqual(p["photo_captured_px"], [3000, 2000])
        self.assertEqual(p["photo_upright_px"], [2000, 3000])
        r = next(o for o in self.m["options"] if o["key"] == "p1-before-region")["parameters"]
        self.assertEqual(r["photo_source_px"], [1000, 1800])
        self.assertEqual(r["photo_slide"], 1)
        self.assertEqual(r["witness"], "wit-test-photo")

    def test_written_photo_carries_no_metadata(self):
        for _, p in self.slides():
            data = p.read_bytes()
            self.assertFalse(METADATA_MARKERS & set(segments(data)), p)
            self.assertNotIn(b"TestPhone", data)
            self.assertNotIn(b"xmpmeta", data)
        for o in self.m["options"]:
            self.assertTrue(o["limits"]["metadata"]["ok"], o["limits"]["metadata"])

    def test_option_0_is_post_slide_byte_for_byte(self):
        with Image.open(fp.Inputs().scan_path(PAGE)) as im:
            img = im.convert("RGB")
        ref = Path(self.tmp.name) / "ref.jpg"
        fp.save_jpeg(fp.post_slide(img), ref)
        self.assertEqual((self.out / "00" / "slide-1.jpg").read_bytes(), ref.read_bytes())
        self.assertEqual((self.plain / "00" / "slide-1.jpg").read_bytes(), ref.read_bytes())

    def test_page_slide_unchanged_in_two_slide_options(self):
        page = (self.out / "00" / "slide-1.jpg").read_bytes()
        self.assertEqual((self.out / "p1-after-whole" / "slide-1.jpg").read_bytes(), page)
        self.assertEqual((self.out / "p1-before-whole" / "slide-2.jpg").read_bytes(), page)

    def test_alt_lines_and_limits(self):
        for o in self.m["options"]:
            self.assertEqual(len(o["alt"]), len(o["slides"]))
            for a in o["alt"]:
                self.assertLessEqual(len(a.split(": ", 1)[1]), 100)
            self.assertTrue(all(v["ok"] for v in o["limits"].values()), o["key"])
            self.assertEqual(set(o["limits"]), set(fg.LIMIT_NAMES))
        page_alt = fp.page_texts(fp.Inputs(), PAGE, DATE)["alt.txt"].strip()
        self.assertEqual(self.m["options"][0]["alt"], [page_alt])
        before = next(o for o in self.m["options"] if o["key"] == "p1-before-whole")
        self.assertTrue(before["alt"][0].startswith("Slide 1: Photo of"))
        self.assertEqual(before["alt"][1], page_alt.replace("Slide 1", "Slide 2"))

    def test_nothing_chosen(self):
        for m, out in ((self.m, self.out), (self.m_plain, self.plain)):
            self.assertIsNone(m["chosen"])
            self.assertIsNone(m["recommended"])
            self.assertTrue(all(o["chosen"] is False for o in m["options"]))
            sheet = (out / "index.html").read_text().lower()
            for word in ("recommend", "selected", "checked", "preferred", "best", "chosen:"):
                self.assertNotIn(word, sheet)
            self.assertIn("none is chosen", sheet)
            self.assertIn("as captured", sheet)
            self.assertIn("as shown", sheet)

    def test_no_photo_path_in_outputs(self):
        for p in self.out.rglob("*"):
            if p.suffix in (".html", ".json"):
                body = p.read_text()
                self.assertNotIn(self.tmp.name, body)
                self.assertNotIn("big.jpg", body)

    def test_refusals_exit_64(self):
        cases = [
            ["--page", PAGE, "--out", str(Path(self.tmp.name) / "x")],                      # no --photo
            ["--page", PAGE, "--photo", str(self.small)],                                    # no --out
        ]
        for sub in ("site", "studio", "studio-cf", "playground", "release/posts", "docs"):
            cases.append(["--page", PAGE, "--photo", str(self.small), "--out", str(ROOT / sub / "witness-options")])
        cases += [
            ["--page", PAGE, "--photo", str(self.small), "--out", str(Path(self.tmp.name) / "y"),
             "--witness", "wit-other-piece", "--register", str(self.register)],         # not on this page
            ["--page", PAGE, "--photo", str(ROOT / "site" / "img" / "p" / f"{PAGE}.jpg"),
             "--out", str(Path(self.tmp.name) / "z")],                                  # photo inside the repo
        ]
        for argv in cases:
            err = io.StringIO()
            with redirect_stderr(err), redirect_stdout(io.StringIO()):
                self.assertEqual(ws.main(argv), 64, argv)
        for sub in ("site", "studio", "studio-cf", "playground", "release/posts", "docs"):
            self.assertFalse((ROOT / sub / "witness-options").exists())

    def test_usage_line(self):
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(ws.main(["--page", PAGE]), 64)
        self.assertTrue(err.getvalue().startswith("usage: "))

    def test_committed_register_gives_no_region(self):
        for r in ws.load_register(ws.REGISTER):
            self.assertNotIn("region", r)

    def test_photo_inside_out_is_refused_and_preexisting_files_are_excluded_from_manifest(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "opts"
            sub = out / "nested"
            sub.mkdir(parents=True)
            inside_photo = sub / "private.jpg"
            synthetic_photo(inside_photo)
            with self.assertRaises(ws.Refused):
                ws.build(PAGE, [inside_photo], out, None, DATE)
            self.assertFalse((out / "index.html").exists())
            self.assertFalse((out / "manifest.json").exists())
            err = io.StringIO()
            with redirect_stderr(err), redirect_stdout(io.StringIO()):
                self.assertEqual(ws.main(["--page", PAGE, "--photo", str(inside_photo), "--out", str(out), "--date", DATE]), 64)

            unrelated = out / "unrelated.txt"
            unrelated.write_text("keep out of manifest\n")
            with redirect_stdout(io.StringIO()):
                m = ws.build(PAGE, [self.small], out, None, DATE)
            self.assertNotIn("unrelated.txt", m["files"])
            self.assertNotIn("nested/private.jpg", m["files"])
            self.assertEqual(set(m["files"]), {"index.html", "00/slide-1.jpg", "p1-after-whole/slide-1.jpg",
                                                "p1-after-whole/slide-2.jpg", "p1-before-whole/slide-1.jpg",
                                                "p1-before-whole/slide-2.jpg"})


if __name__ == "__main__":
    unittest.main()
