"""Reader facsimile index (journal-handwritten-web #251): site/data/cards.json.

The reader's facsimile view reads only this file, which tools/build_edition.py writes from the
data the build already has: the lighter gate's record checks, build_card's rows and the editions.
"""
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import build_edition as be  # noqa: E402
import facsimile_post as fp  # noqa: E402

CARDS = ROOT / "site" / "data" / "cards.json"


def quiet(fn, *a, **k):
    with redirect_stdout(io.StringIO()):
        return fn(*a, **k)


class CardsIndexTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files, cls.skipped, cls.text = be.build_all(ROOT)
        cls.doc = json.loads(cls.text)
        cls.pages = cls.doc["pages"]
        cls.data = be.Data(ROOT)

    def test_committed_index_is_a_fresh_build(self):
        self.assertTrue(CARDS.is_file(), "run python3 tools/build_edition.py --write")
        self.assertEqual(CARDS.read_text(encoding="utf-8"), self.text,
                         "site/data/cards.json differs from a fresh build: run tools/build_edition.py --write")
        self.assertEqual(be.build_all(ROOT)[2], self.text, "two builds are identical")
        self.assertEqual(quiet(be.main, ["--check"]), 0)

    def test_pages_are_the_packaged_pages_in_notebook_order(self):
        order = self.data.inp.order
        ids = list(self.pages)
        self.assertTrue(ids)
        self.assertEqual(ids, [p for p in order if p in self.pages], "notebook order")
        for pid in order:
            page = self.data.inp.pages[pid]
            sp = (page.get("reader") or {}).get("sp") or {}
            held_flag = pid in self.data.inp.flagged and pid not in self.data.posted
            gated_out = (held_flag or sp.get("s") == "whole spread" or not sp.get("cb")
                         or any(self.data.pool(it["id"]) in fp.gate.BAD_POOLS for it in self.data.inp.items_on(pid)))
            if gated_out:
                self.assertNotIn(pid, self.pages, f"{pid} fails a record check of the lighter gate")
        for pid in set(self.data.inp.flagged) - set(self.data.posted):
            self.assertNotIn(pid, self.pages, "a visibility-flagged page stays held until it is posted")

    def test_identical_scans_are_left_out(self):
        digests = {}
        for pid in self.pages:
            digests.setdefault(fp.sha256_bytes(self.data.inp.scan_path(pid).read_bytes()), []).append(pid)
        self.assertEqual([v for v in digests.values() if len(v) > 1], [])

    def test_card_rows_are_build_card_rows_as_text(self):
        for pid, entry in self.pages.items():
            self.assertEqual([d["domain"] for d in entry["card"]], list(fp.DOMAINS))
            for d in entry["card"]:
                self.assertEqual(tuple(k for k, _ in d["rows"]), fp.CARD_FIELDS[d["domain"]], pid)
                self.assertTrue(all(isinstance(v, str) for _, v in d["rows"]), pid)
            card = be.page_card(self.data, pid)
            self.assertEqual([[list(r) for r in card[d]] for d in fp.DOMAINS], [d["rows"] for d in entry["card"]], pid)
            self.assertEqual(entry["id"], self.data.inp.vf(pid))
            self.assertEqual(dict(entry["card"][0]["rows"])["id"], entry["id"])

    def test_scan_alt_and_editions(self):
        on_page = {}
        for name, _ in self.files.items():
            ed, _why = be.edition_of(self.data, next(p for p in self.data.j["pieces"] if p["id"] == name[:-5]))
            for page_id in ed["pages"]:
                on_page.setdefault(page_id, []).append(ed["piece"])
        for pid, entry in self.pages.items():
            self.assertEqual(entry["scan"]["src"], f"img/i/{pid}.jpg")
            self.assertTrue((ROOT / "site" / entry["scan"]["src"]).is_file())
            self.assertEqual(entry["alt"], f"scan of a handwritten notebook page, {entry['id']}")
            self.assertEqual([e["piece"] for e in entry["editions"]], sorted(on_page.get(pid, [])), pid)
            for e in entry["editions"]:
                self.assertEqual(e["href"], f"edition/{e['piece']}.html")
                self.assertTrue((ROOT / "site" / e["href"]).is_file())
        self.assertTrue(any(e["editions"] for e in self.pages.values()), "at least one page links its edition")

    def test_edition_card_matches_the_index(self):
        """The edition page's card and the reader's card are the same text."""
        import html
        import re
        for name in self.files:
            ed_html = (ROOT / "site" / "edition" / name).read_text(encoding="utf-8")
            for block in re.findall(r'<pre class="card">(.*?)</pre>', ed_html, re.S):
                text = html.unescape(block)
                vf = re.search(r"^id  (\S+)$", text, re.M).group(1)
                entry = next(e for e in self.pages.values() if e["id"] == vf)
                self.assertEqual(text, "\n\n".join("\n".join(f"{k}  {v}" for k, v in d["rows"]) for d in entry["card"]))

    def test_out_without_cards_leaves_the_index_alone(self):
        before = CARDS.read_bytes()
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(quiet(be.main, ["--write", "--out", t]), 0)
            self.assertEqual(CARDS.read_bytes(), before)
            other = Path(t) / "cards.json"
            self.assertEqual(quiet(be.main, ["--write", "--out", t, "--cards", str(other)]), 0)
            self.assertEqual(other.read_text(encoding="utf-8"), self.text)
            other.write_text("{}", encoding="utf-8")
            self.assertEqual(quiet(be.main, ["--check", "--out", t, "--cards", str(other)]), 1)


class PublicBuildTest(unittest.TestCase):
    """tools/build_public.py carries only the released pages' cards, with no edition links."""

    def setUp(self):
        from test_post_poem import make_private, ready_db
        import build_public
        self.build_public = build_public
        self.tmp = Path(tempfile.mkdtemp(prefix="bp-cards-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "private"
        make_private(self.root, extra_public=())
        ready_db(self.tmp / "db", pids=("p001", "p002"), _root=self.root)

    def build(self, out):
        return self.build_public.build(self.tmp / out, ["p001", "p002"], site=self.root / "site",
                                       select={"p001": [1], "p002": [0]}, rename_fonts=False,
                                       pool_db=self.tmp / "db")

    def test_only_released_pages_and_no_edition_links(self):
        first = self.build("first")
        self.assertEqual(first["cards"], 0)
        self.assertFalse((self.tmp / "first" / "data" / "cards.json").exists())
        j = json.loads((self.root / "site" / "data" / "j.json").read_text())
        entry = lambda pid: {"id": "vf-x", "scan": {"src": f"img/i/{pid}.jpg", "width": 1, "height": 1}, "alt": "a",
                             "editions": [{"piece": "p001", "href": "edition/p001.html"}],
                             "card": [{"domain": "object", "rows": [["domain", "object"]]}]}
        all_pages = [p["id"] for p in j["pages"]] + ["not-a-page"]
        (self.root / "site" / "data" / "cards.json").write_text(json.dumps(
            {"_doc": "d", "generator": "g", "pages": {pid: entry(pid) for pid in all_pages}}), encoding="utf-8")
        second = self.build("second")
        out = json.loads((self.tmp / "second" / "data" / "cards.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(out["pages"]), sorted(second["pages"]))
        self.assertEqual(second["cards"], len(second["pages"]))
        self.assertTrue(second["pages"])
        self.assertTrue(all(e["editions"] == [] for e in out["pages"].values()))

    def test_reader_assets_and_release_packet(self):
        from types import SimpleNamespace
        import prepare_release_packet
        self.assertIn("reader-facsimile.mjs", self.build_public.READER_ASSETS)
        src = SimpleNamespace(site=ROOT / "site", jpages={})
        self.assertNotIn("data/cards.json", prepare_release_packet.expected_files(src, {"pages": [], "cards": 0}))
        self.assertIn("data/cards.json", prepare_release_packet.expected_files(src, {"pages": [], "cards": 3}))
        self.assertIn("reader-facsimile.mjs", prepare_release_packet.expected_files(src, {"pages": []}))


class ReaderWiringTest(unittest.TestCase):
    def test_reader_loads_the_module_and_index(self):
        html = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        self.assertIn("import('./reader-facsimile.mjs')", html)
        self.assertIn('id="b-facs"', html)
        mod = (ROOT / "site" / "reader-facsimile.mjs").read_text(encoding="utf-8")
        self.assertIn('url = "data/cards.json"', mod)


if __name__ == "__main__":
    unittest.main()
