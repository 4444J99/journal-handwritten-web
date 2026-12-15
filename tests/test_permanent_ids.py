"""Permanent identifiers and the redirect map (JHW #224, docs/contracts/permanent-ids.md)."""
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import permanent_ids as pid  # noqa: E402


def fake_data(pages, pieces, order=None):
    """A Data with the given pages ({id: block count}) and pieces ({id: [(version id, page, top?)]})."""
    d = pid.Data.__new__(pid.Data)
    d.pages = {p: {"id": p, "B": [{}] * n} for p, n in pages.items()}
    d.page_order = list(order or pages)
    d.j = {"pages": list(d.pages.values()),
           "pieces": [{"id": k, "top": 0, "V": [{"id": v, "s": "j", "P": [[pg, [0]]]} for v, pg in vs]}
                      for k, vs in pieces.items()]}
    d.pieces = {p["id"]: p for p in d.j["pieces"]}
    d.versions = {v["id"]: (p, v) for p in d.j["pieces"] for v in p["V"]}
    return d


def history(rel: Path) -> list[dict]:
    """Every committed version of `rel` (an empty list outside a git checkout or for a new file)."""
    try:
        revs = subprocess.run(["git", "log", "--format=%H", "--", str(rel)], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return []
    out = []
    for rev in revs:
        p = subprocess.run(["git", "show", f"{rev}:{rel.as_posix()}"], cwd=ROOT, capture_output=True, text=True)
        if p.returncode == 0:
            out.append(json.loads(p.stdout))
    return out


class Committed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = pid.Data(ROOT)
        cls.registry = json.loads((ROOT / pid.REGISTRY).read_text())
        cls.redirects = json.loads((ROOT / pid.REDIRECTS).read_text())

    def test_files_match_the_reader_data(self):
        registry, redirects = pid.build(ROOT)
        self.assertEqual(pid.dumps(registry), (ROOT / pid.REGISTRY).read_text(),
                         "site/data/ids.json is out of date: python3 tools/permanent_ids.py --write")
        self.assertEqual(pid.dumps(redirects), (ROOT / pid.REDIRECTS).read_text(),
                         "site/data/redirects.json is out of date: python3 tools/permanent_ids.py --write")

    def test_every_invariant_holds_against_every_earlier_committed_map(self):
        earlier = history(pid.REDIRECTS) + history(pid.REGISTRY)
        self.assertEqual(pid.verify(self.data, self.registry, self.redirects, earlier), [])

    def test_every_page_piece_and_version_has_exactly_one_identifier(self):
        ids = self.registry["ids"]
        kinds = {k: sorted(e["native"] for e in ids.values() if e["kind"] == k and not e.get("forward"))
                 for k in pid.KINDS}
        self.assertEqual(kinds["page"], sorted(self.data.pages))
        self.assertEqual(kinds["scan"], sorted(self.data.scans))
        self.assertEqual(kinds["piece"], sorted(self.data.pieces))
        self.assertEqual(kinds["version"], sorted(self.data.versions))
        for ident in ids:
            self.assertEqual(pid.normalize(ident), ident)
            self.assertIsNotNone(pid.kind_of(ident), ident)

    def test_page_numbers_are_the_card_numbers_already_given_out(self):
        # Before the registry, cards numbered pages by codex order. That numbering is a fixed
        # baseline (the 123 pages of 2026-12-01: diary1, then diary2/2a ... diary63/63a without 6),
        # not the current order, so a page inserted later takes a new number without failing here.
        baseline = ["diary1"] + [f"diary{n}{s}" for n in range(2, 64) if n != 6 for s in ("", "a")]
        self.assertEqual(len(baseline), 123)
        self.assertEqual((baseline[0], baseline[120]), ("diary1", "diary62a"))
        ids = self.registry["ids"]
        for n, page in enumerate(baseline, 1):
            self.assertEqual(ids["vf-%04d" % n]["native"], page)

    def test_scan_numbers_are_the_ones_given_out(self):
        # Fixed baseline of 2026-12-15: diary1 ... diary63 without 6, so the label and the file number
        # differ by one from vf-s06 on. A scan added later takes a new number without failing here.
        ids = self.registry["ids"]
        for n, d in enumerate((d for d in range(1, 64) if d != 6), 1):
            self.assertEqual(ids["vf-s%02d" % n]["native"], f"diary{d}.jpg")
        self.assertEqual(ids["vf-s21"]["pages"], ["vf-0040", "vf-0041"])
        self.assertEqual(ids["vf-s22"]["pages"], ["vf-0042", "vf-0043"])

    def test_every_scanned_page_is_on_exactly_one_scan(self):
        # A page added from a photo has no scan (source_foundation.py ingest-photo: sp is None).
        ids = self.registry["ids"]
        on = [p for e in ids.values() if e["kind"] == "scan" and not e.get("forward") for p in e["pages"]]
        self.assertEqual(sorted(on), sorted(i for i, e in ids.items() if e["kind"] == "page" and not e.get("forward")
                                            and (self.data.pages[e["native"]].get("sp") or {}).get("k")))

    def test_versions_belong_to_their_piece(self):
        ids = self.registry["ids"]
        for ident, e in ids.items():
            if e["kind"] == "version":
                self.assertTrue(ident.startswith(e["piece"] + "."), ident)
                if e.get("forward"):
                    # A forwarded version's native id is gone; it lives on through its replacement,
                    # which verify() already requires the reader to open.
                    self.assertIn(e["forward"], ids)
                    continue
                piece = pid.terminal(ids, e["piece"])["native"]
                self.assertEqual(self.data.versions[e["native"]][0]["id"], piece)

    def test_addresses_given_out_by_hand_are_kept(self):
        a = self.redirects["addresses"]
        self.assertEqual(a["/"], {"to": "/"})
        self.assertEqual(a["/#p001"]["id"], "vf-p001")
        # Owners are fixed history; where they lead now follows the registry (a page may be forwarded).
        ids = self.registry["ids"]
        now = pid.terminal(ids, "vf-0001")["native"]
        self.assertEqual(a["/id/vf-0001"], {"id": "vf-0001", "to": ids["vf-0001"]["href"]})
        self.assertEqual(ids["vf-0001"]["href"], f"/#read-{now}")
        # A page address keeps its view: words and study links do not fall back to the scan.
        for view in ("read", "words", "study"):
            self.assertEqual(a[f"/#{view}-diary1"], {"id": "vf-0001", "to": f"/#{view}-{now}"})

    def test_check_mode_passes_on_the_committed_tree(self):
        self.assertEqual(pid.main(["--root", str(ROOT)]), 0)


class Rules(unittest.TestCase):
    def setUp(self):
        self.data = fake_data({"a1": 2, "a2": 1}, {"p001": [("p001-a1-0", "a1"), ("p001-a2-0", "a2")],
                                                   "p002": [("p002-a2-0", "a2")]})
        self.reg = pid.build_registry(self.data, None)
        self.red = pid.build_redirects(self.data, self.reg, None)

    def test_first_build(self):
        self.assertEqual(list(self.reg["ids"]), ["vf-0001", "vf-0002", "vf-p001", "vf-p002",
                                                 "vf-p001.1", "vf-p001.2", "vf-p002.1"])
        self.assertEqual(self.reg["ids"]["vf-p001"]["href"], "/#piece/p001/p001-a1-0")
        self.assertEqual(self.reg["ids"]["vf-p001.2"]["href"], "/#piece/p001/p001-a2-0")
        self.assertEqual(pid.verify(self.data, self.reg, self.red), [])

    def test_a_page_inserted_earlier_in_the_order_takes_the_next_number(self):
        data = fake_data({"a0": 1, "a1": 2, "a2": 1}, {"p001": [("p001-a1-0", "a1"), ("p001-a2-0", "a2")],
                                                       "p002": [("p002-a2-0", "a2")]})
        reg = pid.build_registry(data, self.reg)
        self.assertEqual(reg["ids"]["vf-0001"]["native"], "a1")
        self.assertEqual(reg["ids"]["vf-0002"]["native"], "a2")
        self.assertEqual(reg["ids"]["vf-0003"]["native"], "a0")

    def test_a_new_version_takes_the_next_number_in_its_piece(self):
        data = fake_data({"a1": 2, "a2": 1}, {"p001": [("p001-a2-1", "a2"), ("p001-a1-0", "a1"), ("p001-a2-0", "a2")],
                                              "p002": [("p002-a2-0", "a2")]})
        reg = pid.build_registry(data, self.reg)
        self.assertEqual(reg["ids"]["vf-p001.3"]["native"], "p001-a2-1")
        self.assertEqual(reg["ids"]["vf-p001.1"]["native"], "p001-a1-0")

    def test_a_vanished_object_is_refused_until_forwarded(self):
        data = fake_data({"a1": 2, "b2": 1}, {"p001": [("p001-a1-0", "a1"), ("p001-b2-0", "b2")],
                                              "p002": [("p002-b2-0", "b2")]})
        with self.assertRaises(pid.Refused):
            pid.build_registry(data, self.reg)
        prior = copy.deepcopy(self.reg)
        prior["ids"]["vf-0002"]["forward"] = "vf-0003"
        prior["ids"]["vf-p001.2"]["forward"] = "vf-p001.3"
        prior["ids"]["vf-p002.1"]["forward"] = "vf-p002.2"
        # The replacements are registered in the same build, so the forwards resolve.
        reg = pid.build_registry(data, prior)
        self.assertEqual(reg["ids"]["vf-0003"]["native"], "b2")
        self.assertEqual(reg["ids"]["vf-0002"]["href"], "/#read-b2")
        self.assertEqual(reg["ids"]["vf-p001.2"]["href"], "/#piece/p001/p001-b2-0")
        red = pid.build_redirects(data, reg, self.red)
        # The old page's addresses keep their owner and now lead to the page that replaced it.
        self.assertEqual(red["addresses"]["/#read-a2"], {"id": "vf-0002", "to": "/#read-b2"})
        self.assertEqual(red["addresses"]["/#words-a2"], {"id": "vf-0002", "to": "/#words-b2"})
        self.assertEqual(red["addresses"]["/#study-a2"], {"id": "vf-0002", "to": "/#study-b2"})
        self.assertEqual(red["addresses"]["/#piece/p001/p001-a2-0"]["to"], "/#piece/p001/p001-b2-0")
        self.assertEqual(red["addresses"]["/#read-b2"]["id"], "vf-0003")
        self.assertEqual(pid.verify(data, reg, red, [self.red, self.reg]), [])

    def test_committed_checks_accept_a_forwarded_version(self):
        data = fake_data({"a1": 2, "a2": 1}, {"p001": [("p001-a1-1", "a1"), ("p001-a2-0", "a2")],
                                              "p002": [("p002-a2-0", "a2")]})
        prior = copy.deepcopy(self.reg)
        prior["ids"]["vf-p001.1"]["forward"] = "vf-p001.3"
        reg = pid.build_registry(data, prior)
        red = pid.build_redirects(data, reg, self.red)
        self.assertEqual(pid.verify(data, reg, red, [self.red, self.reg]), [])
        case = Committed("test_versions_belong_to_their_piece")
        case.registry, case.data = reg, data
        case.test_versions_belong_to_their_piece()

    def test_scan_and_derived_versions_open_like_the_reader(self):
        data = fake_data({"a1": 2}, {"p001": [("p001-a1-0", "a1")]})
        scan = {"id": "p001-scan", "s": "s", "pg": "a1", "P": []}
        typeset = {"id": "p001-type", "s": "t", "render": "typeset", "P": []}
        photo = {"id": "p001-photo", "s": "p", "render": "photo", "P": []}
        bad = {"id": "p001-bad", "s": "s", "pg": "zz", "P": []}
        for v in (scan, typeset, photo):
            self.assertTrue(data.version_opens(v), v["id"])
        self.assertFalse(data.version_opens(bad))
        pc = data.pieces["p001"]
        pc["V"] += [scan, typeset, photo]
        data.versions.update({v["id"]: (pc, v) for v in (scan, typeset, photo)})
        reg = pid.build_registry(data, None)
        red = pid.build_redirects(data, reg, None)
        self.assertEqual(reg["ids"]["vf-p001.2"]["href"], "/#piece/p001/p001-scan")
        self.assertEqual(reg["ids"]["vf-p001.3"]["href"], "/#piece/p001/p001-type")
        self.assertEqual(pid.verify(data, reg, red), [])

    def scanned(self, sheets):
        data = fake_data({p: 1 for ps in sheets.values() for p in ps}, {"p001": [("p001-a1-0", "a1")]})
        for key, ps in sheets.items():
            for p in ps:
                data.pages[p]["sp"] = {"k": key}
        return data

    def test_scans_have_their_own_labels_and_keep_them(self):
        data = self.scanned({"f1.jpg": ["a1"], "f2.jpg": ["a2", "a3"]})
        reg = pid.build_registry(data, None)
        red = pid.build_redirects(data, reg, None)
        self.assertEqual(reg["ids"]["vf-s02"], {"kind": "scan", "native": "f2.jpg", "pages": ["vf-0002", "vf-0003"],
                                                "href": "/#read-a2"})
        self.assertEqual(red["addresses"]["/id/vf-s02"], {"id": "vf-s02", "to": "/#read-a2"})
        self.assertEqual(red["addresses"]["/#read-a2"]["id"], "vf-0002")  # the page still owns its address
        self.assertEqual(pid.verify(data, reg, red), [])
        # A scan inserted before the others takes the next number; nothing is renumbered.
        data = self.scanned({"f0.jpg": ["a0"], "f1.jpg": ["a1"], "f2.jpg": ["a2", "a3"]})
        later = pid.build_registry(data, reg)
        self.assertEqual([later["ids"][f"vf-s0{n}"]["native"] for n in (1, 2, 3)], ["f1.jpg", "f2.jpg", "f0.jpg"])
        self.assertEqual(pid.verify(data, later, pid.build_redirects(data, later, red), [red, reg]), [])
        # Correcting which scan a page was cut from updates the derived list and nothing else.
        moved = self.scanned({"f1.jpg": ["a1", "a2"], "f2.jpg": ["a3"]})
        fixed = pid.build_registry(moved, reg)
        self.assertEqual(fixed["ids"]["vf-s01"]["pages"], ["vf-0001", "vf-0002"])
        self.assertEqual(fixed["ids"]["vf-s02"], {"kind": "scan", "native": "f2.jpg", "pages": ["vf-0003"],
                                                  "href": "/#read-a3"})
        self.assertEqual(pid.verify(moved, fixed, pid.build_redirects(moved, fixed, red), [red, reg]), [])
        # A scan that vanishes is refused until forwarded.
        with self.assertRaises(pid.Refused):
            pid.build_registry(self.scanned({"f1.jpg": ["a1"], "g2.jpg": ["a2", "a3"]}), reg)

    def test_a_page_without_a_scan_gets_a_page_label_only(self):
        data = self.scanned({"f1.jpg": ["a1", "a2"]})
        data.pages["a2"]["sp"] = None
        reg = pid.build_registry(data, None)
        self.assertEqual(reg["ids"]["vf-s01"]["pages"], ["vf-0001"])
        self.assertEqual(reg["ids"]["vf-0002"]["native"], "a2")
        self.assertEqual(pid.verify(data, reg, pid.build_redirects(data, reg, None)), [])

    def test_a_scan_label_is_never_a_piece_label(self):
        for ident in ("vf-s01", "vf-s21", "vf-s100"):
            self.assertEqual(pid.kind_of(ident), "scan")
        for ident in ("vf-s1", "vf-s00", "vf-s021", "vf-s100.1"):
            self.assertIsNone(pid.kind_of(ident), ident)
        with self.assertRaises(pid.Refused):
            pid.build_registry(fake_data({"a1": 1}, {"s100": [("s100-a1-0", "a1")]}), None)

    def test_a_page_outside_notebook_order_still_gets_an_identifier(self):
        data = fake_data({"a1": 2, "a2": 1, "technicalscan": 1},
                         {"p001": [("p001-a1-0", "a1"), ("p001-a2-0", "a2")], "p002": [("p002-a2-0", "a2")]},
                         order=["a1", "a2"])
        reg = pid.build_registry(data, self.reg)
        self.assertEqual(reg["ids"]["vf-0003"]["native"], "technicalscan")
        red = pid.build_redirects(data, reg, self.red)
        self.assertEqual(pid.verify(data, reg, red, [self.red, self.reg]), [])

    def test_verify_rejects_reassigning_an_existing_identifier(self):
        data = fake_data({"a1": 2, "a2": 1}, {"p001": [("p001-a1-0", "a1"), ("p001-a2-0", "a2")],
                                              "p002": [("p002-a2-0", "a2")]})
        swapped = copy.deepcopy(self.reg)
        ids = swapped["ids"]
        ids["vf-p001.1"]["native"], ids["vf-p001.2"]["native"] = ids["vf-p001.2"]["native"], ids["vf-p001.1"]["native"]
        reg = pid.build_registry(data, swapped)
        red = pid.build_redirects(data, reg, self.red)
        problems = pid.verify(data, reg, red, [self.red, self.reg])
        self.assertTrue(any("vf-p001.1: native changed" in p for p in problems), problems)
        self.assertTrue(any("vf-p001.2: native changed" in p for p in problems), problems)
        # A forward is the allowed change, and the address may move with it.
        self.assertEqual(pid.verify(data, self.reg, self.red, [self.reg]), [])

    def test_forward_loops_and_unknown_forwards_are_refused(self):
        data = fake_data({"a1": 2}, {"p001": [("p001-a1-0", "a1")]})
        prior = copy.deepcopy(self.reg)
        prior["ids"]["vf-0002"]["forward"] = "vf-0002"
        with self.assertRaises(pid.Refused):
            pid.build_registry(data, prior)
        prior["ids"]["vf-0002"]["forward"] = "vf-9999"
        with self.assertRaises(pid.Refused):
            pid.build_registry(data, prior)

    def test_an_identifier_is_never_given_to_a_different_piece(self):
        prior = copy.deepcopy(self.reg)
        prior["ids"]["vf-p002"]["native"] = "p009"   # p002's identifier already belongs to another piece
        prior["ids"]["vf-p002"]["forward"] = "vf-p001"
        with self.assertRaises(pid.Refused):
            pid.build_registry(self.data, prior)

    def test_a_mismatched_kind_is_refused(self):
        prior = copy.deepcopy(self.reg)
        prior["ids"]["vf-0001"]["kind"] = "piece"
        with self.assertRaises(pid.Refused):
            pid.build_registry(self.data, prior)

    def test_verify_catches_a_removed_or_reassigned_address(self):
        red = copy.deepcopy(self.red)
        del red["addresses"]["/#read-a1"]
        self.assertTrue(any("removed" in p for p in pid.verify(self.data, self.reg, red, [self.red])))
        red = copy.deepcopy(self.red)
        red["addresses"]["/#read-a1"] = {"id": "vf-0002", "to": "/#read-a2"}
        self.assertTrue(any("changed owner" in p for p in pid.verify(self.data, self.reg, red, [self.red])))

    def test_verify_catches_a_dead_target_and_a_removed_identifier(self):
        red = copy.deepcopy(self.red)
        red["addresses"]["/#read-a1"]["to"] = "/#read-zz"
        self.assertTrue(pid.verify(self.data, self.reg, red))
        reg = copy.deepcopy(self.reg)
        del reg["ids"]["vf-p002.1"]
        problems = pid.verify(self.data, reg, self.red, [self.reg])
        self.assertTrue(any("vf-p002.1" in p and "removed" in p for p in problems))
        self.assertTrue(any("p002-a2-0 has no permanent identifier" in p for p in problems))

    def test_rebuilding_keeps_earlier_addresses(self):
        reg = pid.build_registry(self.data, self.reg)
        red = pid.build_redirects(self.data, reg, {"addresses": {**self.red["addresses"], "/#p002": {"id": "vf-p002"}}})
        self.assertEqual(red["addresses"]["/#p002"], {"id": "vf-p002", "to": "/#piece/p002/p002-a2-0"})
        self.assertEqual(pid.dumps(pid.build_registry(self.data, reg)), pid.dumps(reg))

    def test_normalize(self):
        self.assertEqual(pid.normalize(" VF-0001/ "), "vf-0001")
        self.assertEqual(pid.kind_of("vf-p001.12"), "version")
        self.assertIsNone(pid.kind_of("vf-p001.0"))
        self.assertIsNone(pid.kind_of("diary1"))


class Card(unittest.TestCase):
    def test_the_card_prints_the_registry_identifier(self):
        import facsimile_post as fp
        inp = fp.Inputs(ROOT)
        reg = json.loads((ROOT / pid.REGISTRY).read_text())["ids"]
        for ident, e in reg.items():
            if e["kind"] == "page" and not e.get("forward"):
                self.assertEqual(inp.vf(e["native"]), ident)
            elif e["kind"] == "page":
                # A forwarded page has no card of its own; its replacement carries one.
                end = pid.terminal(reg, ident)
                self.assertEqual(inp.vf(end["native"]), next(i for i, x in reg.items() if x is end))
        inp._page_ids = {}
        with self.assertRaises(fp.Refused):
            inp.vf("diary1")


if __name__ == "__main__":
    unittest.main()
