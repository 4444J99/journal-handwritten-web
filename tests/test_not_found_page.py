"""The public build's 404 page (journal-handwritten-web #675).

Synthetic fixtures only (tests/test_feeds.py's invented pieces). Cloudflare Pages serves /404.html, with
status 404, for an address no file answers; this checks the page is built, shows no words, goes back to
the reader, keeps noindex, is not precached, and that every short-link form still has its own file.

    python3 -m unittest tests.test_not_found_page -v
"""
import html.parser
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(TESTS))
import build_public  # noqa: E402
from test_feeds import RELEASED, make_fixture  # noqa: E402


class Page(html.parser.HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.hrefs, self.metas, self.text, self.scripts, self.tags = [], [], [], 0, []
        self._style = False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append(tag)
        if tag == "a":
            self.hrefs.append(a)
        elif tag == "meta":
            self.metas.append(a)
        elif tag == "script":
            self.scripts += 1
        elif tag == "style":
            self._style = True

    def handle_endtag(self, tag):
        if tag == "style":
            self._style = False

    def handle_data(self, data):
        if not self._style and data.strip():
            self.text.append(data.strip())


class NotFoundPageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="not-found-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "private"
        make_fixture(self.root)

    def build(self, want):
        out = self.tmp / ("pub-%d" % len(want))
        build_public.build(out, list(want), site=self.root / "site", rename_fonts=False)
        return out

    def test_every_build_carries_the_page_including_the_empty_release(self):
        for want in (RELEASED, []):
            out = self.build(want)
            self.assertEqual((out / "404.html").read_text(encoding="utf-8"), build_public.NOT_FOUND)

    def test_it_shows_no_words_and_goes_back_to_the_reader(self):
        page = Page(build_public.NOT_FOUND)
        self.assertEqual(page.text, ["versforms"])  # the document title only; the body has no text node
        self.assertEqual([t for t in page.tags if t in ("p", "h1", "h2", "span", "label")], [])
        self.assertEqual(page.scripts, 0)
        self.assertEqual(len(page.hrefs), 1)
        self.assertEqual(page.hrefs[0]["href"], "/")
        self.assertEqual(page.hrefs[0]["aria-label"], "versforms")
        self.assertIn({"name": "robots", "content": "noindex"}, page.metas)
        body = build_public.NOT_FOUND.split("<body>")[1]
        self.assertEqual(re.sub(r"<[^>]+>", "", body).strip(), "")

    def test_headers_keep_noindex_and_the_policy_for_the_page(self):
        out = self.build(RELEASED)
        headers = (out / "_headers").read_text(encoding="utf-8")
        rule = headers.split("/*\n", 1)[1].split("\n\n", 1)[0]
        self.assertIn("X-Robots-Tag: noindex", rule)
        self.assertIn("Content-Security-Policy:", rule)  # /* covers /404.html; the page has no script to hash

    def test_the_service_worker_does_not_precache_it(self):
        sw = (ROOT / "site" / "sw.js").read_text(encoding="utf-8")
        self.assertNotIn("404", sw)

    def test_short_links_and_the_index_stay_files_so_pages_never_answers_them_with_404(self):
        out = self.build(RELEASED)
        reg = json.loads((self.root / "site/data/ids.json").read_text())["ids"]
        for pid in RELEASED:
            self.assertTrue((out / pid / "index.html").is_file(), pid)
            self.assertIn(reg["vf-" + pid]["href"], (out / pid / "index.html").read_text())
        self.assertTrue((out / "links" / "index.html").is_file())
        self.assertTrue((out / "index.html").is_file())
        # a nonsense path has no file, so Pages answers it with 404.html
        for nonsense in ("nonsense", "p999", "p001x", "links/nonsense", "id/nonsense/x"):
            self.assertFalse((out / nonsense).exists(), nonsense)
            self.assertFalse((out / nonsense / "index.html").exists(), nonsense)

    def test_the_release_packet_whitelist_expects_the_page(self):
        import prepare_release_packet

        class Src:
            site = self.root / "site"
        self.assertIn("404.html", prepare_release_packet.expected_files(Src, {"pages": []}))
        out = self.build(RELEASED)
        built = {p.relative_to(out).as_posix() for p in out.glob("*.html")}
        self.assertTrue(built <= prepare_release_packet.expected_files(Src, {"pages": []}) | {"index.html"})

    def test_no_short_link_can_take_the_page_name(self):
        import short_links
        with self.assertRaises(short_links.LinkError):
            short_links.short_name("vf-404.html")
        self.assertIn("404.html", short_links.RESERVED)


if __name__ == "__main__":
    unittest.main()
