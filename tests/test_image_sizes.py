"""Size tier (JHW #274): narrower copies of each p/ scan for slow phones.

The verifier in tools/check.py is stdlib only, so most of these tests build
tiny JPEG headers by hand (a start-of-frame marker is all jpeg_size reads) and
run without Pillow. The tests that make real copies with tools/image_tiers.py
skip when Pillow / numpy / scipy are absent.
"""
import hashlib
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check as checkmod  # noqa: E402

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    from PIL import Image
    import image_tiers as tiers
    HAVE_STACK = True
except ImportError:
    HAVE_STACK = False


def jpeg_header(w: int, h: int, salt: bytes = b"") -> bytes:
    """SOI, a comment (salt, so hashes differ), SOF0 with the size, EOI."""
    com = b"\xff\xfe" + (2 + len(salt)).to_bytes(2, "big") + salt
    sof = b"\xff\xc0\x00\x11\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big") + b"\x03" + b"\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    return b"\xff\xd8" + com + sof + b"\xff\xd9"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class SizesVerifyTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for d in ("p", "p480", "p800"):
            (self.root / "site" / "img" / d).mkdir(parents=True)
        (self.root / "site" / "data").mkdir(parents=True)
        # diaryA is wide enough for both widths; diaryB (640 px) only for 480.
        self.pages = {"diaryA": (1000, 1600), "diaryB": (640, 1000)}
        (self.root / "site/data/j.json").write_text(json.dumps({"pages": [{"id": k, "iw": w, "ih": h} for k, (w, h) in self.pages.items()]}))
        self.manifest = {"version": 1, "widths": [480, 800], "pages": {}}
        for pid, (mw, mh) in self.pages.items():
            master = self.root / f"site/img/p/{pid}.jpg"
            master.write_bytes(jpeg_header(mw, mh, pid.encode()))
            entry = {"master": f"site/img/p/{pid}.jpg", "master_sha256": sha(master), "width": mw, "height": mh, "sizes": {}}
            for w in (480, 800):
                if w >= mw:
                    continue
                h = round(mh * w / mw)
                f = self.root / f"site/img/p{w}/{pid}.jpg"
                f.write_bytes(jpeg_header(w, h, f"{pid}{w}".encode()))
                entry["sizes"][str(w)] = {"file": f"site/img/p{w}/{pid}.jpg", "sha256": sha(f), "width": w, "height": h}
            self.manifest["pages"][pid] = entry
        self.write()

    def tearDown(self):
        self._tmp.cleanup()

    def write(self):
        (self.root / "images-sizes.json").write_text(json.dumps(self.manifest))

    def problems(self):
        return checkmod.verify_sizes_manifest(self.root)

    def test_consistent_manifest_passes(self):
        self.assertEqual(self.problems(), [])

    def test_absent_manifest_is_not_a_problem(self):
        (self.root / "images-sizes.json").unlink()
        self.assertEqual(self.problems(), [])

    def test_unreadable_manifest_fails(self):
        (self.root / "images-sizes.json").write_text("{")
        self.assertTrue(self.problems()[0].startswith("SIZES-MANIFEST unreadable"))

    def test_page_missing_from_manifest_fails(self):
        del self.manifest["pages"]["diaryB"]
        self.write()
        self.assertIn("images-sizes[diaryB] missing", self.problems())

    def test_missing_width_fails(self):
        del self.manifest["pages"]["diaryA"]["sizes"]["800"]
        self.write()
        self.assertTrue(any("widths ['480'] are not ['480', '800']" in p for p in self.problems()))

    def test_width_not_narrower_than_master_is_refused(self):
        # A copy as wide as (or wider than) the master would be an enlargement.
        f = self.root / "site/img/p800/diaryB.jpg"
        f.write_bytes(jpeg_header(800, 1250, b"big"))
        self.manifest["pages"]["diaryB"]["sizes"]["800"] = {"file": "site/img/p800/diaryB.jpg", "sha256": sha(f), "width": 800, "height": 1250}
        self.write()
        ps = self.problems()
        self.assertTrue(any("not narrower than the master" in p for p in ps), ps)

    def test_hash_mismatch_fails(self):
        self.manifest["pages"]["diaryA"]["sizes"]["480"]["sha256"] = "0" * 64
        self.write()
        self.assertTrue(any("480px hash mismatch" in p for p in self.problems()))

    def test_master_changed_fails(self):
        (self.root / "site/img/p/diaryA.jpg").write_bytes(jpeg_header(1000, 1600, b"changed"))
        self.assertTrue(any("master hash mismatch" in p for p in self.problems()))

    def test_wrong_size_and_aspect_fail(self):
        f = self.root / "site/img/p480/diaryA.jpg"
        f.write_bytes(jpeg_header(480, 700, b"squashed"))
        self.manifest["pages"]["diaryA"]["sizes"]["480"]["sha256"] = sha(f)
        self.write()
        ps = self.problems()
        self.assertTrue(any("480x700, recorded 480x768" in p for p in ps), ps)
        self.assertTrue(any("breaks the master's aspect" in p for p in ps), ps)

    def test_file_in_the_wrong_place_fails(self):
        self.manifest["pages"]["diaryA"]["sizes"]["480"]["file"] = "site/img/p/diaryA.jpg"
        self.write()
        self.assertTrue(any("not site/img/p480/diaryA.jpg" in p for p in self.problems()))

    def test_missing_file_fails(self):
        (self.root / "site/img/p480/diaryA.jpg").unlink()
        self.assertTrue(any("480px missing" in p for p in self.problems()))

    def test_widths_list_must_match(self):
        self.manifest["widths"] = [480]
        self.write()
        self.assertTrue(any("widths [480] are not [480, 800]" in p for p in self.problems()))


class SizesAgreeTest(unittest.TestCase):
    """The tool, the checker and the reader hold one list of widths and one rule."""

    def test_reader_widths_match_checker(self):
        html = (ROOT / "site/index.html").read_text()
        m = re.search(r"const SIZE_W = \[([^\]]*)\]", html)
        self.assertIsNotNone(m, "site/index.html declares SIZE_W")
        self.assertEqual(tuple(int(x) for x in m.group(1).split(",")), checkmod.SIZE_WIDTHS)

    @unittest.skipUnless(HAVE_STACK, "Pillow/numpy/scipy required")
    def test_tool_widths_match_checker(self):
        self.assertEqual(tiers.SIZE_WIDTHS, checkmod.SIZE_WIDTHS)

    def test_repository_size_tier_verifies(self):
        self.assertTrue((ROOT / "images-sizes.json").is_file())
        self.assertEqual(checkmod.verify_sizes_manifest(ROOT), [])

    def test_every_size_is_referenced(self):
        refs = checkmod.site_references()
        data = json.loads((ROOT / "site/data/j.json").read_text())
        for page in data["pages"]:
            for w in checkmod.SIZE_WIDTHS:
                self.assertEqual(f"site/img/p{w}/{page['id']}.jpg" in refs, w < page["iw"], (page["id"], w))


@unittest.skipUnless(HAVE_STACK, "Pillow/numpy/scipy required")
class SizeImageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.master = Path(self._tmp.name) / "m.jpg"
        Image.new("RGB", (1000, 1601), (240, 236, 226)).save(self.master, format="JPEG", quality=78)

    def tearDown(self):
        self._tmp.cleanup()

    def test_keeps_aspect_and_width(self):
        out = tiers.size_image(self.master, 480)
        self.assertEqual(out.size, (480, round(1601 * 480 / 1000)))

    def test_refuses_enlargement(self):
        with self.assertRaises(ValueError):
            tiers.size_image(self.master, 1000)
        with self.assertRaises(ValueError):
            tiers.size_image(self.master, 1200)

    def test_deterministic(self):
        a, b = Path(self._tmp.name) / "a.jpg", Path(self._tmp.name) / "b.jpg"
        for p in (a, b):
            tiers.size_image(self.master, 800).save(p, format="JPEG", quality=tiers.SIZE_JPEG_QUALITY, subsampling=2, optimize=True)
        self.assertEqual(a.read_bytes(), b.read_bytes())


if __name__ == "__main__":
    unittest.main()
