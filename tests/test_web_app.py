"""Installable public site (JHW #40): manifest, icons from the author's mark, service worker."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import web_app  # noqa: E402
from PIL import Image  # noqa: E402

SQUARE_WITH_HOLE = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path fill-rule="evenodd" '
                    'd="M0,0L10,0L10,10L0,10ZM3,3L7,3L7,7L3,7Z"/></svg>')


class MarkTests(unittest.TestCase):
    def test_reads_the_real_traced_crown(self):
        w, h, polys = web_app.read_mark((ROOT / "site" / web_app.MARK).read_text(encoding="utf-8"))
        self.assertGreater(w, 0)
        self.assertGreater(h, 0)
        self.assertGreater(len(polys), 1)

    def test_rejects_curves_and_missing_viewbox(self):
        with self.assertRaises(ValueError):
            web_app.read_mark('<svg viewBox="0 0 10 10"><path d="M0,0C1,1 2,2 3,3Z"/></svg>')
        with self.assertRaises(ValueError):
            web_app.read_mark('<svg><path d="M0,0L1,0L1,1Z"/></svg>')

    def test_even_odd_fill_leaves_the_hole_as_paper(self):
        icon = web_app.render_icon(web_app.read_mark(SQUARE_WITH_HOLE), 100, 1.0)
        ink, paper = web_app._rgb(web_app.INK), web_app._rgb(web_app.PAPER)
        self.assertEqual(icon.getpixel((10, 10)), ink)
        self.assertEqual(icon.getpixel((50, 50)), paper)

    def test_mark_stays_inside_its_share(self):
        icon = web_app.render_icon(web_app.read_mark(SQUARE_WITH_HOLE), 100, 0.5)
        paper = web_app._rgb(web_app.PAPER)
        self.assertEqual(icon.getpixel((20, 50)), paper)
        self.assertNotEqual(icon.getpixel((30, 50)), paper)

    def test_rendering_is_deterministic(self):
        mark = web_app.read_mark((ROOT / "site" / web_app.MARK).read_text(encoding="utf-8"))
        self.assertEqual(web_app.render_icon(mark, 64, .8).tobytes(), web_app.render_icon(mark, 64, .8).tobytes())


class WriteTests(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp(prefix="webapp-"))
        self.addCleanup(shutil.rmtree, self.out, True)

    def test_writes_manifest_icons_and_worker_from_the_real_site(self):
        written = web_app.write(self.out)
        self.assertIn("sw.js", written)
        self.assertEqual((self.out / "sw.js").read_bytes(), (ROOT / "site" / "sw.js").read_bytes())
        doc = json.loads((self.out / web_app.MANIFEST).read_text(encoding="utf-8"))
        self.assertEqual((doc["name"], doc["short_name"], doc["display"]), ("versforms", "versforms", "standalone"))
        self.assertEqual((doc["start_url"], doc["scope"]), ("./", "./"))
        sizes = {i["sizes"] for i in doc["icons"]}
        self.assertTrue({"192x192", "512x512"} <= sizes)
        self.assertIn("maskable", {i["purpose"] for i in doc["icons"]})
        for name, size, _p, _s in web_app.ICONS:
            with Image.open(self.out / name) as im:
                self.assertEqual(im.size, (size, size))
                self.assertEqual(im.mode, "RGB")

    def test_maskable_icon_keeps_the_safe_zone_clear(self):
        web_app.write(self.out)
        with Image.open(self.out / "icons/icon-maskable-512.png") as im:
            paper = web_app._rgb(web_app.PAPER)
            margin = int(512 * 0.1)
            edge = [im.getpixel((x, y)) for x in range(512) for y in (*range(margin), *range(512 - margin, 512))]
            self.assertTrue(all(p == paper for p in edge))

    def test_site_without_mark_or_worker_still_gets_a_manifest(self):
        site = self.out / "site"
        site.mkdir()
        dest = self.out / "dest"
        dest.mkdir()
        self.assertEqual(web_app.write(dest, site=site), [web_app.MANIFEST])
        self.assertNotIn("icons", json.loads((dest / web_app.MANIFEST).read_text()))


class LinkTagTests(unittest.TestCase):
    def test_inserted_after_viewport_once(self):
        html = '<!doctype html><html><head><meta charset=utf8><meta name=viewport content="width=device-width"><title>t</title></head></html>'
        once = web_app.link_tags(html)
        self.assertEqual(once, web_app.link_tags(once))
        self.assertLess(once.index("viewport"), once.index('rel="manifest"'))
        self.assertIn('rel="apple-touch-icon"', once)
        self.assertNotIn("apple-touch-icon", web_app.link_tags(html, icons=False))

    def test_falls_back_to_head_and_requires_one(self):
        self.assertIn('<head><link rel="manifest"', web_app.link_tags("<html><head></head></html>"))
        with self.assertRaises(ValueError):
            web_app.link_tags("<html></html>")

    def test_service_worker_install_tolerates_an_embedded_font(self):
        sw = (ROOT / "site" / "sw.js").read_text(encoding="utf-8")
        optional = sw[sw.index("const PRECACHE_OPTIONAL = ["):]
        optional = optional[:optional.index("];")]
        self.assertIn("FONT_URL", optional)
        # each optional add is caught on its own, so one missing file cannot reject the install
        self.assertIn("PRECACHE_OPTIONAL.map((file) => cache.match(file)", sw)
        self.assertIn(".catch(() => undefined)", sw)


class PublicBuildTests(unittest.TestCase):
    """The real build wires it in (synthetic fixture site from test_post_poem)."""

    def test_public_build_is_installable(self):
        import build_public
        from test_post_poem import make_private
        tmp = Path(tempfile.mkdtemp(prefix="webapp-build-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        root = tmp / "private"
        make_private(root, extra_public=("p001",))
        (root / "site" / "ui").mkdir(exist_ok=True)
        shutil.copy2(ROOT / "site" / web_app.MARK, root / "site" / web_app.MARK)
        shutil.copy2(ROOT / "site" / "sw.js", root / "site" / "sw.js")
        out = tmp / "out"
        res = build_public.build(out, ["p001"], site=root / "site", rename_fonts=False)
        self.assertIn(web_app.MANIFEST, res["app"])
        html = (out / "index.html").read_text(encoding="utf-8")
        self.assertIn('<link rel="manifest" href="manifest.webmanifest">', html)
        self.assertIn('rel="apple-touch-icon"', html)
        for name in ("sw.js", web_app.MANIFEST, "icons/icon-512.png"):
            self.assertTrue((out / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
