"""tools/scan_tier.py: the content-hashed WebP scan tier of a built site (journal-handwritten-web #29).

Synthetic fixtures only: generated noise images and the invented private repository of
tests/test_post_poem.py. No real scan and no poem text.
Run from anywhere:  python3 -m unittest discover -s tests -v
"""
import hashlib
import json
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
TOOLS = TESTS.parent / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TESTS))
import build_public  # noqa: E402
import scan_tier  # noqa: E402
from PIL import Image  # noqa: E402
from test_post_poem import make_private, ready_db  # noqa: E402

HAVE_WEBP = scan_tier.webp_available()


def _jpeg(path, size=(160, 200), seed=1, quality=95):
    """A noisy greyscale-ish JPEG; at quality 95 its WebP is reliably smaller."""
    rnd = random.Random(seed)
    im = Image.new("RGB", size, (236, 232, 222))
    px = im.load()
    for _ in range(size[0] * size[1] // 6):
        x, y = rnd.randrange(size[0]), rnd.randrange(size[1])
        v = rnd.randrange(20, 120)
        px[x, y] = (v, v, v + 5)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "JPEG", quality=quality)


@unittest.skipUnless(HAVE_WEBP, "Pillow without WebP support")
class ScanTierBuildTests(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp(prefix="scan-tier-"))
        self.addCleanup(shutil.rmtree, self.out, True)
        for rel, seed in (("img/p/pg1.jpg", 1), ("img/i/pg1.jpg", 2), ("img/a/k0.jpg", 3), ("img/s/sp1.jpg", 4)):
            _jpeg(self.out / rel, seed=seed)

    def test_every_scan_gets_a_hashed_webp_and_the_map_names_it(self):
        before = {p: p.read_bytes() for p in self.out.rglob("*.jpg")}
        res = scan_tier.build(self.out)
        self.assertEqual(res["mapped"], 4)
        self.assertEqual(res["skipped"], [])
        self.assertLess(res["webp_bytes"], res["jpg_bytes"])
        doc = json.loads((self.out / "data" / "scans.json").read_text())
        self.assertEqual((doc["format"], doc["version"], doc["type"]), ("jhw-scan-tier", 1, "image/webp"))
        self.assertEqual(sorted(doc["files"]), ["img/a/k0.jpg", "img/i/pg1.jpg", "img/p/pg1.jpg", "img/s/sp1.jpg"])
        for rel, entry in doc["files"].items():
            data = (self.out / entry["src"]).read_bytes()
            self.assertEqual(entry["src"], "img/w/" + hashlib.sha256(data).hexdigest()[:16] + ".webp")
            self.assertEqual(data[:4] + data[8:12], b"RIFFWEBP")
            self.assertEqual(entry["bytes"], len(data))
            self.assertEqual(entry["jpg_bytes"], (self.out / rel).stat().st_size)
            with Image.open(self.out / entry["src"]) as w, Image.open(self.out / rel) as j:
                self.assertEqual(w.size, j.size, "no resize")
        # the JPEGs are the fallback: byte for byte unchanged
        self.assertEqual({p: p.read_bytes() for p in self.out.rglob("*.jpg")}, before)
        self.assertEqual(scan_tier.verify(self.out), [])

    def test_rebuild_is_deterministic_and_leaves_no_orphans(self):
        scan_tier.build(self.out)
        first = json.loads((self.out / "data" / "scans.json").read_text())
        (self.out / "img" / "w" / "0000000000000000.webp").write_bytes(b"RIFF\0\0\0\0WEBPstale")
        scan_tier.build(self.out)
        second = json.loads((self.out / "data" / "scans.json").read_text())
        self.assertEqual(first, second)
        self.assertFalse((self.out / "img" / "w" / "0000000000000000.webp").exists())
        self.assertEqual(scan_tier.verify(self.out), [])

    def test_a_changed_scan_gets_a_new_name(self):
        scan_tier.build(self.out)
        old = json.loads((self.out / "data" / "scans.json").read_text())["files"]["img/p/pg1.jpg"]["src"]
        _jpeg(self.out / "img" / "p" / "pg1.jpg", seed=99)
        scan_tier.build(self.out)
        new = json.loads((self.out / "data" / "scans.json").read_text())["files"]["img/p/pg1.jpg"]["src"]
        self.assertNotEqual(old, new)
        self.assertFalse((self.out / old).exists())

    def test_a_webp_not_smaller_than_its_jpeg_is_not_kept(self):
        with mock.patch.object(scan_tier, "encode", return_value=b"RIFF" + b"\0" * 10_000_000):
            res = scan_tier.build(self.out)
        self.assertEqual(res["mapped"], 0)
        self.assertEqual(len(res["skipped"]), 4)
        self.assertEqual(json.loads((self.out / "data" / "scans.json").read_text())["files"], {})
        self.assertFalse((self.out / "img" / "w").exists())

    def test_an_undecodable_jpeg_is_skipped_not_fatal(self):
        (self.out / "img" / "p" / "broken.jpg").write_bytes(b"not an image")
        res = scan_tier.build(self.out)
        self.assertEqual(res["mapped"], 4)
        self.assertEqual(res["skipped"], ["img/p/broken.jpg"])
        self.assertEqual((self.out / "img" / "p" / "broken.jpg").read_bytes(), b"not an image")
        self.assertNotIn("img/p/broken.jpg", json.loads((self.out / "data" / "scans.json").read_text())["files"])
        self.assertEqual(scan_tier.verify(self.out), [])

    def test_verify_reports_tampering_orphans_and_missing_files(self):
        scan_tier.build(self.out)
        files = json.loads((self.out / "data" / "scans.json").read_text())["files"]
        tampered = self.out / files["img/p/pg1.jpg"]["src"]
        tampered.write_bytes(tampered.read_bytes() + b"x")
        (self.out / files["img/i/pg1.jpg"]["src"]).unlink()
        (self.out / "img" / "w" / "ffffffffffffffff.webp").write_bytes(b"orphan")
        (self.out / "img" / "s" / "sp1.jpg").unlink()
        problems = "\n".join(scan_tier.verify(self.out))
        self.assertIn("name is not the hash of its bytes", problems)
        self.assertIn("img/i/pg1.jpg: img/w/", problems)
        self.assertIn("ffffffffffffffff.webp: not named", problems)
        self.assertIn("img/s/sp1.jpg: the JPEG it replaces is not in the build", problems)

    def test_cli_build_and_verify(self):
        self.assertEqual(scan_tier.main(["build", str(self.out)]), 0)
        self.assertEqual(scan_tier.main(["verify", str(self.out)]), 0)
        (self.out / "data" / "scans.json").unlink()
        self.assertEqual(scan_tier.main(["verify", str(self.out)]), 1)


class ScanTierUnavailableTests(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp(prefix="scan-tier-none-"))
        self.addCleanup(shutil.rmtree, self.out, True)

    def test_build_refuses_without_an_encoder(self):
        with mock.patch.object(scan_tier, "webp_available", return_value=False):
            with self.assertRaises(scan_tier.TierUnavailable):
                scan_tier.build(self.out)

    def test_build_public_auto_writes_the_empty_map(self):
        with mock.patch.object(scan_tier, "webp_available", return_value=False):
            res = build_public.build_scan_tier(self.out, "auto")
        self.assertEqual(res["mapped"], 0)
        self.assertIn("WebP", res["skipped_reason"])
        doc = json.loads((self.out / "data" / "scans.json").read_text())
        self.assertEqual(doc["files"], {})
        self.assertEqual(scan_tier.verify(self.out), [])

    def test_build_public_required_tier_fails_loudly(self):
        with mock.patch.object(scan_tier, "webp_available", return_value=False):
            with self.assertRaises(scan_tier.TierUnavailable):
                build_public.build_scan_tier(self.out, True)

    def test_build_public_disabled_tier_writes_the_empty_map(self):
        res = build_public.build_scan_tier(self.out, False)
        self.assertEqual(res, {"mapped": 0, "files": {}, "skipped_reason": "disabled"})
        self.assertEqual(json.loads((self.out / "data" / "scans.json").read_text())["files"], {})


@unittest.skipUnless(HAVE_WEBP, "Pillow without WebP support")
class BuildPublicScanTierTests(unittest.TestCase):
    """build_public.build() writes the tier into the published output and marks it immutable."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bp-scan-tier-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "private"
        self.out = self.tmp / "out"
        make_private(self.root, extra_public=("p001",))
        ready_db(self.tmp / "db", pids=("p001",), _root=self.root)
        for jpg in (self.root / "site" / "img").rglob("*.jpg"):
            _jpeg(jpg, seed=len(jpg.as_posix()))

    def build(self, **kw):
        return build_public.build(self.out, ["p001"], site=self.root / "site", select={"p001": [1]},
                                  rename_fonts=False, **kw)

    def test_default_build_carries_the_tier(self):
        res = self.build()
        self.assertGreater(res["scans"]["mapped"], 0)
        self.assertEqual(scan_tier.verify(self.out), [])
        files = json.loads((self.out / "data" / "scans.json").read_text())["files"]
        self.assertTrue(all((self.out / rel).is_file() for rel in files), "every mapped JPEG ships too")
        headers = (self.out / "_headers").read_text()
        self.assertIn("X-Robots-Tag: noindex", headers)
        self.assertIn("/img/w/*\n  Cache-Control: public, max-age=31536000, immutable", headers)

    def test_no_webp_build_is_jpeg_only(self):
        res = self.build(webp=False)
        self.assertEqual(res["scans"]["mapped"], 0)
        self.assertFalse((self.out / "img" / "w").exists())
        self.assertNotIn("immutable", (self.out / "_headers").read_text())
        self.assertEqual(json.loads((self.out / "data" / "scans.json").read_text())["files"], {})


class ReaderScanMapTests(unittest.TestCase):
    """site/index.html routes every scan URL through scanURL() and loads data/scans.json."""

    def setUp(self):
        self.html = (TESTS.parent / "site" / "index.html").read_text(encoding="utf-8")

    def test_no_scan_url_bypasses_the_map(self):
        import re
        raw = re.findall(r"""(?:src="|url\(|url\(')img/[^"')]*\.jpg""", self.html)
        self.assertEqual(raw, [], "every img/....jpg in markup goes through scanURL()")
        self.assertIn("function absURL(u){ return new URL(scanURL(u), document.baseURI).href; }", self.html)
        self.assertIn('fetch("data/scans.json"', self.html)
        self.assertIn("loadScans()", self.html)

    def test_repository_site_ships_the_empty_map(self):
        doc = json.loads((TESTS.parent / "site" / "data" / "scans.json").read_text())
        self.assertEqual((doc["format"], doc["files"]), ("jhw-scan-tier", {}))


if __name__ == "__main__":
    unittest.main()
