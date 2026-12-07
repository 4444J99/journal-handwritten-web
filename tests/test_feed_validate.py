"""tools/feed_validate.py (#694): each format rule broken one at a time over a clean fixture build.

The clean build is made by tests/test_feeds.py's fixture (invented pieces, 8-pixel images, no poem
text): p001 is released with a date, p003 is released with no release date, the rest are unreleased.

    python3 -m unittest tests.test_feed_validate -v
"""
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "tools"))
sys.path.insert(0, str(TESTS))
import build_public  # noqa: E402
import feed_validate as fv  # noqa: E402
from test_feeds import BASE, RELEASED, make_fixture  # noqa: E402

SMOKE = "xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\""


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="feed-validate-"))
        root = cls.tmp / "private"
        make_fixture(root)
        cls.clean = cls.tmp / "clean"
        build_public.build(cls.clean, list(RELEASED), site=root / "site", rename_fonts=False)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.out = self.tmp / "work"
        shutil.rmtree(self.out, ignore_errors=True)
        shutil.copytree(self.clean, self.out)

    def edit(self, name, old, new, count=1):
        path = self.out / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, count), encoding="utf-8")

    def problems(self):
        return fv.validate_build(self.out)[2]

    def assertFinds(self, fragment):
        found = self.problems()
        self.assertTrue(any(fragment in p for p in found), f"{fragment!r} not in {found}")


class CleanBuild(Base):
    def test_clean_build_has_no_problems(self):
        entries, urls, problems = fv.validate_build(self.clean)
        self.assertEqual(([], 1, 2), (problems, entries, urls))  # p003 has no date: sitemap only

    def test_undated_piece_is_in_the_sitemap_without_lastmod_and_passes(self):
        self.assertIn("p003", (self.out / "sitemap.xml").read_text())
        self.assertEqual([], self.problems())

    def test_a_missing_file_is_reported(self):
        (self.out / "feed.xml").unlink()
        self.assertEqual(["feed.xml: missing from the build"], self.problems())


class XmlBasics(Base):
    def test_not_well_formed(self):
        self.edit("feed.xml", "</feed>", "")
        self.assertFinds("feed.xml: not well-formed XML")

    def test_not_utf8(self):
        (self.out / "sitemap.xml").write_bytes(b'<?xml version="1.0"?><urlset/>\xff')
        self.assertFinds("sitemap.xml: not UTF-8")


class AtomRules(Base):
    def test_wrong_root(self):
        (self.out / "feed.xml").write_text('<rss version="2.0"/>', encoding="utf-8")
        self.assertFinds("not the Atom feed element")

    def test_feed_title_missing(self):
        self.edit("feed.xml", "<title>versforms</title>", "")
        self.assertFinds("feed: missing title")

    def test_feed_id_missing(self):
        self.edit("feed.xml", f"<id>{BASE}/</id>", "")
        self.assertFinds("feed: missing id")

    def test_feed_updated_missing(self):
        self.edit("feed.xml", "  <updated>2026-11-06T00:00:00-05:00</updated>\n  <link", "  <link")
        self.assertFinds("feed: missing updated")

    def test_no_author_anywhere(self):
        self.edit("feed.xml", "<author><name>Anthony James Padavano</name></author>", "")
        self.assertFinds("no author on the entry or the feed")

    def test_author_on_the_entry_instead_of_the_feed_is_allowed(self):
        self.edit("feed.xml", "<author><name>Anthony James Padavano</name></author>", "")
        self.edit("feed.xml", "<published>", "<author><name>Synthetic</name></author><published>")
        self.assertEqual([], self.problems())

    def test_no_self_link(self):
        self.edit("feed.xml", 'rel="self"', 'rel="related"')
        self.assertFinds('no link rel="self"')

    def test_entry_title_missing(self):
        self.edit("feed.xml", "<title>vf-p001</title>", "")
        self.assertFinds("entry 1: missing title")

    def test_entry_updated_missing(self):
        self.edit("feed.xml", "    <updated>2026-11-06T00:00:00-05:00</updated>\n    <content", "    <content")
        self.assertFinds("entry 1: missing updated")

    def test_entry_without_link(self):
        self.edit("feed.xml", f'    <link rel="alternate" type="text/html" href="{BASE}/#piece/p001/p001-1"/>\n', "")
        self.assertFinds("entry 1: no link")

    def test_entry_id_missing(self):
        self.edit("feed.xml", f"<id>{BASE}/id/vf-p001</id>", "")
        self.assertFinds("entry 1: missing id")

    def test_entry_id_not_absolute(self):
        self.edit("feed.xml", f"<id>{BASE}/id/vf-p001</id>", "<id>/id/vf-p001</id>")
        self.assertFinds("id is not an absolute URL")

    def test_entry_id_with_fragment_is_not_stable(self):
        self.edit("feed.xml", f"<id>{BASE}/id/vf-p001</id>", f"<id>{BASE}/id/vf-p001#v2</id>")
        self.assertFinds("query or fragment")

    def test_duplicate_ids(self):
        self.edit("feed.xml", f"<id>{BASE}/id/vf-p001</id>", f"<id>{BASE}/</id>")
        self.assertFinds("repeats the id of feed")

    def test_date_without_zone(self):
        self.edit("feed.xml", "<published>2026-11-06T00:00:00-05:00", "<published>2026-11-06T00:00:00")
        self.assertFinds("published is not an RFC 3339 date-time with a zone")

    def test_date_only(self):
        self.edit("feed.xml", "<updated>2026-11-06T00:00:00-05:00</updated>\n    <content",
                  "<updated>2026-11-06</updated>\n    <content")
        self.assertFinds("entry 1: updated is not an RFC 3339")

    def test_impossible_date(self):
        self.edit("feed.xml", "<published>2026-11-06", "<published>2026-13-45")
        self.assertFinds("published is not an RFC 3339")

    def test_feed_updated_is_not_the_newest_entry(self):
        self.edit("feed.xml", "  <updated>2026-11-06T00:00:00-05:00</updated>\n  <link",
                  "  <updated>2026-11-07T00:00:00-05:00</updated>\n  <link")
        self.assertFinds("not the newest entry's updated")

    def test_fractional_seconds_count_when_comparing_updated(self):
        self.edit("feed.xml", "  <updated>2026-11-06T00:00:00-05:00</updated>\n  <link",
                  "  <updated>2026-11-06T00:00:00.1-05:00</updated>\n  <link")
        self.edit("feed.xml", "<updated>2026-11-06T00:00:00-05:00</updated>\n    <content",
                  "<updated>2026-11-06T00:00:00.9-05:00</updated>\n    <content")
        self.assertFinds("not the newest entry's updated")

    def test_zone_offset_out_of_range(self):
        self.edit("feed.xml", "<published>2026-11-06T00:00:00-05:00", "<published>2026-11-06T00:00:00+99:99")
        self.assertFinds("published is not an RFC 3339")

    def test_same_instant_in_another_zone_is_equal(self):
        self.edit("feed.xml", "  <updated>2026-11-06T00:00:00-05:00</updated>\n  <link",
                  "  <updated>2026-11-06T05:00:00Z</updated>\n  <link")
        self.assertEqual([], self.problems())

    def test_link_relative(self):
        self.edit("feed.xml", f'href="{BASE}/#piece/p001/p001-1"', 'href="/#piece/p001/p001-1"')
        self.assertFinds("link is not absolute")

    def test_link_off_origin(self):
        self.edit("feed.xml", f'href="{BASE}/#piece/p001/p001-1"', 'href="https://elsewhere.example/#piece/p001/p001-1"')
        self.assertFinds("link is not under https://versforms.pages.dev")

    def test_entry_for_an_unreleased_piece(self):
        self.edit("feed.xml", "vf-p001</id>", "vf-p002</id>")
        self.assertFinds("'p002', which is not in the build's release list")

    def test_entry_link_to_an_unreleased_piece(self):
        self.edit("feed.xml", "#piece/p001/p001-1", "#piece/p004/p004-0")
        self.assertFinds("link names 'p004'")


class SitemapRules(Base):
    LOC = f"<loc>{BASE}/#piece/p001/p001-1</loc>"

    def test_wrong_namespace(self):
        self.edit("sitemap.xml", SMOKE, 'xmlns="http://example.invalid/ns"')
        self.assertFinds("root element is")

    def test_loc_relative(self):
        self.edit("sitemap.xml", self.LOC, "<loc>/#piece/p001/p001-1</loc>")
        self.assertFinds("loc is not absolute")

    def test_loc_missing(self):
        self.edit("sitemap.xml", self.LOC, "")
        self.assertFinds("missing loc")

    def test_loc_off_origin(self):
        self.edit("sitemap.xml", self.LOC, "<loc>https://elsewhere.example/#piece/p001/p001-1</loc>")
        self.assertFinds("loc is not under https://versforms.pages.dev")

    def test_loc_too_long(self):
        self.edit("sitemap.xml", self.LOC, f"<loc>{BASE}/#piece/p001/p001-1?{'a' * 2100}</loc>")
        self.assertFinds("characters, over 2048")

    def test_duplicate_loc(self):
        self.edit("sitemap.xml", f"<loc>{BASE}/#piece/p003/p003-0</loc>", self.LOC)
        self.assertFinds("repeats an earlier loc")

    def test_lastmod_not_w3c(self):
        self.edit("sitemap.xml", "<lastmod>2026-11-06</lastmod>", "<lastmod>06/11/2026</lastmod>")
        self.assertFinds("lastmod is not a W3C datetime")

    def test_lastmod_forms_the_standard_allows(self):
        for good in ("2026", "2026-11", "2026-11-06", "2026-11-06T10:00:00Z", "2026-11-06T10:00+01:00"):
            self.assertTrue(fv.w3c_datetime(good), good)
        for bad in ("2026-11-06T10:00", "2026-02-30", "2026-11-06T25:00:00Z", ""):
            self.assertFalse(fv.w3c_datetime(bad), bad)

    def test_lastmod_with_impossible_seconds_or_offset(self):
        for bad in ("2026-11-06T10:00:99Z", "2026-11-06T10:00:00+99:99", "2026-11-06T10:00:00+01:75"):
            shutil.copy(self.clean / "sitemap.xml", self.out / "sitemap.xml")
            self.edit("sitemap.xml", "<lastmod>2026-11-06</lastmod>", f"<lastmod>{bad}</lastmod>")
            self.assertFinds("lastmod is not a W3C datetime")

    def test_url_elements_in_the_wrong_namespace(self):
        self.edit("sitemap.xml", "<url>", '<url xmlns="">', count=2)
        self.assertFinds("that are not {http://www.sitemaps.org/schemas/sitemap/0.9}url")

    def test_piece_address_without_a_version(self):
        self.edit("sitemap.xml", "#piece/p001/p001-1", "#piece/p001")
        self.assertFinds("a piece address needs #piece/<piece>/<version>")

    def test_piece_address_with_too_many_parts(self):
        self.edit("sitemap.xml", "#piece/p001/p001-1", "#piece/p001/p001-1/extra/extra")
        self.assertFinds("a piece address needs #piece/<piece>/<version>")

    def test_piece_address_with_the_optional_coordinates_part_resolves(self):
        self.edit("sitemap.xml", "#piece/p001/p001-1", "#piece/p001/p001-1/a1")
        self.assertEqual([], self.problems())

    def test_loc_names_a_piece_not_in_the_build(self):
        self.edit("sitemap.xml", "#piece/p001/p001-1", "#piece/p004/p004-0")
        self.assertFinds("piece 'p004' is not in the build")

    def test_loc_names_a_version_not_in_the_piece(self):
        self.edit("sitemap.xml", "#piece/p001/p001-1", "#piece/p001/p001-9")
        self.assertFinds("version 'p001-9' is not a version of 'p001'")

    def test_loc_path_without_a_built_page(self):
        self.edit("sitemap.xml", self.LOC, f"<loc>{BASE}/missing/page</loc>")
        self.assertFinds("no built page at /missing/page")

    def test_loc_path_with_a_built_page_resolves(self):
        self.edit("sitemap.xml", self.LOC, f"<loc>{BASE}/404</loc>")
        self.assertEqual([], self.problems())

    def test_too_many_urls(self):
        rows = "".join(f"<url><loc>{BASE}/#piece/p001/p001-1?{i}</loc></url>" for i in range(fv.MAX_URLS + 1))
        (self.out / "sitemap.xml").write_text(f"<urlset {SMOKE}>{rows}</urlset>", encoding="utf-8")
        self.assertFinds("exceeds the 50,000 limit")

    def test_too_large(self):
        old = fv.MAX_BYTES
        fv.MAX_BYTES = 100
        self.addCleanup(setattr, fv, "MAX_BYTES", old)
        self.assertFinds("exceeds the 50 MiB limit")


class Cli(Base):
    def test_exit_codes(self):
        self.assertEqual(0, fv.main([str(self.out)]))
        self.edit("feed.xml", "</feed>", "")
        self.assertEqual(1, fv.main([str(self.out)]))
        self.assertEqual(2, fv.main([str(self.out / "nowhere")]))

    def test_base_url_option(self):
        self.assertEqual(1, fv.main([str(self.out), "--base-url", "https://other.example"]))


class FixtureBuild(unittest.TestCase):
    def test_real_run_over_the_fixture_release_is_clean_and_ids_are_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a", Path(tmp) / "b"
            fv.build_fixture(a)
            fv.build_fixture(b)
            entries, urls, problems = fv.validate_build(a)
            self.assertEqual([], problems)
            self.assertGreater(entries, 0)
            self.assertEqual(urls, entries)
            self.assertEqual(fv.feed_ids(a), fv.feed_ids(b))
            self.assertTrue(all(re.match(r"https://", i) for i in fv.feed_ids(a)))


if __name__ == "__main__":
    unittest.main()
