"""Tests for tools/tei_emit.py -- the export-only TEI P5 emitter (JHW #198, step 5).

Fixture lines are neutral test sentences, not poem text. The p001 tests read
the two real versions from source/canonical.json and assert structure only
(well-formed, unique ids, both witnesses rebuild), never line text.
"""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import tei_emit  # noqa: E402
import variorum_diff  # noqa: E402
from variorum_ast import Enricher, build_piece_ast  # noqa: E402

NS = {"t": tei_emit.TEI_NS}
XML_ID = tei_emit.XML_ID
NO_ENRICH = Enricher(enabled=False)


def ast(lines, stratum="r0", parent=None):
    rows = [(stanza, f"L{i + 1:02d}", text) for i, (stanza, text) in enumerate(lines)]
    return build_piece_ast("t001", rows, slot="001", stratum=stratum,
                           parent_stratum_id=parent, enricher=NO_ENRICH,
                           source={"version_id": f"t001-{stratum}"})


def parse(tree):
    return ET.fromstring(tei_emit.to_string(tree).split("\n", 1)[1])


def word_text(w):
    """Surface form of a <w>: its text or morpheme segs, then its <pc>s."""
    segs = w.findall("t:seg", NS)
    core = "".join(s.text for s in segs) if segs else (w.text or "")
    return core + "".join(pc.text for pc in w.findall("t:pc", NS))


def witness(root, wit):
    """Word forms of one witness, in order: plain <w>s plus the lem or rdg of each <app>."""
    out = []
    for line in root.iter(f"{{{tei_emit.TEI_NS}}}l"):
        for child in line:
            if child.tag == f"{{{tei_emit.TEI_NS}}}w":
                out.append(word_text(child))
            elif child.tag == f"{{{tei_emit.TEI_NS}}}app":
                tag = "lem" if wit == "lem" else "rdg"
                out.extend(word_text(w) for w in child.find(f"t:{tag}", NS).findall("t:w", NS))
    return out


def surface(root, wit):
    """Every character one witness reads, whitespace removed: shared text and
    tails, plus the lem (r0) or rdg (r1) of each <app>."""
    skip = "rdg" if wit == "lem" else "lem"

    def walk(el):
        out = el.text or ""
        for kid in el:
            if kid.tag != f"{{{tei_emit.TEI_NS}}}{skip}":
                out += walk(kid)
            out += kid.tail or ""
        return out

    body = root.find(".//t:body", NS)
    return "".join(walk(body).split())


def same_reading(app):
    """True when the <lem> and <rdg> of an <app> read the same, ignoring
    witness attributes and generated ids."""
    def payload(el):
        el = copy.deepcopy(el)
        for node in el.iter():
            node.attrib.clear()
        el.tag = "r"
        return ET.tostring(el, encoding="unicode")
    return payload(app.find("t:lem", NS)) == payload(app.find("t:rdg", NS))


def source_surface(tree):
    return "".join("".join(ln["text"] for ln in tree["lines"]).split())


def forms(tree):
    return [w["text"] + "".join(p["g"] for p in w["punct"]) for ln in tree["lines"] for w in ln["words"]]


class Single(unittest.TestCase):
    def test_structure_without_apparatus(self):
        a = ast([("P01", "the red door, open"), ("P02", "a quiet room.")])
        root = parse(tei_emit.emit(a))
        self.assertEqual(root.find("t:teiHeader/t:fileDesc/t:titleStmt/t:title", NS).text, "JHW.001-C01")
        div = root.find("t:text/t:body/t:div", NS)
        self.assertEqual((div.get("type"), div.get("n"), div.get("subtype")), ("poem", "001", "Codex"))
        self.assertEqual([lg.get("n") for lg in div.findall("t:lg", NS)], ["1", "2"])
        self.assertIsNone(root.find("t:facsimile", NS))
        self.assertIsNone(root.find(".//t:app", NS))
        ids = [w.get(XML_ID) for w in root.iter(f"{{{tei_emit.TEI_NS}}}w")]
        self.assertEqual(ids[:2], ["P01.S01.L01.W01", "P01.S01.L01.W02"])
        pc = root.find(".//t:pc", NS)
        self.assertEqual((pc.get(XML_ID), pc.text), ("P01.S01.L01.W03.p1", ","))
        self.assertEqual(witness(root, "lem"), forms(a))

    def test_morpheme_segs_only_when_they_rebuild_the_word(self):
        a = ast([("P01", "an unmasked face")])
        a["lines"][0]["words"][1]["morphemes"] = [{"id": "m1", "text": "un"}, {"id": "m2", "text": "mask"},
                                                  {"id": "m3", "text": "ed"}]
        a["lines"][0]["words"][2]["morphemes"] = [{"id": "m1", "text": "fac"}, {"id": "m2", "text": "ial"}]
        root = parse(tei_emit.emit(a))
        ws = list(root.iter(f"{{{tei_emit.TEI_NS}}}w"))
        self.assertEqual([s.text for s in ws[1].findall("t:seg", NS)], ["un", "mask", "ed"])
        self.assertEqual(ws[2].findall("t:seg", NS), [])
        self.assertEqual(ws[2].text, "face")

    def test_mixed_content_and_leading_punctuation_round_trip(self):
        a = ast([("P01", "“unmasked,”")])
        a["lines"][0]["words"][0]["morphemes"] = [
            {"id": "m1", "text": "un"}, {"id": "m2", "text": "mask"}, {"id": "m3", "text": "ed"}]
        root = parse(tei_emit.emit(a))
        line = root.find(".//t:l", NS)
        self.assertEqual("".join(line.itertext()), "“unmasked,”")

    def test_deterministic(self):
        a = ast([("P01", "one two three")])
        self.assertEqual(tei_emit.to_string(tei_emit.emit(a)), tei_emit.to_string(tei_emit.emit(a)))


class Apparatus(unittest.TestCase):
    def check_witnesses(self, a, b):
        root = parse(tei_emit.emit(a, b))
        self.assertEqual(witness(root, "lem"), forms(a))
        self.assertEqual(witness(root, "rdg"), forms(b))
        ids = [e.get(XML_ID) for e in root.iter() if e.get(XML_ID)]
        self.assertEqual(len(ids), len(set(ids)))
        return root

    def test_substitute_insert_delete_rebuild_both_witnesses(self):
        a = ast([("P01", "the red door opens slowly")])
        b = ast([("P01", "the blue door now opens")], stratum="r1", parent="r0")
        root = self.check_witnesses(a, b)
        apps = root.findall(".//t:app", NS)
        self.assertEqual(len(apps), 3)
        self.assertEqual({a.find("t:lem", NS).get("wit") for a in apps}, {"#r0"})
        self.assertEqual({a.find("t:rdg", NS).get("wit") for a in apps}, {"#r1"})
        wits = root.findall("t:teiHeader/t:fileDesc/t:sourceDesc/t:listWit/t:witness", NS)
        self.assertEqual([(w.get(XML_ID), w.text) for w in wits], [("r0", "t001-r0"), ("r1", "t001-r1")])

    def test_insertion_at_start_and_end(self):
        a = ast([("P01", "middle words")])
        b = ast([("P01", "first middle words last")], stratum="r1", parent="r0")
        self.check_witnesses(a, b)

    def test_change_across_lines_keeps_lines(self):
        a = ast([("P01", "one two"), ("P01", "three four")])
        b = ast([("P01", "one five six four")], stratum="r1", parent="r0")
        root = self.check_witnesses(a, b)
        lines = root.findall(".//t:l", NS)
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertTrue(line.findall(".//t:w", NS))

    def check_surfaces(self, a, b):
        root = self.check_witnesses(a, b)
        self.assertEqual(surface(root, "lem"), source_surface(a))
        self.assertEqual(surface(root, "rdg"), source_surface(b))
        for app in root.iter(f"{{{tei_emit.TEI_NS}}}app"):
            self.assertFalse(same_reading(app), "an <app> with no difference")
        return root

    def test_same_reading_detects_identical_payloads(self):
        app = ET.fromstring(f'<app xmlns="{tei_emit.TEI_NS}" xmlns:xml="http://www.w3.org/XML/1998/namespace">'
                            '<lem wit="#r0">“<w xml:id="a">go</w></lem><rdg wit="#r1">“<w>go</w></rdg></app>')
        self.assertTrue(same_reading(app))
        app.find("t:rdg", NS).text = None
        self.assertFalse(same_reading(app))

    def test_child_only_mark_line_between_words_of_one_parent_line(self):
        root = self.check_surfaces(ast([("P01", "one two")]),
                                   ast([("P01", "one"), ("P02", "* * *"), ("P03", "two")], stratum="r1", parent="r0"))
        self.assertEqual(len(root.findall(".//t:l", NS)), 1)

    def test_mark_lines_keep_their_place_around_changed_words(self):
        cases = [
            (["one", "* * *"], ["one two", "* * *"]),
            (["one", "* * *"], ["one", "* * *", "two"]),
            (["one", "* * *", "two"], ["one three", "— — —", "four two"]),
            (["one two", "* * *", "three"], ["one", "three"]),
            (["one", "* * *", "two"], ["one", "* * *", "five", "— — —", "two"]),
            (["* * *", "one"], ["two", "* * *", "one"]),
            (["one two three"], ["one", "* *", "four", "— —", "three"]),
            (["one"], ["one", "* * *", "two"]),
            (["one", "* * *"], ["one", "* * *", "— — —", "two"]),
            (["one"], ["one", "* * *", "two", "— — —", "three"]),
            (["one"], ["one", "* * *", "two three", "— — —"]),
            (["one two"], ["two", "* * *", "three"]),
        ]
        for parent, child in cases:
            with self.subTest(parent=parent, child=child):
                self.check_surfaces(ast([(f"P{i + 1:02d}", t) for i, t in enumerate(parent)]),
                                    ast([(f"P{i + 1:02d}", t) for i, t in enumerate(child)], stratum="r1", parent="r0"))

    def test_leading_punctuation_change_is_inside_the_apparatus(self):
        a = ast([("P01", "“go now")])
        b = ast([("P01", "go now")], stratum="r1", parent="r0")
        root = self.check_surfaces(a, b)
        line = root.find(".//t:l", NS)
        self.assertIsNone(line.text)
        (app,) = root.findall(".//t:app", NS)
        self.assertEqual(app.find("t:lem", NS).text, "“")
        self.assertIsNone(app.find("t:rdg", NS).text)
        self.check_surfaces(ast([("P01", "go now")]), ast([("P01", "“go now")], stratum="r1", parent="r0"))

    def test_shared_leading_punctuation_stays_on_the_line(self):
        a = ast([("P01", "“go now")])
        b = ast([("P01", "“go later")], stratum="r1", parent="r0")
        root = self.check_surfaces(a, b)
        self.assertEqual(root.find(".//t:l", NS).text, "“")
        c = ast([("P01", "“run go now")], stratum="r1", parent="r0")
        self.check_surfaces(a, c)

    def test_punctuation_only_line_change_is_on_that_line(self):
        a = ast([("P01", "one"), ("P02", "* * *"), ("P03", "two")])
        b = ast([("P01", "one"), ("P02", "— — —"), ("P03", "two")], stratum="r1", parent="r0")
        root = self.check_surfaces(a, b)
        lines = root.findall(".//t:l", NS)
        self.assertEqual([len(ln.findall("t:app", NS)) for ln in lines], [0, 1, 0])
        app = lines[1].find("t:app", NS)
        self.assertEqual((app.find("t:lem", NS).text, app.find("t:rdg", NS).text), ("***", "———"))

    def test_punctuation_only_lines_added_removed_and_alone(self):
        a = ast([("P01", "one"), ("P02", "* * *"), ("P03", "two")])
        self.check_surfaces(a, ast([("P01", "one"), ("P03", "two")], stratum="r1", parent="r0"))
        root = self.check_surfaces(ast([("P01", "one"), ("P03", "two")]),
                                   ast([("P01", "one"), ("P02", "* * *"), ("P03", "two")], stratum="r1", parent="r0"))
        self.assertEqual(len(root.findall(".//t:l", NS)), 3)
        self.check_surfaces(ast([("P01", "* * *"), ("P02", "one")]),
                            ast([("P01", "— — —"), ("P02", "one")], stratum="r1", parent="r0"))
        self.check_surfaces(ast([("P01", "* * *")]), ast([("P01", "— — —")], stratum="r1", parent="r0"))
        self.check_surfaces(ast([("P01", "one two"), ("P02", "* * *"), ("P03", "three")]),
                            ast([("P01", "one four"), ("P02", "— — —"), ("P03", "three")], stratum="r1", parent="r0"))

    def test_repunctuation(self):
        a = ast([("P01", "go now, quickly")])
        b = ast([("P01", "go now; quickly")], stratum="r1", parent="r0")
        root = self.check_witnesses(a, b)
        self.assertEqual(len(root.findall(".//t:app", NS)), 1)


class Facsimile(unittest.TestCase):
    def setUp(self):
        self.a = ast([("P01", "one two"), ("P01", "three four")])
        self.cap = {"graphic": "scans/t001.jpg", "width": 1200, "height": 1600,
                    "lines": {"L01": [100, 80, 900, 130], "L02": [100, 140, 880, 190]}}

    def test_zones_and_facs_links(self):
        root = parse(tei_emit.emit(self.a, capture=self.cap))
        surf = root.find("t:facsimile/t:surface", NS)
        self.assertEqual((surf.get("lrx"), surf.get("lry")), ("1200", "1600"))
        self.assertEqual(surf.find("t:graphic", NS).get("url"), "scans/t001.jpg")
        zones = {z.get(XML_ID) for z in surf.findall("t:zone", NS)}
        facs = [l.get("facs") for l in root.findall(".//t:l", NS)]
        self.assertEqual(facs, ["#JHW.001-C01.r0.P01.L01", "#JHW.001-C01.r0.P01.L02"])
        self.assertEqual({f[1:] for f in facs}, zones)

    def test_line_without_box_has_no_facs(self):
        del self.cap["lines"]["L02"]
        root = parse(tei_emit.emit(self.a, capture=self.cap))
        self.assertEqual([l.get("facs") for l in root.findall(".//t:l", NS)], ["#JHW.001-C01.r0.P01.L01", None])

    def test_bad_capture_refused(self):
        for bad in ({**self.cap, "width": 0}, {**self.cap, "graphic": ""},
                    {**self.cap, "lines": {"L09": [0, 0, 10, 10]}},
                    {**self.cap, "lines": {"L01": [0, 0, 5000, 10]}},
                    {**self.cap, "lines": {"L01": [10, 0, 5, 10]}}):
            with self.assertRaises(tei_emit.CaptureError):
                tei_emit.emit(self.a, capture=bad)


class CanonicalPair(unittest.TestCase):
    """p001 has two versions in source/canonical.json (diary1, diary62a)."""

    def test_p001_round_trip(self):
        a, b = variorum_diff.build_pair(ROOT, "p001", "p001-diary1-0", "p001-diary62a-0")
        root = parse(tei_emit.emit(a, b))
        self.assertEqual(witness(root, "lem"), forms(a))
        self.assertEqual(witness(root, "rdg"), forms(b))
        ids = [e.get(XML_ID) for e in root.iter() if e.get(XML_ID)]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(root.findall(".//t:app", NS))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "p001.xml"
            cap = Path(tmp) / "cap.json"
            cap.write_text(json.dumps({"graphic": "scans/p001.jpg", "width": 100, "height": 100,
                                       "lines": {"L01": [0, 0, 100, 10]}}))
            r = subprocess.run([sys.executable, str(ROOT / "tools" / "tei_emit.py"), "--repo", str(ROOT),
                                "--piece", "p001", "--version", "p001-diary1-0",
                                "--compare-version", "p001-diary62a-0", "--capture", str(cap),
                                "--out", str(out)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            root = ET.parse(out).getroot()
            self.assertEqual(root.tag, f"{{{tei_emit.TEI_NS}}}TEI")
            self.assertIsNotNone(root.find("t:facsimile", NS))

    def test_cli_refuses_bad_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            cap = Path(tmp) / "cap.json"
            cap.write_text(json.dumps({"graphic": "x.jpg", "width": 10, "height": 10, "lines": {"L99": [0, 0, 1, 1]}}))
            r = subprocess.run([sys.executable, str(ROOT / "tools" / "tei_emit.py"), "--repo", str(ROOT),
                                "--piece", "p001", "--capture", str(cap)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertIn("L99", r.stderr)


if __name__ == "__main__":
    unittest.main()
