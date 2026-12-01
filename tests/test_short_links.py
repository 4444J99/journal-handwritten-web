"""tools/short_links.py: a short link per released piece and the link-in-bio index (journal-handwritten-web #316).

Synthetic fixtures only: tests/test_feeds.py's fixture (invented pieces, 8-pixel jpgs, no poem text).
It releases p001 and p003 and leaves p002, p004, p006 and p007 unreleased. p002 and p004 share pages
with p001; pg1 (p001, p004) and diary53 (p006) are visibility-flagged; p006 carries a production date
and a ledger date although it is not in the release list. Every unreleased piece must be absent from
every file this tool writes.

    python3 -m unittest tests.test_short_links -v
"""
import html.parser
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
TOOLS = TESTS.parent / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TESTS))
import build_public  # noqa: E402
import prepare_release_packet  # noqa: E402
import short_links  # noqa: E402
from test_feeds import BASE, RELEASED, UNRELEASED, make_fixture  # noqa: E402


class Page(html.parser.HTMLParser):
    """The links, images, list items and robots tag of one written page."""

    def __init__(self, text):
        super().__init__()
        self.hrefs, self.imgs, self.items, self.metas, self.summaries = [], [], [], [], []
        self._in_summary = False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a":
            self.hrefs.append(a.get("href"))
        elif tag == "img":
            self.imgs.append(a)
        elif tag == "li":
            self.items.append(a.get("id"))
        elif tag == "meta":
            self.metas.append(a)
        elif tag == "summary":
            self._in_summary = True

    def handle_endtag(self, tag):
        if tag == "summary":
            self._in_summary = False

    def handle_data(self, data):
        if self._in_summary:
            self.summaries.append(data)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="short-links-"))
        self.root = self.tmp / "private"
        make_fixture(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def build(self, out="pub", want=None, **kw):
        out = self.tmp / out
        want = list(RELEASED if want is None else want)
        res = build_public.build(out, want, site=self.root / "site", rename_fonts=False, **kw)
        return out, res

    def written(self, out):
        """Every file the tool wrote, as {build-relative path: text}."""
        paths = [out / "links" / "index.html"] + sorted(p for p in out.glob("*/index.html") if p.parent.name != "links")
        return {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8") for p in paths}


class BuildHookTests(Base):
    def test_only_released_pieces_get_a_link_or_a_row(self):
        out, res = self.build()
        self.assertEqual(res["links"]["links"], {"p001": "p001/index.html", "p003": "p003/index.html"})
        for pid in UNRELEASED:
            self.assertFalse((out / pid).exists(), pid)
        text = "".join(self.written(out).values())
        for pid in UNRELEASED:
            self.assertNotIn(pid, text)
        self.assertNotIn("SENTINEL", text)  # no poem text and no page notes
        self.assertNotIn("mach-", text)
        self.assertNotIn("x-pg1", text)  # an other-lines item on a shared page is not a released piece

    def test_dated_but_unreleased_and_flagged_pieces_stay_out(self):
        out, _ = self.build()
        text = "".join(self.written(out).values())
        self.assertNotIn("vf-p006", text)
        self.assertNotIn("2026-11-02", text)  # p006's production date
        self.assertNotIn("2026-11-21", text)  # p006's ledger date
        self.assertNotIn("vf-0004", text)  # diary53, the flagged page of unreleased p006
        self.assertNotIn("diary53", text)

    def test_short_link_opens_the_piece_at_its_stable_address(self):
        out, _ = self.build()
        reg = json.loads((self.root / "site/data/ids.json").read_text())["ids"]
        for pid in RELEASED:
            page = (out / pid / "index.html").read_text()
            target = reg["vf-" + pid]["href"]
            p = Page(page)
            self.assertEqual(p.hrefs, [target])
            self.assertIn(f'<meta http-equiv="refresh" content="0; url={target}">', page)
            self.assertIn(f'<link rel="canonical" href="{BASE}{target}">', page)
            self.assertIn({"name": "robots", "content": "noindex"}, p.metas)
        # the address opens on the public build's own data: the version is the piece's top there
        pub = json.loads((out / "data/j.json").read_text())
        p001 = next(p for p in pub["pieces"] if p["id"] == "p001")
        self.assertEqual(reg["vf-p001"]["href"], f"/#piece/p001/{p001['V'][p001['top']]['id']}")

    def test_index_lists_released_pieces_newest_first(self):
        out, _ = self.build()
        p = Page((out / "links/index.html").read_text())
        # p001 has a release date (2026-11-06); p003 has none and comes after every dated piece
        self.assertEqual(p.items, ["p001", "p003"])
        self.assertEqual([h for h in p.hrefs], ["../p001/", "../p003/"])
        self.assertEqual(p.summaries, ["vf-p001", "vf-p003"])
        self.assertIn({"name": "robots", "content": "noindex"}, p.metas)

    def test_newest_first_with_several_dates(self):
        (self.root / "release/schedule-log.json").write_text(json.dumps({"published": {
            "p001": {"due_date": "2026-11-20", "published_on": "2026-11-20"},
            "p003": {"due_date": "2026-11-25", "published_on": "2026-11-25"}}}))
        (self.root / "studio/data/poem-records.json").write_text(json.dumps({"pieces": []}))
        out, res = self.build()
        self.assertEqual(res["links"]["order"], ["p003", "p001"])
        self.assertEqual(Page((out / "links/index.html").read_text()).items, ["p003", "p001"])

    def test_card_fields_are_the_feeds_and_narrowed(self):
        out, _ = self.build()
        page = (out / "links/index.html").read_text()
        self.assertIn("<dt>piece</dt><dd>p001</dd>", page)  # p004 and x-pg1 removed from pg1's card
        self.assertIn("<dt>related</dt><dd>vf-0002</dd>", page)  # diary53 (unreleased) removed
        self.assertIn(f"<dt>link</dt><dd>{BASE}/p001/</dd>", page)
        self.assertIn("<dt>released</dt><dd>2026-11-06</dd>", page)
        self.assertIn("<dt>released</dt><dd>null</dd>", page)
        # the card sits inside the closed details element: nothing but the faces shows until tapped
        body = page.split("<ol>", 1)[1]
        for li in body.split("<li ")[1:]:
            self.assertLess(li.index("<details>"), li.index("<dl>"))
            self.assertNotIn("<details open", li)

    def test_thumbnail_only_from_a_published_unflagged_scan(self):
        out, res = self.build()
        imgs = Page((out / "links/index.html").read_text()).imgs
        # p001 opens at p001-1 on pg2 (not flagged); p003 at pg3
        self.assertEqual([i["src"] for i in imgs], ["../img/m/pg2.jpg", "../img/m/pg3.jpg"])
        for i in imgs:
            self.assertTrue((out / "links" / i["src"]).resolve().is_file())
        self.assertEqual(imgs[0]["alt"], "scan of a handwritten notebook page, vf-0002")  # the card's own alt
        self.assertEqual(res["links"]["thumbnails"], ["p001", "p003"])

    def test_flagged_first_page_shows_the_identifier_not_the_scan(self):
        review = json.loads((self.root / "studio/data/review.json").read_text())
        review["flagged"].append({"key": "vis-pg2", "page": "pg2", "spread": False})
        (self.root / "studio/data/review.json").write_text(json.dumps(review))
        out, res = self.build()
        page = (out / "links/index.html").read_text()
        self.assertNotIn("img/m/pg2.jpg", page)
        self.assertIn('<a class="face" href="../p001/"><span>vf-p001</span></a>', page)
        self.assertEqual(res["links"]["thumbnails"], ["p003"])
        self.assertTrue((out / "p001/index.html").is_file())  # still released, still linked

    def test_no_scan_in_the_build_means_no_thumbnail(self):
        out, _ = self.build()
        (out / "img/m/pg3.jpg").unlink()
        self.assertEqual(short_links.main([str(out), "--root", str(self.root)]), 0)
        page = (out / "links/index.html").read_text()
        self.assertNotIn("pg3.jpg", page)
        self.assertIn('<span>vf-p003</span>', page)

    def test_same_input_same_bytes(self):
        a, _ = self.build("a")
        b, _ = self.build("b")
        wa, wb = self.written(a), self.written(b)
        self.assertEqual(sorted(wa), ["links/index.html", "p001/index.html", "p003/index.html"])
        self.assertEqual(wa, wb)

    def test_rebuild_follows_the_release_list(self):
        self.build()
        out, res = self.build(want=["p003"])
        self.assertFalse((out / "p001").exists())
        self.assertNotIn("p001", (out / "links/index.html").read_text())
        self.assertEqual(res["links"]["order"], ["p003"])

    def test_empty_release_writes_nothing(self):
        out, res = self.build(want=[])
        self.assertFalse((out / "links").exists())
        self.assertIsNone(res["links"])

    def test_base_url_is_configurable(self):
        out, _ = self.build(feed_base="https://example.test/")
        self.assertIn("<dd>https://example.test/p001/</dd>", (out / "links/index.html").read_text())
        self.assertIn('href="https://example.test/#piece/p001/p001-1"', (out / "p001/index.html").read_text())

    def test_release_packet_expects_the_files(self):
        class Src:
            site = self.root / "site"
            jpages = {}
        _, res = self.build()
        names = prepare_release_packet.expected_files(Src, {"pages": [], "links": res["links"]})
        self.assertTrue({"links/index.html", "p001/index.html", "p003/index.html"} <= names)
        self.assertFalse({"links/index.html"} & prepare_release_packet.expected_files(Src, {"pages": []}))


class ToolTests(Base):
    def test_cli_rewrites_the_same_bytes(self):
        out, _ = self.build()
        before = self.written(out)
        shutil.rmtree(out / "links")
        (out / "p001/index.html").unlink()
        self.assertEqual(short_links.main([str(out), "--root", str(self.root)]), 0)
        self.assertEqual(self.written(out), before)

    def test_cli_refuses_a_directory_without_data(self):
        (self.tmp / "empty").mkdir()
        self.assertEqual(short_links.main([str(self.tmp / "empty"), "--root", str(self.root)]), 2)

    def test_short_name_from_the_permanent_identifier(self):
        self.assertEqual(short_links.short_name("vf-p001"), "p001")
        for bad in ("p001", "vf-", "vf-P001", "vf-a/b", "vf-img", "vf-links", "vf-data", "vf-icons", "vf-x.html", None):
            with self.assertRaises(short_links.LinkError, msg=bad):
                short_links.short_name(bad)

    def test_two_pieces_on_one_short_link_are_refused(self):
        items = [{"piece": "a", "vf": "vf-p001", "href": "/#piece/a/a-0", "date": None, "cards": []},
                 {"piece": "b", "vf": "vf-p001", "href": "/#piece/b/b-0", "date": None, "cards": []}]
        with self.assertRaises(short_links.LinkError):
            short_links.records(self.tmp, {"pieces": [], "pages": []}, items, set(), {})

    def test_registry_identifier_is_used_over_the_scheme_rule(self):
        reg = json.loads((self.root / "site/data/ids.json").read_text())
        reg["ids"]["vf-p001-renamed"] = reg["ids"].pop("vf-p001")
        (self.root / "site/data/ids.json").write_text(json.dumps(reg))
        out, res = self.build()
        self.assertEqual(res["links"]["links"]["p001"], "p001-renamed/index.html")
        self.assertFalse((out / "p001").exists())

    def test_markup_in_values_is_escaped(self):
        rows = [{"piece": "p1", "vf": "vf-p001", "short": "p001", "href": '/#piece/p1/a"&<b>', "date": None,
                 "thumb": {"src": "img/m/x.jpg", "alt": 'a"<b>&'},
                 "cards": [{"page": "pg", "id": "vf-0001", "card": [{"domain": 'x"', "rows": [["k<", "v&<>"]]}]}]}]
        page = short_links.index_page(rows, BASE)
        self.assertNotIn("<b>", page)
        self.assertIn("alt=\"a&quot;&lt;b&gt;&amp;\"", page)
        self.assertIn("<dt>k&lt;</dt><dd>v&amp;&lt;&gt;</dd>", page)
        redirect = short_links.redirect_page(rows[0], BASE)
        self.assertNotIn("<b>", redirect)
        Page(page)
        Page(redirect)


if __name__ == "__main__":
    unittest.main()
