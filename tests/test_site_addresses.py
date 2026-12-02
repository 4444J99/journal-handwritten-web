"""tools/check_site_addresses.py must catch broken links and stable addresses.

Each test builds a tiny repository in a temporary folder (a copy of the script
plus the minimum site/ data it needs) so nothing under the real site/ is
touched.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REAL_CHECK = Path(os.environ.get("SITE_ADDRESSES_PY")
                  or Path(__file__).resolve().parent.parent / "tools" / "check_site_addresses.py")

PAGES = [{"id": "diary1", "B": [{"L": ["x", "y"]}]}]
PIECES = [{"id": "p001", "top": 0, "V": [{"id": "p001-diary1-0", "s": "j", "P": [["diary1", [0]]]}]}]
J_JSON = {"pages": PAGES, "pieces": PIECES, "atlas": []}
IDS_JSON = {"_doc": "test registry", "scheme": "vf-1", "ids": {
    "vf-0001": {"kind": "page", "native": "diary1", "href": "/#read-diary1"},
    "vf-p001": {"kind": "piece", "native": "p001",
                "href": "/#piece/p001/p001-diary1-0"},
    "vf-p001.1": {"kind": "version", "native": "p001-diary1-0",
                  "piece": "vf-p001", "href": "/#piece/p001/p001-diary1-0"},
}}
REDIRECTS_JSON = {"_doc": "test address list", "scheme": "vf-1", "addresses": {
    "/": {"to": "/"},
    "/#p001": {"id": "vf-p001", "to": "/#piece/p001/p001-diary1-0"},
    "/#read-diary1": {"id": "vf-0001", "to": "/#read-diary1"},
    "/#words-diary1": {"id": "vf-0001", "to": "/#words-diary1"},
    "/id/vf-0001": {"id": "vf-0001", "to": "/#read-diary1"},
}}
INDEX_HTML = ("<html><body>"
              "<a href=\"#read-diary1\">go</a>"
              "<svg><use href=\"#anchor\"/></svg>"
              "<div id=\"anchor\"></div>"
              "<img src=\"img/p/diary1.jpg\"/></body></html>")


class SiteAddressesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "tools").mkdir()
        shutil.copy2(REAL_CHECK, self.root / "tools" / "check_site_addresses.py")
        (self.root / "site" / "data").mkdir(parents=True)
        (self.root / "site" / "img" / "p").mkdir(parents=True)
        (self.root / "site" / "data" / "j.json").write_text(json.dumps(J_JSON))
        (self.root / "site" / "data" / "ids.json").write_text(json.dumps(IDS_JSON))
        (self.root / "site" / "data" / "redirects.json").write_text(json.dumps(REDIRECTS_JSON))
        (self.root / "site" / "index.html").write_text(INDEX_HTML)
        (self.root / "site" / "img" / "p" / "diary1.jpg").write_bytes(b"")

    def tearDown(self):
        self._tmp.cleanup()

    def run_check(self, *args):
        return subprocess.run(
            [sys.executable, str(self.root / "tools" / "check_site_addresses.py"),
             "--root", str(self.root), *args],
            cwd=str(self.root), capture_output=True, text=True,
        )

    def write_json(self, rel, text):
        (self.root / rel).write_text(text)

    def test_clean_tree_passes(self):
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout, "OK\n")

    def test_deterministic_output(self):
        r1 = self.run_check()
        r2 = self.run_check()
        self.assertEqual(r1.stdout, r2.stdout)
        self.assertEqual(r1.stdout, "OK\n")

    def test_case_is_ignored_for_page_addresses(self):
        self.write_json("site/data/redirects.json", json.dumps({**REDIRECTS_JSON,
            "addresses": {**REDIRECTS_JSON["addresses"], "/#READ-DIARY1": {"to": "/#read-diary1"}}}))
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_number_address_opens_its_piece(self):
        self.write_json("site/data/redirects.json", json.dumps({**REDIRECTS_JSON,
            "addresses": {**REDIRECTS_JSON["addresses"], "/#p1": {"to": "/#p1"}}}))
        r = self.run_check()
        # /#p1 is both an address and its own target; it names piece p001.
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_study_focus_that_no_longer_fits_fails(self):
        self.write_json("site/data/redirects.json", json.dumps({**REDIRECTS_JSON,
            "addresses": {**REDIRECTS_JSON["addresses"], "/#study-diary1-9-9": {"to": "/#study-diary1-9-9"}}}))
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("SHIPPED /#study-diary1-9-9", r.stdout)

    def test_redirect_target_that_no_longer_opens_fails(self):
        targets = {**REDIRECTS_JSON["addresses"]}
        targets["/#read-diary1"] = {"id": "vf-0001", "to": "/#read-ghost"}
        self.write_json("site/data/redirects.json", json.dumps({"_doc": "x", "scheme": "vf-1", "addresses": targets}))
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("SHIPPED /#read-diary1: target /#read-ghost no longer opens", r.stdout)

    def test_derived_piece_version_without_a_source_page_opens(self):
        pieces = [dict(PIECES[0])]
        pieces[0]["V"] = [{"id": "p001-diary1-0", "render": "photo"}]
        self.write_json("site/data/j.json", json.dumps({"pages": PAGES, "pieces": pieces, "atlas": []}))
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_two_pieces_sharing_one_address_fails(self):
        ids = {**IDS_JSON["ids"]}
        ids["vf-p002"] = {"kind": "piece", "native": "p002",
                          "href": "/#piece/p001/p001-diary1-0"}
        self.write_json("site/data/ids.json", json.dumps({"_doc": "x", "scheme": "vf-1", "ids": ids}))
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("PIECE vf-p002 and vf-p001 share address /#piece/p001/p001-diary1-0", r.stdout)

    def test_internal_link_to_a_missing_file_fails(self):
        html = INDEX_HTML.replace('<img src="img/p/diary1.jpg"/>',
                                  '<img src="img/p/gone.jpg"/><a href="missing.html">x</a>')
        (self.root / "site" / "index.html").write_text(html)
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("target missing: img/p/gone.jpg", r.stdout)
        self.assertIn("target missing: missing.html", r.stdout)

    def test_dangling_fragment_anchor_fails(self):
        html = INDEX_HTML.replace('<a href="#read-diary1">go</a>',
                                  '<a href="#read-diary1">go</a><a href="#nope">x</a>')
        (self.root / "site" / "index.html").write_text(html)
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("#nope' has no anchor", r.stdout)

    def test_external_and_runtime_links_are_not_checked(self):
        html = (INDEX_HTML
                + '<a href="https://example.com/">external</a>'
                + '<a href="${esc(h.a)}">runtime card</a>'
                + '<a href="mailto:a@b.c">mail</a>')
        (self.root / "site" / "index.html").write_text(html)
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_all_html_attribute_quote_styles_are_checked(self):
        (self.root / "site" / "index.html").write_text(INDEX_HTML + "<a href='gone.html'>x</a><img src=lost.jpg>")
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("gone.html", r.stdout)
        self.assertIn("lost.jpg", r.stdout)

    def test_explicit_index_fragment_is_checked(self):
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="index.html#ghost">x</a>')
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("no anchor", r.stdout)

    def test_internal_link_follows_committed_redirect(self):
        redirects = {**REDIRECTS_JSON, "addresses": {**REDIRECTS_JSON["addresses"],
                     "/#read-old": {"to": "/#read-diary1"}}}
        self.write_json("site/data/redirects.json", json.dumps(redirects))
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="#read-old">x</a>')
        self.assertEqual(self.run_check().returncode, 0)

    def test_numbered_link_honors_pool_and_release_number(self):
        self.write_json("site/data/pools.json", json.dumps({"pools": {"p001": {"pool": "reserve", "num": 1}}}))
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="#p1">x</a>')
        self.assertEqual(self.run_check().returncode, 1)

    def test_numbered_link_falls_back_to_piece_id_without_pool_num(self):
        # The reader stamps a pool entry with no num by its pNNN id, so #p1 opens p001.
        self.write_json("site/data/pools.json", json.dumps({"pools": {"p001": {"pool": "series", "order": 1}}}))
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="#p1">x</a>')
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_numbered_link_shared_by_explicit_and_fallback_number_fails(self):
        # p001 falls back to 1 and p009 is stamped 1: the reader calls #p1 ambiguous.
        self.write_json("site/data/pools.json", json.dumps({"pools": {
            "p001": {"pool": "series"}, "p009": {"pool": "series", "num": 1}}}))
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="#p1">x</a>')
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("does not open", r.stdout)

    def with_redirect(self, address, to):
        redirects = {**REDIRECTS_JSON, "addresses": {**REDIRECTS_JSON["addresses"], address: {"to": to}}}
        self.write_json("site/data/redirects.json", json.dumps(redirects))

    def test_numbered_link_is_never_forwarded(self):
        # /#p001 is in the address list, but forwardHash() skips #pNNN so the pool gate runs.
        self.write_json("site/data/pools.json", json.dumps({"pools": {"p001": {"pool": "reserve", "num": 1}}}))
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="#p001">x</a>')
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("'#p001' does not open", r.stdout)

    def test_forwarding_keeps_a_focus_and_ignores_case(self):
        self.with_redirect("/#read-old", "/#read-diary1")
        (self.root / "site" / "index.html").write_text(
            INDEX_HTML + '<a href="#read-old-0-1">x</a><a href="#READ-OLD">y</a>')
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # the kept focus must still fit the forwarded page
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="#read-old-0-9">x</a>')
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("does not open", r.stdout)

    def test_empty_pool_entry_withholds_the_numbered_link(self):
        # the reader's poolOfId reads {} as 'unknown', which is withheld
        self.write_json("site/data/pools.json", json.dumps({"pools": {"p001": {}}}))
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="#p1">x</a>')
        self.assertEqual(self.run_check().returncode, 1)
        self.write_json("site/data/pools.json", json.dumps({"pools": {"p001": None}}))
        self.assertEqual(self.run_check().returncode, 0)

    def test_fragment_on_another_site_file_is_checked(self):
        (self.root / "site" / "other.html").write_text('<html><body><p id="here">x</p></body></html>')
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="other.html#here">x</a>')
        self.assertEqual(self.run_check().returncode, 0)
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="other.html#ghost">x</a>')
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("no anchor 'ghost'", r.stdout)

    def test_dot_slash_index_fragment_is_checked_in_page(self):
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="./index.html#ghost2">x</a>')
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("no anchor 'ghost2'", r.stdout)
        (self.root / "site" / "index.html").write_text(INDEX_HTML + '<a href="./index.html#read-diary1">x</a>')
        self.assertEqual(self.run_check().returncode, 0)

    def test_revision_and_hand_targets_are_checked(self):
        extra = ('<script>const PAL = [{id:"rev-a1"}];\nconst HF = ["diary1"];</script>'
                 '<a href="#rev-a1">r</a><a href="#hand-diary1">h</a>')
        (self.root / "site" / "index.html").write_text(INDEX_HTML + extra)
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for bad in ("#rev-zz", "#hand-diary9", "#rev"):
            (self.root / "site" / "index.html").write_text(INDEX_HTML + extra + f'<a href="{bad}">x</a>')
            r = self.run_check()
            self.assertEqual(r.returncode, 1, bad)
            self.assertIn("does not open", r.stdout)

    def test_address_list_entry_without_a_target_fails(self):
        targets = {**REDIRECTS_JSON["addresses"]}
        targets["/#read-diary1"] = {"id": "vf-0001"}
        self.write_json("site/data/redirects.json", json.dumps({"_doc": "x", "scheme": "vf-1", "addresses": targets}))
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("bad target", r.stdout)


if __name__ == "__main__":
    unittest.main()
