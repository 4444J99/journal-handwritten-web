"""tools/ingest_captures.py (JHW #624): synthetic fixtures only, no real photos or poem text."""
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import ingest_captures as I  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/captures/export.json"


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = I.main(list(args))
    return code, out.getvalue(), err.getvalue()


def make_jpeg(path, color, exif=None, gps=False, size=(8, 6)):
    from PIL import Image
    img = Image.new("RGB", size, color)
    ex = Image.Exif()
    for tag, value in (exif or {}).items():
        ex[tag] = value
    if gps:
        ex[0x8825] = {1: "N", 2: (40.0, 40.0, 40.0), 3: "W", 4: (73.0, 56.0, 0.0)}
    img.save(path, "JPEG", exif=ex)


class IngestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.out = self.tmp / "captures"

    def export(self, *extra):
        return run("--export", str(FIXTURE), "--any-page", "--out", str(self.out), *extra)

    def test_dry_run_writes_nothing(self):
        code, text, _ = self.export()
        self.assertEqual(code, 0)
        self.assertIn("dry run: 2 record(s), 1 duplicate(s)", text)
        self.assertFalse(self.out.exists())

    def test_write_is_idempotent(self):
        self.export("--write")
        first = {p.name: p.read_bytes() for p in self.out.glob("*.json")}
        self.assertEqual(len(first), 2)
        code, text, _ = self.export("--write")
        self.assertEqual(code, 0)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.glob("*.json")}, first)
        self.assertNotIn("new ", text)
        self.assertEqual(run("validate", "--dir", str(self.out))[0], 0)

    def test_duplicate_files_collapse_to_one_record(self):
        records, notes = I.build_records(I.entries_from_export(FIXTURE))
        self.assertEqual(len(records), 2)
        self.assertEqual(notes, ["a-copy.jpg duplicates capture:1111111111111111"])

    def test_gps_is_dropped_and_city_kept(self):
        records, _ = I.build_records(I.entries_from_export(FIXTURE))
        rec = records["capture:1111111111111111"]
        self.assertEqual(rec["dropped"], ["gps"])
        self.assertEqual(rec["place"], {"city": "Brooklyn"})
        blob = json.dumps(rec)
        for needle in ("40.67", "73.94", "latitude", "longitude", "GPS"):
            self.assertNotIn(needle, blob)

    def test_missing_exif_is_recorded_as_uncertainty(self):
        records, _ = I.build_records(I.entries_from_export(FIXTURE))
        rec = records["capture:2222222222222222"]
        self.assertEqual(rec["captured"], {"value": None, "precision": "unknown", "source": "none"})
        self.assertIsNone(rec["device"])
        self.assertIsNone(rec["dimensions"])
        self.assertEqual(rec["uncertainties"], ["no-capture-date", "no-device", "no-dimensions"])

    def test_dates_keep_evidence_per_field(self):
        rec = I.build_records(I.entries_from_export(FIXTURE))[0]["capture:1111111111111111"]
        self.assertEqual(rec["captured"], {"value": "2013-05-04T10:11:12", "precision": "time",
                                           "source": "exif:DateTimeOriginal"})
        self.assertEqual([e["field"] for e in rec["evidence"]], ["DateTimeOriginal", "DateTime"])
        self.assertIn("date-fields-disagree", rec["uncertainties"])

    def test_differing_record_needs_force(self):
        self.export("--write")
        path = next(self.out.glob("*.json"))
        rec = json.loads(path.read_text())
        rec["place"] = {"city": "Elsewhere"} if rec["place"] is None else None
        path.write_text(I.dump(rec))
        before = path.read_bytes()
        code, _, err = self.export("--write")
        self.assertEqual(code, 2)
        self.assertIn("--force", err)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.export("--write", "--force")[0], 0)
        self.assertNotEqual(path.read_bytes(), before)

    def test_same_content_on_two_pages_is_refused(self):
        data = json.loads(FIXTURE.read_text())
        data["captures"][1]["page"] = "pg9"
        bad = self.tmp / "bad.json"
        bad.write_text(json.dumps(data))
        code, _, err = run("--export", str(bad), "--any-page", "--out", str(self.out))
        self.assertEqual(code, 2)
        self.assertIn("conflicting page", err)

    def test_unknown_page_is_refused_unless_any_page(self):
        code, _, err = run("--export", str(FIXTURE), "--out", str(self.out))
        self.assertEqual(code, 2)
        self.assertIn("unknown page id", err)

    def test_folder_reads_exif_with_pillow_and_never_changes_images(self):
        folder = self.tmp / "photos"
        folder.mkdir()
        exif = {0x010F: "Acme", 0x0110: "Cam 2", 0x0132: "2014:01:02 03:04:05"}
        make_jpeg(folder / "pg1.jpg", "red", exif, gps=True)
        make_jpeg(folder / "pg1-copy.jpg", "red", exif, gps=True)
        make_jpeg(folder / "pg3.jpg", "blue")
        (folder / "notes.txt").write_text("not an image")
        before = {p.name: p.read_bytes() for p in folder.iterdir()}
        (self.tmp / "map.json").write_text(json.dumps({"pg1-copy.jpg": "pg1"}))
        code, text, _ = run("--folder", str(folder), "--pages-map", str(self.tmp / "map.json"),
                            "--any-page", "--out", str(self.out), "--write")
        self.assertEqual(code, 0, text)
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)
        recs = [json.loads(p.read_text()) for p in self.out.glob("*.json")]
        self.assertEqual(len(recs), 2)
        one = next(r for r in recs if r["pageId"] == "pg1")
        self.assertEqual(one["device"], {"Make": "Acme", "Model": "Cam 2"})
        self.assertEqual(one["captured"]["value"], "2014-01-02T03:04:05")
        self.assertEqual(one["dimensions"], {"width": 8, "height": 6})
        self.assertEqual(one["dropped"], ["gps"])
        self.assertNotIn("GPS", json.dumps(one))
        bare = next(r for r in recs if r["pageId"] == "pg3")
        self.assertIn("no-capture-date", bare["uncertainties"])

    def test_no_file_names_or_paths_in_records(self):
        self.export("--write")
        for p in self.out.glob("*.json"):
            text = p.read_text()
            for needle in (".jpg", "/", "a-copy"):
                self.assertNotIn(needle, text)

    def test_validator_rejects_extra_keys_and_coordinates(self):
        rec = I.build_records(I.entries_from_export(FIXTURE))[0]["capture:1111111111111111"]
        self.assertEqual(I.validate_record(rec), [])
        bad = dict(rec, gps={"latitude": 1})
        self.assertTrue(I.validate_record(bad))
        bad = dict(rec, place={"city": "X", "latitude": 1.0})
        self.assertTrue(I.validate_record(bad))
        bad = dict(rec, exif={"GPSInfo": 1})
        self.assertTrue(I.validate_record(bad))

    def test_schema_file_is_valid_json_and_names_the_same_keys(self):
        schema = json.loads((ROOT / "docs/schemas/capture-v1.schema.json").read_text())
        self.assertEqual(set(schema["required"]), I.RECORD_KEYS)
        self.assertEqual(set(schema["properties"]), I.RECORD_KEYS)
        self.assertFalse(schema["additionalProperties"])


class ReviewFixesTest(unittest.TestCase):
    def entries(self, items):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        f = d / "e.json"
        f.write_text(json.dumps({"captures": items}))
        return I.entries_from_export(f)

    SHA = "3" * 64

    def test_duplicate_merge_is_order_independent(self):
        full = {"file": "a", "page": "p", "sha256": self.SHA, "city": "Brooklyn", "width": 4, "height": 3,
                "exif": {"Model": "M", "DateTimeOriginal": "2013:05:04 10:11:12"}}
        bare = {"file": "b", "page": "p", "sha256": self.SHA, "exif": {}}
        one = I.build_records(self.entries([full, bare]))[0]
        two = I.build_records(self.entries([bare, full]))[0]
        self.assertEqual(one, two)
        rec = next(iter(one.values()))
        self.assertEqual(rec["place"], {"city": "Brooklyn"})
        self.assertEqual(rec["captured"]["value"], "2013-05-04T10:11:12")

    def test_duplicate_conflicting_values_are_refused(self):
        a = {"file": "a", "page": "p", "sha256": self.SHA, "city": "Brooklyn"}
        b = {"file": "b", "page": "p", "sha256": self.SHA, "city": "Queens"}
        with self.assertRaises(I.IngestError):
            I.build_records(self.entries([a, b]))
        a = {"file": "a", "page": "p", "sha256": self.SHA, "exif": {"Model": "X"}}
        b = {"file": "b", "page": "p", "sha256": self.SHA, "exif": {"Model": "Y"}}
        with self.assertRaises(I.IngestError):
            I.build_records(self.entries([a, b]))

    def test_undecodable_image_is_flagged_not_hidden(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        (d / "x.heic").write_bytes(b"\x00\x00\x00\x18ftypheic not decodable here")
        recs, _ = I.build_records(I.entries_from_folder(d, {}))
        rec = next(iter(recs.values()))
        self.assertIn("image-unreadable", rec["uncertainties"])
        self.assertEqual(I.validate_record(rec), [])

    def test_impossible_calendar_dates_are_not_evidence(self):
        self.assertIsNone(I.norm_date("2025:02:31 12:00:00"))
        self.assertIsNone(I.norm_date("2023:04:31 12:00:00"))
        self.assertEqual(I.norm_date("2024:02:29 12:00:00"), "2024-02-29T12:00:00")
        item = {"file": "a", "page": "p", "sha256": self.SHA,
                "exif": {"DateTimeOriginal": "2025:02:31 12:00:00", "DateTime": "2025:02:28 12:00:00"}}
        rec = next(iter(I.build_records(self.entries([item]))[0].values()))
        self.assertEqual(rec["captured"]["value"], "2025-02-28T12:00:00")

    def test_validator_requires_string_device_values(self):
        rec = next(iter(I.build_records(I.entries_from_export(FIXTURE))[0].values()))
        bad = dict(rec, device={"Model": {"latitude": 40.67, "longitude": -73.94}})
        self.assertTrue(I.validate_record(bad))

    def test_null_exif_in_export_is_ingested_as_missing(self):
        item = {"file": "a", "page": "p", "sha256": self.SHA, "exif": None}
        rec = next(iter(I.build_records(self.entries([item]))[0].values()))
        self.assertIn("no-capture-date", rec["uncertainties"])
        self.assertEqual(rec["dropped"], [])

    def test_validator_rejects_null_dates_and_nested_exif(self):
        rec = next(iter(I.build_records(I.entries_from_export(FIXTURE))[0].values()))
        bad = dict(rec, captured={"value": None, "precision": "time", "source": "exif:DateTimeOriginal"})
        self.assertTrue(I.validate_record(bad))
        bad = dict(rec, evidence=[{"field": "DateTime", "value": None, "source": "exif:DateTime"}])
        self.assertTrue(I.validate_record(bad))
        bad = dict(rec, exif={"Software": {"latitude": 40.67, "longitude": -73.94}})
        self.assertTrue(I.validate_record(bad))
        bad = dict(rec, exif={"Software": [1, 2]})
        self.assertTrue(I.validate_record(bad))

    def test_validator_requires_string_sources(self):
        rec = next(iter(I.build_records(I.entries_from_export(FIXTURE))[0].values()))
        nested = {"latitude": 40.67, "longitude": -73.94}
        self.assertTrue(I.validate_record(dict(rec, captured=dict(rec["captured"], source=nested))))
        ev = [dict(rec["evidence"][0], source=nested)] + rec["evidence"][1:]
        self.assertTrue(I.validate_record(dict(rec, evidence=ev)))
        bare = next(r for r in I.build_records(I.entries_from_export(FIXTURE))[0].values()
                    if r["captured"]["precision"] == "unknown")
        self.assertTrue(I.validate_record(dict(bare, captured=dict(bare["captured"], source=nested))))

    def test_validator_restricts_uncertainties_to_documented_values(self):
        rec = next(iter(I.build_records(I.entries_from_export(FIXTURE))[0].values()))
        self.assertTrue(I.validate_record(dict(rec, uncertainties=[{"latitude": 40.67}])))
        self.assertTrue(I.validate_record(dict(rec, uncertainties=["made-up"])))
        schema = json.loads((ROOT / "docs/schemas/capture-v1.schema.json").read_text())
        self.assertEqual(set(schema["properties"]["uncertainties"]["items"]["enum"]), set(I.UNCERTAINTIES))

    def test_truncated_jpeg_is_flagged_unreadable(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        make_jpeg(d / "t.jpg", "red", size=(256, 256))
        raw = (d / "t.jpg").read_bytes()
        (d / "t.jpg").write_bytes(raw[:len(raw) // 2])
        rec = next(iter(I.build_records(I.entries_from_folder(d, {}))[0].values()))
        self.assertIn("image-unreadable", rec["uncertainties"])

    def test_export_entry_without_page_uses_file_stem_and_null_means_unbound(self):
        ents = self.entries([{"file": "diary1.jpg", "sha256": "4" * 64},
                             {"file": "x.jpg", "page": None, "sha256": "5" * 64}])
        self.assertEqual([e["page"] for e in ents], ["diary1", None])

    def test_null_exif_values_fill_from_either_order(self):
        a = {"file": "a", "page": "p", "sha256": self.SHA, "exif": {"Model": None}}
        b = {"file": "b", "page": "p", "sha256": self.SHA, "exif": {"Model": "M"}}
        one = I.build_records(self.entries([a, b]))[0]
        two = I.build_records(self.entries([b, a]))[0]
        self.assertEqual(one, two)
        self.assertEqual(next(iter(one.values()))["device"], {"Model": "M"})

    def test_empty_page_set_still_checks_and_empty_inventory_stops_the_run(self):
        item = {"file": "a", "page": "nope", "sha256": self.SHA}
        with self.assertRaises(I.IngestError):
            I.build_records(self.entries([item]), set())
        orig = I.known_pages
        I.known_pages = lambda root=I.ROOT: set()
        self.addCleanup(setattr, I, "known_pages", orig)
        code, _, err = run("--export", str(FIXTURE), "--out", str(Path(tempfile.mkdtemp())))
        self.assertEqual(code, 2)
        self.assertIn("--any-page", err)


if __name__ == "__main__":
    unittest.main()
