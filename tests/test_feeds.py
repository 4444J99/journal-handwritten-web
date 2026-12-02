"""tools/feeds.py: the Atom feed and sitemap of released pieces (journal-handwritten-web #281).

Synthetic fixtures only (tests/test_post_poem.py's private-repository builder: invented pieces and
8-pixel jpgs; no real poem text). The fixture releases p001 and p003 and leaves p002, p004, p006 and
p007 unreleased. p002 and p004 share pages with p001; p004 and p006 sit on flagged pages; p006 also
carries a production release date and a schedule-ledger date although it is not in the release list,
so a date alone must not release a piece. Every unreleased id must be absent from both files.

    python3 -m unittest tests.test_feeds -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

TESTS = Path(__file__).resolve().parent
TOOLS = TESTS.parent / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TESTS))
import build_public  # noqa: E402
import feeds  # noqa: E402
import prepare_release_packet  # noqa: E402
from test_post_poem import make_private  # noqa: E402

ATOM = "{http://www.w3.org/2005/Atom}"
SM = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
BASE = "https://versforms.pages.dev"
RELEASED = ("p001", "p003")
UNRELEASED = ("p002", "p004", "p006", "p007")
PAGES = ("pg1", "pg2", "pg3", "diary53", "diary54", "pg5")


def card(vf, pieces, related):
    return {"id": vf, "scan": {"src": "img/i/x.jpg", "width": 8, "height": 8}, "alt": "scan of a handwritten notebook page, " + vf,
            "editions": [], "card": [
                {"domain": "object", "rows": [["domain", "object"], ["id", vf], ["class", "manuscript page"]]},
                {"domain": "text", "rows": [["domain", "text"], ["piece", pieces], ["genre", "poem"], ["related", related], ["lines", "3"]]},
                {"domain": "state", "rows": [["domain", "state"], ["confirmed", "3/3"]]}]}


def make_fixture(root, public=RELEASED):
    make_private(root, extra_public=public)
    root = Path(root)
    vf = {pg: "vf-%04d" % (i + 1) for i, pg in enumerate(PAGES)}
    ids = {v: {"kind": "page", "native": pg, "href": f"/#read-{pg}"} for pg, v in vf.items()}
    j = json.loads((root / "site/data/j.json").read_text())
    for pc in j["pieces"]:
        ids["vf-" + pc["id"]] = {"kind": "piece", "native": pc["id"], "href": f"/#piece/{pc['id']}/{pc['V'][pc['top']]['id']}"}
    (root / "site/data/ids.json").write_text(json.dumps({"_doc": "fixture", "scheme": "vf-1", "ids": ids}))
    cards = {
        "pg1": card(vf["pg1"], "p001 p004 x-pg1", f"{vf['pg2']} {vf['diary53']}"),
        "pg2": card(vf["pg2"], "p001 p002", vf["pg1"]),
        "pg3": card(vf["pg3"], "p003", "null"),
        "diary53": card(vf["diary53"], "p006", vf["diary54"]),
    }
    (root / "site/data/cards.json").write_text(json.dumps({"_doc": "fixture", "generator": "build-edition/1", "pages": cards}))
    review = json.loads((root / "studio/data/review.json").read_text())
    review["flagged"] = [{"key": "vis-diary53", "page": "diary53", "spread": False},
                         {"key": "vis-pg1", "page": "pg1", "spread": False}]
    (root / "studio/data/review.json").write_text(json.dumps(review))
    (root / "release/schedule.json").write_text(json.dumps({"_timezone": "America/New_York", "p006": "2026-11-21"}))
    (root / "release/schedule-log.json").write_text(json.dumps({"published": {
        "p001": {"due_date": "2026-11-20", "published_on": "2026-11-20"},
        "p006": {"due_date": "2026-11-21", "published_on": "2026-11-21"}}}))
    (root / "studio/data/poem-records.json").write_text(json.dumps({"pieces": [
        {"id": "p001", "exposures": [
            {"type": "site", "date": "2026-11-05", "target": "staging"},
            {"type": "site", "date": "2026-11-06", "target": "production"}]},
        {"id": "p003", "exposures": [{"type": "site", "date": "2026-11-01", "target": "staging"}]},
        {"id": "p006", "exposures": [{"type": "site", "date": "2026-11-02", "target": "production"}]},
    ]}))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="feeds-"))
        self.root = self.tmp / "private"
        make_fixture(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def build(self, out="pub", want=None, **kw):
        out = self.tmp / out
        want = list(RELEASED if want is None else want)
        res = build_public.build(out, want, site=self.root / "site", rename_fonts=False, **kw)
        return out, res


class BuildHookTests(Base):
    def test_build_writes_both_files_with_only_released_pieces(self):
        out, res = self.build()
        feed, smap = (out / "feed.xml").read_text(), (out / "sitemap.xml").read_text()
        for pid in UNRELEASED:
            self.assertNotIn(pid, feed)
            self.assertNotIn(pid, smap)
        self.assertNotIn("SENTINEL", feed + smap)  # no poem text, and no unreleased piece's text
        self.assertNotIn("mach-", feed + smap)
        self.assertNotIn("x-pg1", feed)  # an other-lines item on a shared page is not a released piece
        self.assertEqual(res["feed"], {"pieces": ["p001", "p003"], "dated": 1, "undated": ["p003"]})

    def test_sitemap_lists_every_released_piece_at_its_stable_address(self):
        out, _ = self.build()
        urls = ET.parse(out / "sitemap.xml").getroot().findall(SM + "url")
        got = [(u.findtext(SM + "loc"), u.findtext(SM + "lastmod")) for u in urls]
        self.assertEqual(got, [(BASE + "/#piece/p001/p001-1", "2026-11-06"), (BASE + "/#piece/p003/p003-0", None)])
        # the address is the registry's for the piece, and it opens on the public build's data
        reg = json.loads((self.root / "site/data/ids.json").read_text())["ids"]
        self.assertEqual(BASE + reg["vf-p001"]["href"], got[0][0])
        pub = json.loads((out / "data/j.json").read_text())
        p001 = next(p for p in pub["pieces"] if p["id"] == "p001")
        self.assertEqual(p001["V"][p001["top"]]["id"], "p001-1")

    def test_feed_entry_carries_identifier_address_release_date_and_card(self):
        out, _ = self.build()
        feed = ET.parse(out / "feed.xml").getroot()
        self.assertEqual(feed.tag, ATOM + "feed")
        self.assertEqual(feed.findtext(ATOM + "updated"), "2026-11-06T00:00:00-05:00")
        self.assertIsNotNone(feed.find(ATOM + "author/" + ATOM + "name"))
        entries = feed.findall(ATOM + "entry")
        self.assertEqual(len(entries), 1)
        e = entries[0]
        self.assertEqual(e.findtext(ATOM + "id"), BASE + "/id/vf-p001")
        self.assertEqual(e.findtext(ATOM + "title"), "vf-p001")
        self.assertEqual(e.find(ATOM + "link").get("href"), BASE + "/#piece/p001/p001-1")
        # earliest recorded date wins: production exposure 2026-11-06 before the ledger's 2026-11-20;
        # the staging exposure on 2026-11-05 is not a release
        self.assertEqual(e.findtext(ATOM + "published"), "2026-11-06T00:00:00-05:00")
        self.assertEqual(e.findtext(ATOM + "updated"), "2026-11-06T00:00:00-05:00")
        x = "{http://www.w3.org/1999/xhtml}"
        sections = e.find(ATOM + "content").find(x + "div").findall(x + "section")
        self.assertEqual([s.findtext(x + "h2") for s in sections], ["vf-0001", "vf-0002"])  # pg1 (V0), pg2 (V1)
        rows = {}
        for dl in sections[0].findall(x + "dl"):
            ks, vs = [t.text for t in dl.findall(x + "dt")], [t.text for t in dl.findall(x + "dd")]
            rows[dl.get("class")] = dict(zip(ks, vs))
        self.assertEqual(rows["text"]["piece"], "p001")  # p004 and x-pg1 removed
        self.assertEqual(rows["text"]["related"], "vf-0002")  # diary53 (unreleased) removed
        self.assertEqual(rows["object"]["id"], "vf-0001")
        self.assertEqual(rows["state"]["confirmed"], "3/3")

    def test_dated_but_unreleased_and_flagged_pieces_stay_out(self):
        out, _ = self.build()
        text = (out / "feed.xml").read_text() + (out / "sitemap.xml").read_text()
        self.assertNotIn("vf-p006", text)
        self.assertNotIn("2026-11-02", text)  # p006's production date
        self.assertNotIn("2026-11-21", text)  # p006's ledger date
        self.assertNotIn("vf-0004", text)  # diary53, the flagged page of unreleased p006

    def test_same_input_same_bytes(self):
        a, _ = self.build("a")
        b, _ = self.build("b")
        for name in ("feed.xml", "sitemap.xml"):
            self.assertEqual((a / name).read_bytes(), (b / name).read_bytes())

    def test_rebuild_follows_the_release_list(self):
        out, _ = self.build()
        out, res = self.build(want=["p003"])
        self.assertNotIn("p001", (out / "sitemap.xml").read_text())
        self.assertNotIn("p001", (out / "feed.xml").read_text())
        self.assertEqual(res["feed"]["pieces"], ["p003"])
        # no dated entry: a fixed <updated>, and no entries
        feed = ET.parse(out / "feed.xml").getroot()
        self.assertEqual(feed.findall(ATOM + "entry"), [])
        self.assertEqual(feed.findtext(ATOM + "updated"), "1970-01-01T00:00:00+00:00")

    def test_empty_release_writes_no_feed(self):
        out, res = self.build(want=[])
        self.assertFalse((out / "feed.xml").exists())
        self.assertFalse((out / "sitemap.xml").exists())
        self.assertIsNone(res["feed"])

    def test_base_url_is_configurable(self):
        out, _ = self.build(feed_base="https://example.test/")
        self.assertIn("<loc>https://example.test/#piece/p001/p001-1</loc>", (out / "sitemap.xml").read_text())

    def test_release_packet_expects_the_two_files(self):
        class Src:
            site = self.root / "site"
            jpages = {}
        names = prepare_release_packet.expected_files(Src, {"pages": [], "feed": {"pieces": []}})
        self.assertTrue({"feed.xml", "sitemap.xml"} <= names)
        self.assertFalse({"feed.xml", "sitemap.xml"} & prepare_release_packet.expected_files(Src, {"pages": []}))


class ToolTests(Base):
    def test_cli_rewrites_the_same_bytes(self):
        out, _ = self.build()
        before = {n: (out / n).read_bytes() for n in ("feed.xml", "sitemap.xml")}
        (out / "feed.xml").unlink()
        self.assertEqual(feeds.main([str(out), "--root", str(self.root)]), 0)
        for n, b in before.items():
            self.assertEqual((out / n).read_bytes(), b)

    def test_cli_refuses_a_directory_without_data(self):
        (self.tmp / "empty").mkdir()
        self.assertEqual(feeds.main([str(self.tmp / "empty"), "--root", str(self.root)]), 2)

    def test_release_dates_read_only_asked_pieces_and_earliest_wins(self):
        self.assertEqual(feeds.release_dates(self.root, ["p001", "p003"]), {"p001": "2026-11-06"})
        self.assertEqual(feeds.release_dates(self.root, ["p006"]), {"p006": "2026-11-02"})

    def test_the_publication_in_progress_dates_its_piece(self):
        # schedule_publish passes the date of the run it is making: the piece published now is
        # in the feed of the build that publishes it (#306); a recorded earlier date still wins.
        from unittest import mock
        env = {"VERSFORMS_PUBLICATION_PIECE": "p003", "VERSFORMS_PUBLICATION_DATE": "2026-12-01"}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(feeds.release_dates(self.root, ["p001", "p003"]),
                             {"p001": "2026-11-06", "p003": "2026-12-01"})
            self.assertEqual(feeds.release_dates(self.root, ["p001"]), {"p001": "2026-11-06"})
        with mock.patch.dict(os.environ, dict(env, VERSFORMS_PUBLICATION_PIECE="p001")):
            self.assertEqual(feeds.release_dates(self.root, ["p001"]), {"p001": "2026-11-06"})
        with mock.patch.dict(os.environ, dict(env, VERSFORMS_PUBLICATION_DATE="2026-02-30")):
            with self.assertRaises(feeds.FeedError):
                feeds.release_dates(self.root, ["p003"])
        self.assertEqual(feeds.release_dates(self.root, ["p003"]), {})

    def test_a_bad_recorded_date_is_refused(self):
        (self.root / "studio/data/poem-records.json").write_text(json.dumps({"pieces": [
            {"id": "p001", "exposures": [{"date": "2026-13-40", "target": "production"}]}]}))
        with self.assertRaises(feeds.FeedError):
            feeds.release_dates(self.root, ["p001"])

    def test_timezone_defaults_and_unknown_zone_is_refused(self):
        (self.root / "release/schedule.json").unlink()
        self.assertEqual(feeds.timezone_of(self.root), "America/New_York")
        (self.root / "release/schedule.json").write_text(json.dumps({"_timezone": "Europe/Paris"}))
        self.assertEqual(feeds.timezone_of(self.root), "Europe/Paris")
        (self.root / "release/schedule.json").write_text(json.dumps({"_timezone": "Nowhere/Nothing"}))
        with self.assertRaises(Exception):
            feeds.timezone_of(self.root)

    def test_identifier_falls_back_to_the_scheme_without_a_registry(self):
        items = feeds.entries({"pieces": [{"id": "p009", "top": 0, "V": [{"id": "p009-0", "P": [["pgX", [0]]]}]}],
                               "pages": [{"id": "pgX"}]}, {}, {"p009": "2026-01-02"}, {})
        self.assertEqual(items[0]["vf"], "vf-p009")
        self.assertEqual(items[0]["href"], "/#piece/p009/p009-0")
        self.assertEqual(items[0]["cards"], [])
        self.assertIn("<published>2026-01-02T00:00:00+01:00</published>", feeds.atom(items, BASE, "Europe/Paris"))

    def test_markup_in_values_is_escaped(self):
        items = [{"piece": "p1", "vf": "vf-p001", "href": "/#piece/p1/a&b", "date": "2026-01-01",
                  "cards": [{"page": "pg", "id": "vf-0001", "card": [{"domain": "x", "rows": [["k<", "v&<>"]]}]}]}]
        ET.fromstring(feeds.atom(items, BASE, "UTC"))
        ET.fromstring(feeds.sitemap(items, BASE))


if __name__ == "__main__":
    unittest.main()
