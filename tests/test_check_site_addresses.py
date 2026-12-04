"""tools/check_site_addresses.py against the fixture site in tests/fixtures/site_addresses/.

The fixture passes; each broken variant (copied to a temporary folder) must fail
with the named problem. The real repository must pass too.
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
FIXTURE = ROOT / "tests" / "fixtures" / "site_addresses"
sys.path.insert(0, str(ROOT / "tools"))
import check_site_addresses as csa  # noqa: E402


class FixtureCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        shutil.copytree(FIXTURE / "site", self.root / "site")

    def tearDown(self):
        self._tmp.cleanup()

    def edit_json(self, rel, fn):
        p = self.root / "site" / rel
        data = json.loads(p.read_text())
        fn(data)
        p.write_text(json.dumps(data))

    def problems(self):
        return csa.check(self.root)

    def main(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = csa.main(["--root", str(self.root)])
        return code, out.getvalue()


class PassingInputs(FixtureCase):
    def test_fixture_is_clean(self):
        self.assertEqual(self.problems(), [])

    def test_main_prints_ok_and_exits_zero(self):
        self.assertEqual(self.main(), (0, "OK\n"))

    def test_output_is_deterministic(self):
        self.assertEqual(self.main(), self.main())

    def test_real_repository_passes(self):
        self.assertEqual(csa.check(ROOT), [])

    def test_address_opens_known_forms(self):
        data = csa.SiteData(self.root)
        self.assertEqual(csa.address_opens("/", data), ("root", None))
        self.assertEqual(csa.address_opens("/#read-diary1", data), ("page", "diary1"))
        self.assertEqual(csa.address_opens("/#study-diary1-1-0", data), ("page", "diary1"))
        self.assertEqual(csa.address_opens("/#piece/p001/p001-diary1-0", data), ("page", "diary1"))
        self.assertEqual(csa.address_opens("/#p1", data), ("page", "diary1"))
        self.assertEqual(csa.address_opens("/#lines", data), ("canvas", None))

    def test_typeset_version_opens_its_own_page(self):
        data = csa.SiteData(self.root)
        self.assertEqual(csa.address_opens("/#piece/p003/p003-typeset", data), ("page", "render-p003-typeset"))

    def test_piece_number_and_pool(self):
        data = csa.SiteData(self.root)
        self.assertEqual(csa.piece_num("p001", data), 1)
        self.assertEqual(csa.piece_num("p003", data), 3)
        self.assertIsNone(csa.piece_num("zzz", data))
        self.assertEqual(csa.id_for_number(2, data), "p002")
        self.assertEqual(csa.id_for_number(40, data), "p040")
        self.assertEqual(csa.pool_of_id("p001", data), "series")
        self.assertEqual(csa.pool_of_id("nope", data), "unsorted")

    def test_forward_address(self):
        addrs = {"/#read-old": {"to": "/#read-diary1"}}
        self.assertEqual(csa.forward_address("/#read-old", addrs), "/#read-diary1")
        self.assertEqual(csa.forward_address("/#READ-OLD", addrs), "/#read-diary1")
        self.assertEqual(csa.forward_address("/#read-old-1-0", addrs), "/#read-diary1-1-0")
        self.assertEqual(csa.forward_address("/#read-other", addrs), "/#read-other")
        self.assertEqual(csa.forward_address("/#p001", {"/#p001": {"to": "/#read-x"}}), "/#p001")
        self.assertEqual(csa.forward_address("/#read-old", None), "/#read-old")


class FailingInputs(FixtureCase):
    def assert_fails(self, needle):
        code, out = self.main()
        self.assertEqual(code, 1, out)
        self.assertIn(needle, out)

    def test_missing_reader_data(self):
        (self.root / "site" / "data" / "j.json").unlink()
        self.assertTrue(self.problems()[0].startswith("DATA "))
        self.assert_fails("DATA ")

    def test_shipped_address_that_no_longer_opens(self):
        self.edit_json("data/redirects.json", lambda d: d["addresses"].update({"/#read-old": {"to": "/#read-ghost"}}))
        self.assert_fails("SHIPPED /#read-old: target /#read-ghost no longer opens")

    def test_redirect_with_bad_target(self):
        self.edit_json("data/redirects.json", lambda d: d["addresses"].update({"/#read-x": {"to": "nowhere"}}))
        self.assert_fails("REDIRECT /#read-x: bad target 'nowhere'")

    def test_study_focus_outside_the_page(self):
        self.edit_json("data/redirects.json", lambda d: d["addresses"].update({"/#study-diary1-9-9": {"to": "/#study-diary1-9-9"}}))
        self.assert_fails("SHIPPED /#study-diary1-9-9")

    def test_registry_entry_without_address(self):
        self.edit_json("data/ids.json", lambda d: d["ids"].update({"vf-9": {"kind": "page"}}))
        self.assert_fails("IDS vf-9: no address in the reader data")

    def test_registry_address_that_does_not_open(self):
        self.edit_json("data/ids.json", lambda d: d["ids"].update({"vf-9": {"kind": "page", "href": "/#read-ghost"}}))
        self.assert_fails("IDS vf-9: address /#read-ghost does not open")

    def test_two_pieces_share_an_address(self):
        self.edit_json("data/ids.json", lambda d: d["ids"].update(
            {"vf-p001b": {"kind": "piece", "href": "/#piece/p001/p001-diary1-0"}}))
        self.assert_fails("share address /#piece/p001/p001-diary1-0")

    def test_p_number_of_a_non_series_piece_does_not_open(self):
        data = csa.SiteData(self.root)
        self.assertIsNone(csa.address_opens("/#p2", data))

    def test_link_to_missing_file(self):
        (self.root / "site" / "img" / "p" / "diary1.jpg").unlink()
        self.assert_fails("target missing: img/p/diary1.jpg")

    def test_link_to_missing_anchor(self):
        p = self.root / "site" / "index.html"
        p.write_text(p.read_text().replace('<div id="top"></div>', ""))
        self.assert_fails("has no anchor 'top'")

    def test_navigation_link_that_does_not_open(self):
        p = self.root / "site" / "index.html"
        p.write_text(p.read_text().replace('href="#read-diary1"', 'href="#read-ghost"'))
        self.assert_fails("'#read-ghost' does not open")

    def test_missing_index_page(self):
        (self.root / "site" / "index.html").unlink()
        self.assertTrue(any(p.startswith("DATA ") or "missing" in p for p in self.problems()))


if __name__ == "__main__":
    unittest.main()
