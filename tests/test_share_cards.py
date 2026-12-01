"""tools/share_cards.py: share images and link-preview tags of released pieces (journal-handwritten-web #342).

Synthetic fixtures only (tests/test_feeds.py's fixture on tests/test_post_poem.py's private-repository
builder: invented pieces and 8-pixel jpgs; no real poem text). The fixture releases p001 and p003 and
leaves p002, p004, p006 and p007 unreleased; p006 has a card and release dates although it is not in
the release list. Every unreleased piece must get no page, no image and no tag. The render tests also
draw the object card of every page in site/data/cards.json (record values only, no transcription).

    python3 -m unittest tests.test_share_cards -v
"""
import json
import re
import shutil
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(TESTS))
from PIL import Image  # noqa: E402

import build_public  # noqa: E402
import facsimile_post  # noqa: E402
import prepare_release_packet  # noqa: E402
import share_cards  # noqa: E402
from test_feeds import BASE, RELEASED, UNRELEASED, make_fixture  # noqa: E402


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta, self.links, self.title, self._in_title = {}, {}, None, False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            key = a.get("property") or a.get("name") or a.get("http-equiv")
            if key:
                self.meta[key] = a.get("content")
        elif tag == "link":
            self.links[a.get("rel")] = a.get("href")
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title = (self.title or "") + data


def tags(path):
    p = Tags()
    p.feed(Path(path).read_text(encoding="utf-8"))
    return p


def tree(root):
    root = Path(root)
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def panel_box(img):
    """The bounding box of the card panel's black (PANEL_BG) pixels."""
    mask = img.convert("RGB").point(lambda v: 255 if v <= facsimile_post.PANEL_BG[0] + 2 else 0).convert("L")
    return mask.point(lambda v: 255 if v == 255 else 0).getbbox()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="share-"))
        self.root = self.tmp / "private"
        make_fixture(self.root)
        # the fixture's palette is the repository's own
        (self.root / "release/facsimile").mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "release/facsimile/palette.json", self.root / "release/facsimile/palette.json")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def build(self, out="pub", want=None, **kw):
        out = self.tmp / out
        want = list(RELEASED if want is None else want)
        res = build_public.build(out, want, site=self.root / "site", rename_fonts=False, **kw)
        return out, res


class BuildTests(Base):
    def test_each_released_piece_gets_a_page_and_a_1200x630_image(self):
        out, res = self.build()
        self.assertEqual(res["share"], {
            "pieces": ["p001", "p003"],
            "files": ["share/vf-p001.png", "share/vf-p001/index.html", "share/vf-p003.png", "share/vf-p003/index.html"],
            "imageless": []})
        self.assertEqual(sorted(tree(out / "share")), ["vf-p001.png", "vf-p001/index.html", "vf-p003.png", "vf-p003/index.html"])
        for vf in ("vf-p001", "vf-p003"):
            with Image.open(out / "share" / f"{vf}.png") as im:
                self.assertEqual(im.format, "PNG")
                self.assertEqual(im.size, (1200, 630))
                self.assertEqual(im.mode, "RGB")
                self.assertEqual(dict(im.info).keys() - {"dpi"}, set())  # no text chunks, no metadata

    def test_tags_name_the_piece_its_page_and_its_image(self):
        out, _ = self.build()
        t = tags(out / "share/vf-p001/index.html")
        self.assertEqual(t.title, "vf-p001")
        self.assertEqual(t.meta["og:title"], "vf-p001")
        self.assertEqual(t.meta["twitter:title"], "vf-p001")
        self.assertEqual(t.meta["og:site_name"], "versforms")
        self.assertEqual(t.meta["og:type"], "website")
        self.assertEqual(t.meta["og:url"], BASE + "/share/vf-p001/")
        self.assertEqual(t.links["canonical"], BASE + "/share/vf-p001/")
        self.assertEqual(t.meta["og:image"], BASE + "/share/vf-p001.png")
        self.assertEqual(t.meta["twitter:image"], BASE + "/share/vf-p001.png")
        self.assertEqual(t.meta["og:image:type"], "image/png")
        self.assertEqual((t.meta["og:image:width"], t.meta["og:image:height"]), ("1200", "630"))
        self.assertEqual(t.meta["twitter:card"], "summary_large_image")
        # p001's top version is on pg2 (vf-0002): its card is the one shown
        alt = "catalogue card, object fields, white text on black. Catalogue vf-0002."
        self.assertEqual(t.meta["og:image:alt"], alt)
        self.assertEqual(t.meta["twitter:image:alt"], alt)
        self.assertEqual(t.meta["robots"], "noindex")
        # the page moves straight to the reader address the registry gives the piece
        self.assertEqual(t.meta["refresh"], "0; url=../../#piece/p001/p001-1")
        self.assertIn('location.replace("../../#piece/p001/p001-1")', (out / "share/vf-p001/index.html").read_text())

    def test_image_is_the_object_card_of_the_top_version_page(self):
        out, _ = self.build()
        rows = [("domain", "object"), ("id", "vf-0002"), ("class", "manuscript page")]
        expected = share_cards.png_bytes(share_cards.render(rows, facsimile_post.load_palette(self.root / "release/facsimile/palette.json")))
        self.assertEqual((out / "share/vf-p001.png").read_bytes(), expected)
        rows3 = [("domain", "object"), ("id", "vf-0003"), ("class", "manuscript page")]
        self.assertEqual((out / "share/vf-p003.png").read_bytes(), share_cards.png_bytes(share_cards.render(rows3)))

    def test_nothing_unreleased_is_emitted(self):
        out, _ = self.build()
        names = " ".join(tree(out / "share"))
        text = "".join(b.decode("utf-8") for n, b in tree(out / "share").items() if n.endswith(".html"))
        for pid in UNRELEASED:
            self.assertNotIn(pid, names)
            self.assertNotIn(pid, text)
        self.assertNotIn("vf-0004", text)   # diary53, the flagged page of unreleased p006
        self.assertNotIn("x-pg1", text)
        self.assertNotIn("SENTINEL", text)  # no poem text, and no unreleased piece's text
        self.assertNotIn("mach-", text)

    def test_same_input_same_bytes(self):
        a, _ = self.build("a")
        b, _ = self.build("b")
        self.assertEqual(tree(a / "share"), tree(b / "share"))

    def test_rebuild_follows_the_release_list(self):
        self.build()
        out, res = self.build(want=["p003"])
        self.assertEqual(sorted(tree(out / "share")), ["vf-p003.png", "vf-p003/index.html"])
        self.assertEqual(res["share"]["pieces"], ["p003"])

    def test_empty_release_writes_no_share_files(self):
        out, res = self.build(want=[])
        self.assertFalse((out / "share").exists())
        self.assertIsNone(res["share"])

    def test_a_released_piece_without_a_card_gets_tags_and_no_image(self):
        out, res = self.build(want=["p003", "p007"])  # p007 sits on pg5, which has no card
        self.assertEqual(res["share"]["imageless"], ["p007"])
        self.assertFalse((out / "share/vf-p007.png").exists())
        t = tags(out / "share/vf-p007/index.html")
        self.assertEqual(t.meta["twitter:card"], "summary")
        self.assertEqual(t.meta["og:title"], "vf-p007")
        self.assertNotIn("og:image", t.meta)
        self.assertNotIn("twitter:image", t.meta)

    def test_a_build_without_cards_needs_no_palette(self):
        (self.root / "release/facsimile/palette.json").unlink()
        out, res = self.build(want=["p007"])
        self.assertEqual(res["share"]["files"], ["share/vf-p007/index.html"])

    def test_base_url_is_configurable(self):
        out, _ = self.build(feed_base="https://example.test/")
        t = tags(out / "share/vf-p003/index.html")
        self.assertEqual(t.meta["og:image"], "https://example.test/share/vf-p003.png")
        self.assertEqual(t.meta["og:url"], "https://example.test/share/vf-p003/")

    def test_release_packet_expects_the_share_files(self):
        class Src:
            site = self.root / "site"
            jpages = {}
        share = {"pieces": ["p003"], "files": ["share/vf-p003.png", "share/vf-p003/index.html"], "imageless": []}
        names = prepare_release_packet.expected_files(Src, {"pages": [], "share": share})
        self.assertTrue(set(share["files"]) <= names)
        self.assertFalse({n for n in prepare_release_packet.expected_files(Src, {"pages": []}) if n.startswith("share/")})


class ToolTests(Base):
    def test_cli_rewrites_the_same_bytes(self):
        out, _ = self.build()
        before = tree(out / "share")
        shutil.rmtree(out / "share")
        self.assertEqual(share_cards.main([str(out), "--root", str(self.root)]), 0)
        self.assertEqual(tree(out / "share"), before)

    def test_cli_removes_a_stale_page(self):
        out, _ = self.build()
        (out / "share/vf-p999").mkdir()
        (out / "share/vf-p999/index.html").write_text("stale")
        self.assertEqual(share_cards.main([str(out), "--root", str(self.root)]), 0)
        self.assertFalse((out / "share/vf-p999").exists())

    def test_cli_refuses_a_directory_without_data(self):
        (self.tmp / "empty").mkdir()
        self.assertEqual(share_cards.main([str(self.tmp / "empty"), "--root", str(self.root)]), 2)

    def test_markup_in_values_is_escaped(self):
        html = share_cards.page_html('vf-"<x>', BASE, "/#piece/a/b", {"url": BASE + "/x.png", "alt": 'a "b" <c> & d'})
        self.assertNotIn("<x>", html)
        self.assertNotIn("<c>", html)
        t = Tags()
        t.feed(html)
        self.assertEqual(t.meta["og:title"], 'vf-"<x>')
        self.assertEqual(t.meta["og:image:alt"], 'a "b" <c> & d')


class RenderTests(unittest.TestCase):
    """The settled look on the 1200 x 630 frame, for every real card."""

    @classmethod
    def setUpClass(cls):
        cls.pal = facsimile_post.load_palette()
        cards = json.loads((ROOT / "site/data/cards.json").read_text(encoding="utf-8"))["pages"]
        cls.rows = {pg: share_cards._rows(entry["card"]) for pg, entry in sorted(cards.items())}

    def test_every_page_card_renders_inside_the_frame_at_most_at_true_size(self):
        self.assertTrue(self.rows)
        spec = facsimile_post.frame_spec(self.pal, "card", 1)
        for pg, rows in self.rows.items():
            with self.subTest(page=pg):
                self.assertIsNotNone(rows)
                im = share_cards.render(rows, self.pal)
                self.assertEqual(im.size, (1200, 630))
                panel = facsimile_post.card_panel(rows)
                x0, y0, x1, y1 = panel_box(im)
                w, h = x1 - x0, y1 - y0
                self.assertLessEqual(w, panel.width)
                self.assertLessEqual(h, panel.height)
                # the panel and its offset shadow centred together, the margin held on every side
                self.assertLessEqual(abs((x0 + x1 + spec["offset"]) - 1200), 2)
                self.assertLessEqual(abs((y0 + y1 + spec["offset"]) - 630), 2)
                self.assertGreaterEqual(x0, share_cards.MARGIN - 1)
                self.assertGreaterEqual(y0, share_cards.MARGIN - 1)
                self.assertLessEqual(y1 + spec["offset"], 630 - share_cards.MARGIN + 1)
                self.assertLessEqual(x1 + spec["offset"], 1200 - share_cards.MARGIN + 1)

    def test_colours_are_the_card_sets(self):
        rows = next(iter(self.rows.values()))
        im = share_cards.render(rows, self.pal).convert("RGB")
        spec = facsimile_post.frame_spec(self.pal, "card", 1)
        x0, y0, x1, y1 = panel_box(im)
        self.assertEqual(im.getpixel((3, 3)), tuple(self.pal["card"]["background"]))
        # below the panel's right end: the shared colour's offset shadow, then card 1's sliver
        self.assertEqual(im.getpixel((x1 + spec["offset"] - 2, y1 + spec["offset"] - 2)), tuple(spec["colour"]))
        self.assertEqual(im.getpixel((x1 + spec["sliver_offset"] - 2, y1 + spec["sliver_offset"] - 2)), tuple(spec["sliver"]))

    def test_same_rows_same_bytes(self):
        rows = next(iter(self.rows.values()))
        self.assertEqual(share_cards.png_bytes(share_cards.render(rows, self.pal)),
                         share_cards.png_bytes(share_cards.render(rows, self.pal)))

    def test_the_object_card_carries_no_text_domain(self):
        for pg, rows in self.rows.items():
            self.assertEqual(rows[0], ("domain", "object"), pg)
            self.assertEqual([k for k, _ in rows], list(facsimile_post.CARD_FIELDS["object"]), pg)


if __name__ == "__main__":
    unittest.main()
