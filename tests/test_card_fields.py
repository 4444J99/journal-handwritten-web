"""Computed fields of the catalogue card record (journal-handwritten-web #222)."""
import datetime as dt
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import card_fields as cf  # noqa: E402
import facsimile_post as fp  # noqa: E402

# Geocentric true-ecliptic longitudes of date from astropy 7 (built-in ephemeris), degrees.
REFERENCE = {
    "1990-04-19T00:00": {"Sun": 28.680, "Moon": 306.954, "Mercury": 46.619, "Venus": 343.306, "Mars": 328.563,
                         "Jupiter": 95.042, "Saturn": 295.131, "Uranus": 279.592, "Neptune": 284.572},
    "2015-09-17T20:50": {"Sun": 174.646, "Moon": 224.480, "Mercury": 195.920, "Venus": 136.784, "Mars": 145.463,
                         "Jupiter": 158.099, "Saturn": 239.987, "Uranus": 19.451, "Neptune": 337.955},
    "2024-06-01T12:00": {"Sun": 71.480, "Moon": 5.060, "Mercury": 56.486, "Venus": 70.627, "Mars": 24.255,
                         "Jupiter": 61.535, "Saturn": 348.762, "Uranus": 54.200, "Neptune": 359.675},
}
# Measured against astropy every 97 days, 1990-2026: Moon 4.8', the rest at most 2.5'.
TOLERANCE = {"Moon": 5 / 60.0}
DEFAULT_TOLERANCE = 3 / 60.0  # degrees


def every_field(node, path="record"):
    """Yield (path, node) for every {value, provenance} leaf; fail on a dict leaf that has neither."""
    if isinstance(node, dict) and "provenance" in node:
        yield path, node
        return
    assert isinstance(node, dict) and node, f"{path} is not a field and holds no fields"
    for k, v in node.items():
        yield from every_field(v, f"{path}.{k}")


import prosody as pr  # noqa: E402

EMPTY_PROSODY = {"counts": {"lines": 0, "stanzas": 0, "syllables": 0}, "syllables_by_stanza": [],
                 "lines_per_stanza": {"value": [], "kind": None}, "metre": pr.metre_guess([])}


class Prosody(unittest.TestCase):
    def test_record_block_is_read_from_the_prosody_file(self):
        doc = json.loads((ROOT / "source" / "prosody" / "diary1.json").read_text())
        p = cf.prosody(doc)
        self.assertEqual(p["lines"]["value"], 22)
        self.assertEqual(p["stanzas"]["value"], 6)
        self.assertEqual(p["stanza_shape"]["value"], {"lines_per_stanza": [3, 4, 4, 4, 3, 4], "kind": "mixed"})
        self.assertEqual(p["syllables_per_line"]["value"], doc["syllables_by_stanza"])
        self.assertEqual(p["syllables_per_stanza"]["value"], [10, 11, 20, 21, 21, 20])
        self.assertEqual(p["syllables_total"]["value"], 103)
        self.assertEqual(p["metre"]["value"], doc["metre"])
        self.assertIn("tools/prosody.py", p["syllables_total"]["provenance"])

    def test_no_counting_of_its_own(self):
        # the single source (#256): neither the card nor its record counts syllables
        self.assertFalse(hasattr(cf, "syllables"))
        self.assertFalse(hasattr(fp, "syllables"))
        self.assertFalse(hasattr(cf, "metre_guess"))

    def test_metre_guess_states_confidence_as_numbers(self):
        reg = pr.metre_guess([10, 10, 11, 9, 10, 10, 12, 10])
        self.assertEqual((reg["guess"], reg["mode"], reg["length"]), ("regular", 10, "pentameter"))
        self.assertEqual(reg["confidence"], 0.875)
        irr = pr.metre_guess([2, 9, 4, 12, 1, 7, 15, 3])
        self.assertEqual(irr["guess"], "irregular")
        self.assertIsNone(irr["length"])
        self.assertGreater(irr["confidence"], 0.5)
        self.assertEqual(pr.metre_guess([8, 8])["guess"], "undetermined")
        self.assertEqual(pr.metre_guess([])["confidence"], 0.0)
        for g in (reg, irr):
            self.assertIsInstance(g["confidence"], float)


class Planets(unittest.TestCase):
    def test_against_a_full_ephemeris(self):
        for stamp, ref in REFERENCE.items():
            got = cf.longitudes(dt.datetime.fromisoformat(stamp))
            for body, lon in ref.items():
                self.assertLess(cf._sep(got[body], lon), TOLERANCE.get(body, DEFAULT_TOLERANCE), f"{stamp} {body}")

    def test_windows_for_an_unknown_time_zone(self):
        lo, hi, prec = cf.utc_window("2015-09-17T21:50")
        self.assertEqual((lo.isoformat(), hi.isoformat(), prec), ("2015-09-17T07:50:00", "2015-09-18T09:50:00", "minute"))
        lo, hi, prec = cf.utc_window("2015-09-17")
        self.assertEqual((lo.isoformat(), hi.isoformat(), prec), ("2015-09-16T10:00:00", "2015-09-18T12:00:00", "day"))

    def test_chart_signs_and_uncertainty(self):
        c = cf.chart("2015-09-17T21:50")
        self.assertEqual(c["computed_at_utc"], "2015-09-17T20:50")
        self.assertEqual(c["bodies"]["Sun"]["sign"], "Virgo")
        self.assertEqual(c["time_zone"], "unknown")
        # the Moon moves about 13 degrees a day: across a 26-hour window, several degrees either side
        self.assertGreater(c["bodies"]["Moon"]["uncertainty"], 5)
        self.assertLess(c["bodies"]["Neptune"]["uncertainty"], 0.1)
        for b in c["bodies"].values():
            self.assertAlmostEqual(b["degree_in_sign"], b["longitude"] % 30, places=1)
        self.assertEqual(c, cf.chart("2015-09-17T21:50"))


import date_range as dr  # noqa: E402


def page_dates(pieces, written="2014/2015 est.", chron=None, scanned=None, pages=None):
    """The card's date block for diary1, through the one computed value (tools/date_range.py).
    pieces: {piece: [[page, ...] per version]}."""
    pages = pages or sorted({pg for vs in pieces.values() for v in vs for pg in v})
    corpus = {"pages": [{"id": pg, "sp": {"k": pg + ".jpg"}} for pg in pages],
              "pieces": [{"id": pid, "V": [{"id": f"{pid}-{i}", "s": "j", "P": [[pg, [0]] for pg in v]}
                                           for i, v in enumerate(vs)]} for pid, vs in pieces.items()]}
    time = {"written": written, "written.basis": None}
    if scanned:
        time["scanned"] = scanned
    doc = dr.compute({"corpus": corpus, "set": {"time": time}, "chronology": chron, "witnesses": []})
    return doc


def entry(piece, surface, basis, start, end, photos=(), prev=None, nxt=None):
    return {"piece_id": piece,
            "witnesses": {"codex_scan": {"surface_id": surface},
                          "photo_witnesses": [{"photo_id": i, "witnessed_at": t} for i, t in photos]},
            "chronology": {"date_basis": basis, "est_start": start, "est_end": end,
                           "anchor_prev": prev, "anchor_next": nxt}}


class DateEstimate(unittest.TestCase):
    """The record's date block reads the page's range from tools/date_range.py (#284)."""

    def card(self, doc, page="diary1"):
        return cf.date_estimate(dr.page_range(doc, page))

    def test_set_estimate_bounds_with_evidence(self):
        d = self.card(page_dates({"p1": [["diary1"]]}))
        self.assertEqual((d["earliest"]["value"], d["latest"]["value"]), ("2014-01-01", "2015-12-31"))
        self.assertTrue(d["earliest_evidence"]["value"][0].startswith("set estimate written '2014/2015 est.'"))
        self.assertEqual(fp.evidence_label(d["latest_evidence"]["value"]), "set estimate")
        self.assertEqual(d["precision"]["value"], "range")
        self.assertEqual(d["span_days"]["value"], 730)
        self.assertIn("Two-Clock", d["excluded"]["value"][0])
        self.assertIn("tools/date_range.py", d["earliest"]["provenance"])

    def test_scan_time_never_bounds_the_writing(self):
        self.assertEqual(page_dates({"p1": [["diary1"]]}, scanned="2014-02-01"), page_dates({"p1": [["diary1"]]}))

    def test_chronology_narrows_a_piece_and_names_its_anchors(self):
        chron = {"physical_codex_order": [
            entry("p1", "diary1", "interpolated", "2014-05-01", "2014-06-10", prev="ph-a", nxt="ph-b"),
            entry("p2", "diary2", "photo_anchored", "2014-05-20", "2014-05-24",
                  photos=[("ph-p2", "2014-05-24T10:00:00Z")]),
            entry("p3", "diary3", "extrapolated_head", "2014-01-02", "2014-01-02")]}
        doc = page_dates({"p1": [["diary1"]], "p2": [["diary2"]], "p3": [["diary3"]]}, chron=chron)
        one = self.card(doc, "diary1")
        self.assertEqual((one["earliest"]["value"], one["latest"]["value"]), ("2014-05-01", "2014-06-10"))
        self.assertIn("interpolated", one["latest_evidence"]["value"][0])
        self.assertIn("anchors ph-a ph-b", one["latest_evidence"]["value"][0])
        self.assertEqual(fp.evidence_label(one["earliest_evidence"]["value"]), "chronology p1 interpolated")
        two = self.card(doc, "diary2")
        self.assertIn("p2 photo_anchored", two["earliest_evidence"]["value"][0])
        self.assertIn("anchors ph-p2", two["earliest_evidence"]["value"][0])
        three = self.card(doc, "diary3")  # an extrapolated window is not evidence: the set estimate stands
        self.assertEqual((three["earliest"]["value"], three["latest"]["value"]), ("2014-01-01", "2015-12-31"))

    def test_a_page_spans_every_piece_on_it(self):
        chron = {"physical_codex_order": [entry("p1", "diary1", "interpolated", "2014-05-01", "2014-06-10"),
                                          entry("p2", "diary1", "photo_anchored", "2014-05-20", "2014-05-24")]}
        d = self.card(page_dates({"p1": [["diary1"]], "p2": [["diary1"]]}, chron=chron))
        # never narrower than the evidence: from the earliest start to the latest end of the pieces on the page
        self.assertEqual((d["earliest"]["value"], d["latest"]["value"]), ("2014-05-01", "2014-06-10"))
        day = self.card(page_dates({"p2": [["diary1"]]}, written=None, chron={"physical_codex_order": [
            entry("p2", "diary1", "photo_anchored", "2014-05-24", "2014-05-24")]}))
        self.assertEqual(day["precision"]["value"], "day")

    def test_every_written_form_the_gate_accepts(self):
        import facsimile_gate
        cases = {"2014 est.": ("2014-01-01", "2014-12-31"), "2014/2015 est.": ("2014-01-01", "2015-12-31"),
                 "2014/2015": ("2014-01-01", "2015-12-31"), "2014-02/2014-03": ("2014-02-01", "2014-03-31"),
                 "2016-02/2016-02": ("2016-02-01", "2016-02-29"),
                 "2014-05-24/2014-05-24": ("2014-05-24", "2014-05-24")}
        for text, want in cases.items():
            self.assertTrue(facsimile_gate.WRITTEN_RE.match(text), text)
            self.assertEqual(cf.parse_estimate(text), want, text)
        for bad in ("2014-02-30/2014-03-01", "2015/2014", "sometime", None):
            self.assertIsNone(cf.parse_estimate(bad), bad)
        doc = page_dates({"p1": [["diary1"]]}, written="2014-05-24/2014-05-24")
        self.assertEqual(self.card(doc)["precision"]["value"], "day")
        rec = cf.build_record(prosody_doc=EMPTY_PROSODY, tval={"written": "2014-05-24/2014-05-24", "written.place": "Springfield",
                                                "scanned": None}, set_doc={}, page_range=dr.page_range(doc, "diary1"),
                              cache={"source": {"name": "s", "url": "u"}, "entries": {"2014-05-24|Springfield": {"t": 1}}},
                              card_keys=[])
        self.assertEqual(rec["planets"]["written"]["value"]["stamp"], "2014-05-24")
        self.assertEqual(rec["weather"]["value"], {"t": 1})

    def test_photo_anchored_cites_its_own_photo_not_the_neighbours(self):
        chron = {"physical_codex_order": [
            entry("p1", "diary1", "photo_anchored", "2013-12-29", "2014-01-02",
                  photos=[("ph-jan", "2014-01-02T10:00:00Z"), ("ph-later", "2014-02-01T10:00:00Z")], nxt="ph-mar"),
            entry("p1b", "diary1", "photo_anchored", "2013-12-29", "2014-01-02", nxt="ph-mar"),
            entry("p39", "diary20", "photo_anchored", "2014-02-26", "2014-03-02",
                  photos=[("ph-mar", "2014-03-02T10:00:00Z")], prev="ph-jan")]}
        for piece in ("p1", "p1b"):
            w = cf.chronology_windows([piece], chron)
            self.assertEqual(w[0]["anchors"], ["ph-jan"], piece)

    def test_photo_anchor_compares_instants_not_strings(self):
        # Codex 4754227089: "2014-01-02T10:00:00+05:00" (05:00 UTC) is earlier than "2014-01-02T06:00:00Z",
        # though it sorts later as a string; an unreadable timestamp is not a date at all
        chron = {"physical_codex_order": [
            entry("p1", "diary1", "photo_anchored", "2014-01-01", "2014-01-02",
                  photos=[("ph-utc", "2014-01-02T06:00:00Z"), ("ph-offset", "2014-01-02T10:00:00+05:00"),
                          ("ph-bad", "2014-01-01Tnot-a-time")])]}
        self.assertEqual(cf.chronology_windows(["p1"], chron)[0]["anchors"], ["ph-offset"])

    def test_windows_only_from_the_cards_own_page(self):
        chron = {"physical_codex_order": [entry("p001", "diary1", "interpolated", "2014-01-01", "2014-01-20"),
                                          entry("p126", "diary62a", "interpolated", "2014-12-01", "2014-12-20")]}
        # diary62a carries a version of p001 and of p126: p001's window on diary1 dates only that page
        doc = page_dates({"p001": [["diary1"], ["diary62a"]], "p126": [["diary62a"]]}, chron=chron)
        ranges = {v["versionId"]: (v["earliest"]["date"], v["latest"]["date"]) for p in doc["pieces"] for v in p["versions"]}
        self.assertEqual(ranges["p126-0"], ("2014-12-01", "2014-12-20"))
        self.assertEqual(ranges["p001-1"], ("2014-01-01", "2015-12-31"))
        self.assertEqual(ranges["p001-0"], ("2014-01-01", "2014-01-20"))
        d = self.card(doc, "diary62a")
        self.assertEqual((d["earliest"]["value"], d["latest"]["value"]), ("2014-01-01", "2015-12-31"))

    def test_open_and_conflict(self):
        d = self.card(page_dates({"p": [["diary1"]]}, written=None))
        self.assertEqual((d["earliest"]["value"], d["latest"]["value"], d["precision"]["value"]),
                         ("unknown", "unknown", "open"))
        self.assertEqual((d["earliest_evidence"]["value"], d["span_days"]["value"]), ([], None))
        self.assertEqual(cf.parse_estimate("sometime"), None)
        chron = {"physical_codex_order": [entry("p", "diary1", "photo_anchored", "2016-03-01", "2016-03-05")]}
        self.assertEqual(self.card(page_dates({"p": [["diary1"]]}, chron=chron))["precision"]["value"], "conflict")

    def test_witness_evidence_reads_as_one_line(self):
        item = {"source": "witness", "ref": "wit-photo-0001", "value": "2015-03-14", "basis": "photo shows"}
        line = cf.evidence_text(item)
        self.assertEqual(line, "witness wit-photo-0001 2015-03-14 (photo shows)")
        self.assertEqual(fp.evidence_label([line, line]), "witness wit-photo-0001 2015-03-14 +1")


class Weather(unittest.TestCase):
    CACHE = {"source": {"name": "Open-Meteo Historical Weather API (ERA5 reanalysis)", "url": cf.OPEN_METEO},
             "entries": {"2014-05-24|Springfield, Illinois, USA": {"temperature_2m_max": 24.1}}}

    def test_unknown_without_day_or_place(self):
        w = cf.weather_block(None, None, self.CACHE)
        self.assertEqual(w["value"], "unknown")
        self.assertIn("to the day", w["reason"])
        self.assertIn("city-level place", w["reason"])
        self.assertEqual(cf.weather_block("2014-05-24", "null", self.CACHE)["value"], "unknown")

    def test_from_the_cache_with_its_source(self):
        w = cf.weather_block("2014-05-24", "Springfield, Illinois, USA", self.CACHE)
        self.assertEqual(w["value"], {"temperature_2m_max": 24.1})
        self.assertEqual(w["source"]["name"], self.CACHE["source"]["name"])
        miss = cf.weather_block("2014-05-25", "Springfield, Illinois, USA", self.CACHE)
        self.assertEqual(miss["value"], "unknown")
        self.assertIn("no cached entry", miss["reason"])

    def test_cache_fill_stores_city_not_coordinates(self):
        body = json.dumps({"daily": {"time": ["2014-05-24"], "temperature_2m_max": [24.1], "temperature_2m_min": [12.0],
                                     "precipitation_sum": [0.0], "weather_code": [1], "wind_speed_10m_max": [9.8]}})
        seen = []

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(url, timeout):
            seen.append(url)
            return Resp(body.encode())

        values = cf.fetch_day("2014-05-24", 39.7817, -89.6501, opener=opener)
        self.assertIn("latitude=39.78", seen[0])
        self.assertIn("models=era5", seen[0])
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "weather-cache.json"
            cf.add_to_cache("2014-05-24", "Springfield, Illinois, USA", values, p)
            text = p.read_text()
            self.assertNotIn("39.78", text)
            self.assertNotIn("89.65", text)
            doc = json.loads(text)
            self.assertEqual(doc["source"]["name"], cf.CACHE_SOURCE["name"])
            self.assertIn("2014-05-24|Springfield, Illinois, USA", doc["entries"])
            with self.assertRaises(ValueError):
                cf.add_to_cache("2014-05-24", "39.78,-89.65", values, p)
        with self.assertRaises(ValueError):
            cf.fetch_day("2014-05-25", 0, 0, opener=opener)

    def test_repository_cache_names_its_source(self):
        doc = cf.load_cache()
        self.assertTrue(doc["source"]["name"] and doc["source"]["url"])
        self.assertEqual(doc["source"]["model"], cf.ERA5_MODEL)
        self.assertIsInstance(doc["entries"], dict)


class Schema(unittest.TestCase):
    def test_checker_catches_missing_provenance_and_extras(self):
        rec = self.record("diary1")
        self.assertEqual(cf.validate(rec), [])
        bad = json.loads(json.dumps(rec))
        del bad["prosody"]["lines"]["provenance"]
        bad["scan"]["colour"] = cf.field("x", "y")
        bad["date_estimate"]["precision"]["value"] = "soon"
        problems = cf.validate(bad)
        self.assertTrue(any("prosody.lines: missing provenance" in p for p in problems), problems)
        self.assertTrue(any("scan: unexpected colour" in p for p in problems), problems)
        self.assertTrue(any("date_estimate.precision.value" in p for p in problems), problems)

    @staticmethod
    def record(page):
        from PIL import Image
        inp = fp.Inputs(ROOT, None)
        scan = inp.scan_path(page)
        with Image.open(scan) as im:
            card = fp.build_card(inp, page, "2026-11-30", scan.read_bytes(), im.convert("RGB"))
        return card["record"]

    def test_every_field_has_provenance_on_every_page(self):
        inp = fp.Inputs(ROOT, None)
        for page in inp.order[:3] + ["diary62a"]:
            rec = self.record(page)
            self.assertEqual(cf.validate(rec), [], page)
            paths = dict(every_field(rec))
            self.assertTrue(all(isinstance(f["provenance"], str) and f["provenance"] for f in paths.values()))
            self.assertIn("record.prosody.metre", paths)
            self.assertIn("record.weather", paths)
            self.assertIn("record.planets.scanned", paths)
            self.assertEqual(list(rec["card"]), [f"{d}.{k}" for d in fp.DOMAINS for k in fp.CARD_FIELDS[d]])
            self.assertTrue(all(f["provenance"] != "unknown" for f in rec["card"].values()))


class Diary1(unittest.TestCase):
    """The record for diary1 against the 2026-11-29 record (#207)."""

    @classmethod
    def setUpClass(cls):
        cls.rec = Schema.record("diary1")

    def test_prosody_matches_the_displayed_card(self):
        p = self.rec["prosody"]
        self.assertEqual((p["lines"]["value"], p["stanzas"]["value"]), (22, 6))
        self.assertEqual(p["stanza_shape"]["value"]["lines_per_stanza"], [3, 4, 4, 4, 3, 4])

    def test_scan_fields_from_the_scan_provenance(self):
        s = self.rec["scan"]
        self.assertEqual((s["date"]["value"], s["clock_time"]["value"], s["precision"]["value"]),
                         ("2015-09-17", "21:50", "minute"))
        self.assertEqual(s["time_zone"]["value"], "unknown")
        self.assertEqual(s["spread_pixels"]["value"], "3300 x 2550 px")
        self.assertIn("diary_originals.zip", s["archive"]["value"])

    def test_planets_for_the_scan_only(self):
        pl = self.rec["planets"]
        self.assertEqual(pl["written"]["value"], "unknown")
        self.assertEqual(pl["scanned"]["value"]["stamp"], "2015-09-17T21:50")
        self.assertIn("Schlyter", pl["scanned"]["provenance"])

    def test_weather_unknown_and_dates_from_the_set(self):
        self.assertEqual(self.rec["weather"]["value"], "unknown")
        d = self.rec["date_estimate"]
        self.assertEqual((d["earliest"]["value"], d["latest"]["value"]), ("2014-01-01", "2015-12-31"))

    def test_day_only_spread(self):
        rec = Schema.record("diary2")
        self.assertEqual(rec["scan"]["clock_time"]["value"], "unknown")
        self.assertEqual(rec["scan"]["precision"]["value"], "day")
        self.assertEqual(rec["planets"]["scanned"]["value"]["precision"], "day")


class Cli(unittest.TestCase):
    def test_planets_command(self):
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cf.main(["planets", "2015-09-17"]), 0)
        self.assertEqual(json.loads(buf.getvalue())["precision"], "day")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cf.main(["planets", "not-a-date"]), 64)


if __name__ == "__main__":
    unittest.main()
