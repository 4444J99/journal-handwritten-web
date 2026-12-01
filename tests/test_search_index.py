"""The reader's search index (tools/search_index.py, journal-handwritten-web #258).

The index may hold only verified readings of published lines and the fields of posted cards:
nothing the data the reader is served does not hold. No poem text is written in this file; lines
are read from site/data/j.json at run time.
"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_public  # noqa: E402
import search_index as si  # noqa: E402


def load(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


class Inputs:
    data = load("site/data/j.json")
    reviews = dict(load("source/canonical.json")["reviews"]["current"])
    pools = load("site/data/pools.json")["pools"]


def shown_lines(data):
    """{(page, block, line): the text the reader shows} for every line of the data."""
    acc = data.get("acceptedReadings") or {}
    out = {}
    for p in data["pages"]:
        for bi, b in enumerate(p["B"]):
            for li, text in enumerate(b.get("L") or []):
                lid = si.line_id(p, bi, li)
                out[(p["id"], bi, li)] = acc[lid] if isinstance(acc.get(lid), str) else text
    return out


class Committed(unittest.TestCase):
    def test_committed_index_is_a_fresh_build(self):
        self.assertEqual(si.main(["--check"]), 0, "run python3 tools/search_index.py --write")

    def test_deterministic(self):
        self.assertEqual(si.text(si.site_index()), si.text(si.site_index()))

    def test_format(self):
        doc = load("site/data/search.json")
        self.assertEqual(doc["format"], si.FORMAT)
        self.assertEqual(doc["version"], si.VERSION)
        self.assertTrue(doc["entries"], "the verified lines of the reader data are indexed")


class OnlyWhatTheDataHolds(unittest.TestCase):
    """Every entry of the committed index is a verified, published line of site/data/j.json, or a
    field of a posted card."""

    def setUp(self):
        self.doc = load("site/data/search.json")
        self.shown = shown_lines(Inputs.data)
        self.owned = si.published_blocks(Inputs.data, Inputs.pools)
        self.pages = {p["id"]: p for p in Inputs.data["pages"]}

    def test_lines_are_published_shown_and_verified(self):
        lines = [e for e in self.doc["entries"] if e["k"] == "line"]
        self.assertTrue(lines)
        for e in lines:
            key = (e["page"], e["b"], e["l"])
            self.assertIn((e["page"], e["b"]), self.owned, e["a"])
            self.assertEqual(self.owned[(e["page"], e["b"])], e["piece"])
            shown = self.shown[key]
            self.assertEqual(e["t"], si.search_text(shown), e["a"])
            lid = si.line_id(self.pages[e["page"]], e["b"], e["l"])
            original = self.pages[e["page"]]["B"][e["b"]]["L"][e["l"]]
            self.assertEqual(si.verified_reading(Inputs.reviews.get(lid), original), shown, e["a"])
            self.assertEqual(e["a"], f"#study-{e['page']}-{e['b']}-{e['l']}")

    def test_no_unreviewed_line_is_indexed(self):
        indexed = {(e["page"], e["b"], e["l"]) for e in self.doc["entries"] if e["k"] == "line"}
        for (page, bi, li) in indexed:
            self.assertIn(si.line_id(self.pages[page], bi, li), Inputs.reviews)
        unreviewed = [k for k in self.shown if si.line_id(self.pages[k[0]], k[1], k[2]) not in Inputs.reviews]
        self.assertTrue(unreviewed)
        self.assertFalse(indexed & set(unreviewed))

    def test_cards_only_for_posted_pages(self):
        posted = load("release/facsimile/posted.json").get("posted") or {}
        for e in self.doc["entries"]:
            if e["k"] == "card":
                self.assertIn(e["page"], posted)
                self.assertIn(e["page"], self.pages)


class Rules(unittest.TestCase):
    """The rules on small changes to the real inputs."""

    def entries(self, data=None, reviews=None, pools=None, posted=None):
        return si.build(data or Inputs.data, Inputs.reviews if reviews is None else reviews, posted or {},
                        pools=Inputs.pools if pools is None else pools)["entries"]

    def first(self):
        e = next(e for e in self.entries() if e["k"] == "line")
        page = next(p for p in Inputs.data["pages"] if p["id"] == e["page"])
        return e, si.line_id(page, e["b"], e["l"])

    def test_no_review_no_entry(self):
        self.assertEqual([e for e in self.entries(reviews={}) if e["k"] == "line"], [])

    def test_stale_review_is_not_verification(self):
        e, lid = self.first()
        reviews = copy.deepcopy(Inputs.reviews)
        reviews[lid]["original"] = reviews[lid]["original"] + " x"
        self.assertNotIn(e["a"], [x["a"] for x in self.entries(reviews=reviews)])

    def test_unsettled_review_is_not_verification(self):
        e, lid = self.first()
        for change in ({"status": "flagged"}, {"status": "corrected", "text": "[[?]]"},
                       {"status": "corrected", "text": "[[? a guess]]"}):
            reviews = copy.deepcopy(Inputs.reviews)
            reviews[lid].update(change)
            self.assertNotIn(e["a"], [x["a"] for x in self.entries(reviews=reviews)], change)

    def test_a_correction_the_reader_does_not_show_is_left_out(self):
        e, lid = self.first()
        reviews = copy.deepcopy(Inputs.reviews)
        reviews[lid] = dict(reviews[lid], status="corrected", text=reviews[lid]["original"] + " y")
        self.assertNotIn(e["a"], [x["a"] for x in self.entries(reviews=reviews)])

    def test_withheld_piece_is_left_out(self):
        e, _ = self.first()
        pools = dict(Inputs.pools)
        for pool in ("reserve", "archive"):
            pools[e["piece"]] = {"pool": pool}
            self.assertFalse([x for x in self.entries(pools=pools) if x.get("piece") == e["piece"]], pool)

    def test_unpublished_blocks_are_left_out(self):
        e, _ = self.first()
        data = copy.deepcopy(Inputs.data)
        data["pieces"] = [p for p in data["pieces"] if p["id"] != e["piece"]]
        self.assertFalse([x for x in self.entries(data=data) if x["page"] == e["page"] and x["b"] == e["b"]])
        data = copy.deepcopy(Inputs.data)
        page = next(p for p in data["pages"] if p["id"] == e["page"])
        page["B"][e["b"]]["t"] = 4  # a quotation block is withheld
        self.assertNotIn(e["a"], [x["a"] for x in self.entries(data=data)])
        page["B"][e["b"]]["t"] = 0
        page["B"][e["b"]]["L"] = []  # an emptied block (the public build's unpublished blocks)
        self.assertNotIn(e["a"], [x["a"] for x in self.entries(data=data)])

    def test_posted_card_fields(self):
        import facsimile_post as fp
        from PIL import Image
        cards = [x for x in self.entries(posted={"diary1": "2026-12-02"}) if x["k"] == "card"]
        self.assertTrue(cards)
        inp = fp.Inputs(ROOT)
        scan = inp.scan_path("diary1")
        with Image.open(scan) as im:
            card = fp.build_card(inp, "diary1", "2026-12-02", scan.read_bytes(), im.convert("RGB"))
        want = [(f"{d}.{k}", v) for d in fp.DOMAINS for k, v in card[d]
                if k != "domain" and v != "null" and len(v.strip()) >= si.MIN_QUERY]
        self.assertEqual([(x["f"], x["t"]) for x in cards], want)
        # a value shorter than the shortest query the reader runs is left out: it could never be found
        self.assertTrue(any(len(v.strip()) < si.MIN_QUERY for d in fp.DOMAINS for _, v in card[d]))
        self.assertFalse([x for x in cards if len(x["t"].strip()) < si.MIN_QUERY])
        self.assertTrue(all(x["page"] == "diary1" and x["a"] == "#read-diary1" and x["id"] == inp.vf("diary1")
                            for x in cards))
        # a posted page the data does not carry gives no card
        data = copy.deepcopy(Inputs.data)
        data["pages"] = [p for p in data["pages"] if p["id"] != "diary1"]
        self.assertFalse([x for x in self.entries(data=data, posted={"diary1": "2026-12-02"}) if x["k"] == "card"])

    def test_search_text_keeps_struck_and_inserted_words(self):
        self.assertEqual(si.search_text("a [[struck: b]] c [[ins: d]]"), "a b c d")
        self.assertEqual(si.search_text("  a   b "), "a b")


class PublicBuild(unittest.TestCase):
    """tools/build_public.py writes the index of the data it publishes, and nothing more."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.pieces = sorted({e["piece"] for e in load("site/data/search.json")["entries"] if e["k"] == "line"})
        cls.res = build_public.build(cls.out / "one", cls.pieces[:1], rename_fonts=False)
        other = next(p["id"] for p in Inputs.data["pieces"] if p["id"] not in cls.pieces)
        cls.res_other = build_public.build(cls.out / "other", [other], rename_fonts=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_index_and_module_are_written(self):
        self.assertIn("search-layer.mjs", build_public.READER_ASSETS)
        self.assertTrue((self.out / "one" / "search-layer.mjs").is_file())
        doc = json.loads((self.out / "one" / "data" / "search.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], si.FORMAT)
        self.assertEqual(self.res["search"], len(doc["entries"]))
        self.assertTrue(doc["entries"])

    def test_index_holds_nothing_the_public_data_does_not(self):
        for name in ("one", "other"):
            pub = json.loads((self.out / name / "data" / "j.json").read_text(encoding="utf-8"))
            doc = json.loads((self.out / name / "data" / "search.json").read_text(encoding="utf-8"))
            shown = shown_lines(pub)
            pages = {p["id"] for p in pub["pages"]}
            pieces = {p["id"] for p in pub["pieces"]}
            for e in doc["entries"]:
                self.assertIn(e["page"], pages)
                if e["k"] == "line":
                    self.assertIn(e["piece"], pieces)
                    self.assertEqual(e["t"], si.search_text(shown[(e["page"], e["b"], e["l"])]))
                    self.assertTrue(pub["pages"][[p["id"] for p in pub["pages"]].index(e["page"])]["B"][e["b"]]["L"])

    def test_unreleased_pieces_stay_out(self):
        doc = json.loads((self.out / "other" / "data" / "search.json").read_text(encoding="utf-8"))
        self.assertFalse([e for e in doc["entries"] if e.get("piece") in self.pieces])

    def test_release_packet_whitelist_names_the_index(self):
        from types import SimpleNamespace
        import prepare_release_packet
        src = SimpleNamespace(site=ROOT / "site", jpages={})
        names = prepare_release_packet.expected_files(src, {"pages": [], "search": 3})
        self.assertIn("data/search.json", names)
        self.assertIn("search-layer.mjs", names)
        self.assertNotIn("data/search.json", prepare_release_packet.expected_files(src, {"pages": []}))


class Reader(unittest.TestCase):
    def test_reader_searches_the_index_only(self):
        html = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        self.assertIn('import("./search-layer.mjs")', html)
        self.assertIn('fetch("data/search.json"', html)
        self.assertNotIn("buildIndex", html)
        self.assertNotIn("IDX", html)


if __name__ == "__main__":
    unittest.main()
