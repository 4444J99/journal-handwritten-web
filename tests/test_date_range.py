"""Date ranges (JHW #284): one honest range per piece and version, the evidence for each bound,
explicit open ends, the card's page range, the check and the disagreement report.

Every witness and window here is a fixture invented for the test: no real witness, no private data.
"""
import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import date_range as dr  # noqa: E402
import witnesses as W  # noqa: E402

SET = {"time": {"written": "2014/2015 est.", "written.basis": None, "scanned": "2015-09-17"},
       "spreads": {"b.jpg": {"written": "2015 est.", "scanned": "2015-09-13T17:58"}}}


def corpus(*pieces, pages=("diary1", "diary2", "diary3")):
    """pieces: (piece id, [[page, ...] per version]). Pages diary1/diary2 sit on spread a, diary3 on b."""
    return {"pages": [{"id": p, "sp": {"k": "b.jpg" if p == "diary3" else "a.jpg"}} for p in pages],
            "pieces": [{"id": pid, "V": [{"id": f"{pid}-{i}", "s": "j", "P": [[pg, [0]] for pg in v], "d": None}
                                         for i, v in enumerate(vs)]} for pid, vs in pieces]}


def wit(id_, piece, value, precision="day", relation="shows", version=None, kind="photo",
        status="confirmed", source="metadata"):
    r = {"id": id_, "kind": kind, "captured": {"value": value, "precision": precision, "source": source},
         "device": None, "place": None,
         "link": {"pieceId": piece, "versionId": version, "relation": relation}, "status": status}
    if status != "pending_review":
        r["decision"] = {"by": "author", "on": "2026-12-01"}
    return r


def window(piece, surface, basis, start, end, prev=None, nxt=None):
    return {"piece_id": piece, "witnesses": {"codex_scan": {"surface_id": surface}},
            "chronology": {"date_basis": basis, "est_start": start, "est_end": end,
                           "anchor_prev": prev, "anchor_next": nxt}}


def compute(c, set_doc=SET, chron=None, witnesses=()):
    return dr.compute({"corpus": c, "set": set_doc, "chronology": chron, "witnesses": list(witnesses)})


def piece(doc, pid):
    return next(p for p in doc["pieces"] if p["pieceId"] == pid)


def bounds(r):
    return r["earliest"]["date"], r["latest"]["date"], r["state"]


class Evidence(unittest.TestCase):
    def test_set_estimate_sets_both_bounds_and_is_named(self):
        doc = compute(corpus(("p1", [["diary1"]])))
        p = piece(doc, "p1")
        self.assertEqual(bounds(p), ("2014-01-01", "2015-12-31", "range"))
        self.assertEqual(p["span_days"], 730)
        ev = p["earliest"]["evidence"]
        self.assertEqual(ev, [{"source": "set", "ref": "release/facsimile/set-C.json time.written",
                               "value": "2014/2015 est.", "basis": None}])
        self.assertEqual(p["latest"]["evidence"], ev)
        self.assertEqual(bounds(p["versions"][0]), ("2014-01-01", "2015-12-31", "range"))

    def test_a_spread_override_names_its_spread(self):
        p = piece(compute(corpus(("p1", [["diary3"]]))), "p1")
        self.assertEqual(bounds(p), ("2015-01-01", "2015-12-31", "range"))
        self.assertIn("(spread b.jpg)", p["earliest"]["evidence"][0]["ref"])

    def test_no_evidence_is_an_explicit_open_range(self):
        doc = compute(corpus(("p1", [["diary1"]])), set_doc=None)
        p = piece(doc, "p1")
        self.assertEqual(bounds(p), (None, None, "open"))
        self.assertEqual((p["earliest"]["evidence"], p["latest"]["evidence"], p["span_days"]), ([], [], None))
        self.assertTrue(p["earliest"]["rule"].startswith("open"))
        # a version on a page the corpus does not hold has no set estimate either
        q = piece(compute(corpus(("p2", [["elsewhere"]]))), "p2")
        self.assertEqual(bounds(q), (None, None, "open"))

    def test_scan_time_and_scan_witnesses_never_bound(self):
        plain = compute(corpus(("p1", [["diary1"]])))
        later = copy.deepcopy(SET)
        later["time"]["scanned"] = "2014-02-01"
        self.assertEqual(compute(corpus(("p1", [["diary1"]])), set_doc=later), plain)
        scan = wit("wit-scan-1", "p1", "2014-03-01", kind="scan")
        self.assertEqual(compute(corpus(("p1", [["diary1"]])), witnesses=[scan]), plain)
        self.assertTrue(any(e["source"] == "scan time" and "Two-Clock" in e["reason"] for e in plain["excluded"]))
        self.assertEqual({e["source"] for e in plain["excluded"]},
                         {"scan time", "scan witnesses", "scan device", "folder and file names",
                          "notebook order alone", "unconfirmed witnesses"})

    def test_only_confirmed_witnesses_count(self):
        pending = wit("wit-p", "p1", "2014-03-01", status="pending_review")
        rejected = wit("wit-r", "p1", "2014-03-01", status="rejected")
        doc = compute(corpus(("p1", [["diary1"]])), witnesses=[pending, rejected])
        self.assertEqual(bounds(piece(doc, "p1")), ("2014-01-01", "2015-12-31", "range"))
        self.assertEqual(piece(doc, "p1")["unconfirmed"], 1)

    def test_witnesses_narrow_each_end_and_are_named(self):
        shows = wit("wit-show", "p1", "2014-06-14T10:22", precision="time", version="p1-0")
        before = wit("wit-before", "p1", "2014-03", precision="month", relation="predates")
        doc = compute(corpus(("p1", [["diary1"]])), witnesses=[shows, before])
        v = piece(doc, "p1")["versions"][0]
        self.assertEqual(bounds(v), ("2014-03-01", "2014-06-14", "range"))
        self.assertEqual(v["latest"]["evidence"],
                         [{"source": "witness", "ref": "wit-show", "value": "2014-06-14T10:22", "basis": "photo shows"}])
        self.assertEqual(v["earliest"]["evidence"][0]["ref"], "wit-before")

    def test_a_date_the_author_wrote_is_a_witness(self):
        inscribed = wit("wit-inscribed", "p1", "2014-11-02", kind="notebook", source="inscription", version="p1-0")
        v = piece(compute(corpus(("p1", [["diary1"]])), witnesses=[inscribed]), "p1")["versions"][0]
        self.assertEqual(bounds(v), ("2014-01-01", "2014-11-02", "range"))

    def test_ties_name_every_setter(self):
        a = wit("wit-a", "p1", "2014-06-14", version="p1-0")
        b = wit("wit-b", "p1", "2014-06-14", version="p1-0", kind="note")
        v = piece(compute(corpus(("p1", [["diary1"]])), witnesses=[b, a]), "p1")["versions"][0]
        self.assertEqual([e["ref"] for e in v["latest"]["evidence"]], ["wit-a", "wit-b"])

    def test_chronology_window_on_its_own_page_only(self):
        chron = {"physical_codex_order": [
            window("p1", "diary1", "interpolated", "2014-05-01", "2014-06-10", "ph-a", "ph-b"),
            window("p1", "diary2", "extrapolated_head", "2014-01-02", "2014-01-02")]}
        p = piece(compute(corpus(("p1", [["diary1"], ["diary2"]])), chron=chron), "p1")
        v0, v1 = p["versions"]
        self.assertEqual(bounds(v0), ("2014-05-01", "2014-06-10", "range"))
        self.assertEqual(v0["latest"]["evidence"][0],
                         {"source": "chronology", "ref": "p1 diary1", "value": "2014-05-01..2014-06-10",
                          "basis": "interpolated; anchors ph-a ph-b"})
        self.assertEqual(bounds(v1), ("2014-01-01", "2015-12-31", "range"))  # extrapolated: not evidence
        # the piece: its first writing, from the earliest start to the earliest end of its versions
        self.assertEqual(bounds(p), ("2014-01-01", "2014-06-10", "range"))

    def test_a_version_over_two_pages_spans_both(self):
        chron = {"physical_codex_order": [window("p1", "diary1", "interpolated", "2014-05-01", "2014-05-10"),
                                          window("p1", "diary2", "interpolated", "2014-07-01", "2014-07-10")]}
        v = piece(compute(corpus(("p1", [["diary1", "diary2"]])), chron=chron), "p1")["versions"][0]
        self.assertEqual(v["pages"], ["diary1", "diary2"])
        self.assertEqual(bounds(v), ("2014-05-01", "2014-07-10", "range"))

    def test_one_open_version_leaves_the_piece_start_open(self):
        c = corpus(("p1", [["diary1"], ["elsewhere"]]))
        shows = wit("wit-show", "p1", "2014-06-14", version="p1-1")
        p = piece(compute(c, witnesses=[shows]), "p1")
        self.assertEqual(bounds(p["versions"][1]), (None, "2014-06-14", "open"))
        self.assertEqual(bounds(p), (None, "2014-06-14", "open"))
        before = wit("wit-before", "p1", "2013-02-01", relation="predates")
        p = piece(compute(c, witnesses=[shows, before]), "p1")
        self.assertEqual(bounds(p), ("2013-02-01", "2014-06-14", "range"))

    def test_conflict_is_reported_not_resolved(self):
        chron = {"physical_codex_order": [window("p1", "diary1", "photo_anchored", "2016-03-01", "2016-03-05")]}
        p = piece(compute(corpus(("p1", [["diary1"]])), chron=chron), "p1")
        self.assertEqual(bounds(p["versions"][0]), ("2016-03-01", "2015-12-31", "conflict"))
        self.assertIsNone(p["versions"][0]["span_days"])

    def test_a_conflict_on_one_page_survives_the_hull_over_pages(self):
        # diary1's photo window contradicts the set estimate; diary2 has no window. The hull over
        # both pages must not hide diary1's conflict (#300).
        chron = {"physical_codex_order": [window("p1", "diary1", "photo_anchored", "2016-03-01", "2016-03-05")]}
        v = piece(compute(corpus(("p1", [["diary1", "diary2"]])), chron=chron), "p1")["versions"][0]
        self.assertEqual(bounds(v), ("2016-03-01", "2015-12-31", "conflict"))
        self.assertIn({"source": "chronology", "ref": "p1 diary1", "value": "2016-03-01..2016-03-05",
                       "basis": "photo_anchored"}, v["earliest"]["evidence"])

    def test_day_state(self):
        one = dict(SET, time=dict(SET["time"], written="2014-05-24/2014-05-24"))
        self.assertEqual(bounds(piece(compute(corpus(("p1", [["diary1"]])), set_doc=one), "p1")),
                         ("2014-05-24", "2014-05-24", "day"))


class PageRange(unittest.TestCase):
    def test_the_hull_of_the_versions_on_the_page(self):
        chron = {"physical_codex_order": [window("p1", "diary1", "interpolated", "2014-05-01", "2014-05-10"),
                                          window("p2", "diary1", "interpolated", "2014-07-01", "2014-07-10")]}
        doc = compute(corpus(("p1", [["diary1"]]), ("p2", [["diary1"]])), chron=chron)
        r = dr.page_range(doc, "diary1")
        self.assertEqual(bounds(r), ("2014-05-01", "2014-07-10", "range"))
        self.assertEqual(r["earliest"]["evidence"][0]["ref"], "p1 diary1")
        self.assertEqual(r["latest"]["evidence"][0]["ref"], "p2 diary1")
        self.assertEqual([pid for pid, _ in dr.page_versions(doc, "diary1")], ["p1", "p2"])

    def test_an_open_version_opens_the_page_and_an_empty_page_is_open(self):
        doc = compute(corpus(("p1", [["diary1"]])), set_doc=None)
        self.assertEqual(bounds(dr.page_range(doc, "diary1")), (None, None, "open"))
        self.assertEqual(bounds(dr.page_range(doc, "diary9")), (None, None, "open"))

    def test_a_page_without_reader_pieces_keeps_its_set_estimate(self):
        doc = compute(corpus(("p1", [["diary1"]])))
        r = dr.page_range(doc, "diary3")
        self.assertEqual(bounds(r), ("2015-01-01", "2015-12-31", "range"))
        self.assertEqual(r["pieces"], [])
        self.assertIn("(spread b.jpg)", r["earliest"]["evidence"][0]["ref"])
        self.assertEqual([p["pageId"] for p in doc["pages"]], ["diary1", "diary2", "diary3"])
        self.assertEqual(dr.page_range(doc, "diary1")["pieces"], ["p1"])


class Determinism(unittest.TestCase):
    def test_same_input_same_bytes(self):
        a = dr.text(dr.build(ROOT))
        b = dr.text(dr.build(ROOT))
        self.assertEqual(a, b)
        self.assertTrue(a.endswith("\n"))

    def test_input_order_of_witnesses_does_not_matter(self):
        ws = [wit("wit-a", "p1", "2014-06-14", version="p1-0"), wit("wit-b", "p1", "2014-06-14", version="p1-0"),
              wit("wit-c", "p1", "2014-02", precision="month", relation="predates")]
        c = corpus(("p1", [["diary1"]]))
        self.assertEqual(dr.text(compute(c, witnesses=ws)), dr.text(compute(c, witnesses=ws[::-1])))

    def test_repository_file_is_current_and_covers_every_piece(self):
        self.assertEqual(dr.check(ROOT), [])
        doc = json.loads((ROOT / dr.OUT).read_text(encoding="utf-8"))
        j = json.loads((ROOT / "site/data/j.json").read_text(encoding="utf-8"))
        self.assertEqual([p["pieceId"] for p in doc["pieces"]], [p["id"] for p in j["pieces"]])
        self.assertEqual(sum(len(p["versions"]) for p in doc["pieces"]), sum(len(p["V"]) for p in j["pieces"]))
        self.assertTrue(all(p["state"] in dr.STATES for p in doc["pieces"]))
        self.assertEqual([p["pageId"] for p in doc["pages"]], [p["id"] for p in j["pages"]])


class Root(unittest.TestCase):
    """A scratch repository with the files the tool reads."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "site/data").mkdir(parents=True)
        (self.root / "source").mkdir()
        (self.root / "release/facsimile").mkdir(parents=True)
        self.c = corpus(("p1", [["diary1"]]), ("p2", [["diary1"], ["diary2"]]))
        self.write("site/data/j.json", self.c)
        self.write("release/facsimile/set-C.json", SET)
        self.write("source/witnesses.json", {"format": W.FORMAT, "formatVersion": W.FORMAT_VERSION, "witnesses": []})

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, data):
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).write_text(json.dumps(data), encoding="utf-8")

    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = dr.main(["--root", str(self.root), *args])
        return code, out.getvalue()

    def card(self, page, earliest, latest, precision):
        return {"card": [{"domain": "time", "rows": [["earliest", earliest], ["latest", latest],
                                                     ["precision", precision]]}]}


class Check(Root):
    def test_missing_then_written_then_stale(self):
        self.assertIn("missing", dr.check(self.root)[0])
        code, out = self.run_cli("build")
        self.assertEqual(code, 1)
        self.assertIn("differs", out)
        code, out = self.run_cli("build", "--write")
        self.assertEqual((code, dr.check(self.root)), (0, []))
        self.assertEqual(self.run_cli("build")[0], 0)
        reg = {"format": W.FORMAT, "formatVersion": W.FORMAT_VERSION,
               "witnesses": [wit("wit-a", "p1", "2014-06-14")]}
        self.write("source/witnesses.json", reg)
        self.assertIn("out of step", dr.check(self.root)[0])

    def test_invalid_witness_records_are_not_used(self):
        bad = wit("wit-a", "p1", "2014-06-14")
        bad["extra"] = 1
        self.write("source/witnesses.json", {"format": W.FORMAT, "formatVersion": W.FORMAT_VERSION, "witnesses": [bad]})
        self.assertEqual(bounds(piece(dr.build(self.root), "p1")), ("2014-01-01", "2015-12-31", "range"))

    def test_load_falls_back_to_the_same_computation(self):
        self.assertEqual(dr.load(self.root), dr.build(self.root))
        self.run_cli("build", "--write")
        self.assertEqual(dr.load(self.root), dr.build(self.root))

    def test_show(self):
        code, out = self.run_cli("show", "--piece", "p2")
        self.assertEqual(code, 0)
        self.assertIn("p2  2014-01-01..2015-12-31  range", out)
        self.assertIn("p2-1  2014-01-01..2015-12-31  range", out)
        self.assertEqual(self.run_cli("show", "--piece", "nope")[0], 2)


class Report(Root):
    def test_agreeing_cards_report_nothing(self):
        self.write("site/data/cards.json", {"pages": {"diary1": self.card("diary1", "2014-01-01", "2015-12-31", "range")}})
        self.assertEqual(dr.disagreements(self.root), [])
        code, out = self.run_cli("report", "--strict")
        self.assertEqual(code, 0)
        self.assertIn("disagreements: 0", out)

    def test_a_stale_card_names_every_piece_on_its_page(self):
        self.write("site/data/cards.json", {"pages": {"diary1": self.card("diary1", "2014-01-01", "2014-12-31", "range")}})
        found = dr.disagreements(self.root)
        self.assertEqual([(f["pieceId"], f["where"]) for f in found],
                         [("p1", "site/data/cards.json diary1"), ("p2", "site/data/cards.json diary1")])
        self.assertEqual(found[0]["shown"], "2014-01-01..2014-12-31 range")
        self.assertEqual(found[0]["computed"], "2014-01-01..2015-12-31 range")
        self.assertEqual(self.run_cli("report", "--strict")[0], 1)
        self.assertEqual(self.run_cli("report")[0], 0)

    def test_an_open_range_shown_as_null(self):
        self.write("release/facsimile/set-C.json", {"time": {"written": None}})
        self.write("site/data/cards.json", {"pages": {"diary2": self.card("diary2", "null", "null", "open")}})
        self.assertEqual(dr.disagreements(self.root), [])
        self.write("site/data/cards.json", {"pages": {"diary2": self.card("diary2", "null", "null", "unknown")}})
        self.assertEqual([f["pieceId"] for f in dr.disagreements(self.root)], ["p2"])

    def test_a_version_date_outside_the_range(self):
        c = copy.deepcopy(self.c)
        c["pieces"][0]["V"][0]["d"] = "2016-02"
        c["pieces"][1]["V"][0]["d"] = "2015-03-02"  # inside: no report
        self.write("site/data/j.json", c)
        found = dr.disagreements(self.root)
        self.assertEqual([(f["pieceId"], f["where"], f["shown"]) for f in found],
                         [("p1", "site/data/j.json p1-0 d", "2016-02")])

    def test_a_posted_package_card(self):
        pkg = self.root / "release/posts/2026-11-30/vf-0001"
        pkg.mkdir(parents=True)
        (pkg / "manifest.json").write_text(json.dumps({"page": "diary1"}))
        (pkg / "card.json").write_text(json.dumps({"time": {"earliest": "2014-01-01", "latest": "2015-12-31",
                                                            "precision": "unknown"}}))
        found = dr.disagreements(self.root)
        self.assertEqual({f["where"] for f in found}, {"release/posts/2026-11-30/vf-0001/card.json"})

    def test_conflict_with_the_written_estimate(self):
        self.write("source/chronology.json", {"physical_codex_order": [
            window("p1", "diary1", "photo_anchored", "2016-03-01", "2016-03-05")]})
        found = dr.disagreements(self.root)
        self.assertEqual([(f["pieceId"], f["where"], f["shown"]) for f in found],
                         [("p1", "time.written p1-0", "2014/2015 est.")])
        self.assertIn("conflict", found[0]["computed"])

    def test_repository_report_runs(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = dr.main(["report"])
        self.assertEqual(code, 0)
        self.assertIn("disagreements:", out.getvalue())


class CardReadsTheComputedValue(unittest.TestCase):
    """The card and caption carry the page range from site/data/dates.json."""

    def test_diary_pages(self):
        try:
            import facsimile_post as fp
        except ImportError as exc:  # Pillow missing outside the gate's environment
            self.skipTest(f"facsimile_post unavailable: {exc}")
        doc = json.loads((ROOT / dr.OUT).read_text(encoding="utf-8"))
        inp = fp.Inputs(ROOT, None)
        self.assertEqual(inp.dates, doc)
        import card_fields as cf
        for page in ("diary1", "diary62a"):
            want = dr.page_range(doc, page)
            got = cf.date_estimate(want)
            self.assertEqual(got["earliest"]["value"], want["earliest"]["date"] or cf.UNKNOWN)
            self.assertEqual(got["latest"]["value"], want["latest"]["date"] or cf.UNKNOWN)
            self.assertEqual(got["precision"]["value"], want["state"])
        cards = json.loads((ROOT / "site/data/cards.json").read_text(encoding="utf-8"))
        for page, entry in cards["pages"].items():
            rows = dict(next(d for d in entry["card"] if d["domain"] == "time")["rows"])
            want = dr.page_range(doc, page)
            self.assertEqual((rows["earliest"], rows["latest"], rows["precision"]),
                             (want["earliest"]["date"] or "null", want["latest"]["date"] or "null", want["state"]), page)


if __name__ == "__main__":
    unittest.main()
