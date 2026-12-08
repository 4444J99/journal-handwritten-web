"""tools/edition_pipeline_drill.py (JHW #738): the public-build auditors compose across incremental releases.

Synthetic fixtures only (tests/test_feeds.py's repository builder). Offline.
    python3 -m unittest tests.test_edition_pipeline_drill -v
"""
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "tools"))
sys.path.insert(0, str(TESTS))
import build_public  # noqa: E402
import edition_pipeline_drill as drill  # noqa: E402


class DrillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="drill-test-"))
        cls.report = drill.drill(cls.tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_clean_releases_pass_every_stage(self):
        self.assertEqual(drill.verdict(self.report), [])
        self.assertEqual([r["pieces"] for r in self.report["releases"]], [["p001"], ["p001", "p003"]])
        for rel in self.report["releases"]:
            self.assertEqual(sorted(rel["findings"]),
                             ["asset_graph_check", "coordinates", "feed_validate", "image_metadata_audit",
                              "origin_audit", "public_headers", "third_party"])

    def test_no_drop_guard(self):
        nd = self.report["no_drop"]
        self.assertFalse(nd["upgrade"]["refused"])
        self.assertTrue(nd["withdrawal"]["refused"])
        self.assertEqual(nd["withdrawal"]["unapproved"], ["p001"])
        self.assertFalse(nd["withdrawal_allowed"]["refused"])

    def test_each_injected_regression_is_caught_by_its_auditor(self):
        self.assertEqual(sorted(self.report["injections"]), sorted(drill.INJECTIONS))
        for kind, row in self.report["injections"].items():
            self.assertTrue(row["caught"], kind)

    def test_coordinates_check_reports_private_text_and_a_missing_module(self):
        out = self.tmp / "release-2"
        bad = self.tmp / "coords-bad"
        shutil.copytree(out, bad)
        (bad / "reader-coords.js").unlink()
        (bad / "data" / "stray.txt").write_text("SENTINEL-note-pg1 and SENTINEL-p002", encoding="utf-8")
        found = drill.coordinates(bad, ["p001", "p003"])
        self.assertTrue(any("reader-coords.js: missing" in f for f in found))
        self.assertTrue(any("stray.txt" in f and "SENTINEL-note-" in f for f in found))
        self.assertTrue(any("stray.txt" in f and "SENTINEL-p002" in f for f in found))

    def test_classic_script_loading_of_the_module_is_rejected(self):
        bad = self.tmp / "coords-classic"
        shutil.copytree(self.tmp / "release-2", bad)
        page = bad / "index.html"
        page.write_text(page.read_text(encoding="utf-8").replace('type="module" ', ""), encoding="utf-8")
        self.assertTrue(any("as a module" in f for f in drill.coordinates(bad, ["p001", "p003"])))

    def test_verdict_names_a_missed_injection_and_an_allowed_refusal(self):
        report = json.loads(json.dumps(self.report))
        report["injections"]["dangling-asset"]["caught"] = False
        report["no_drop"]["withdrawal"]["refused"] = False
        found = drill.verdict(report)
        self.assertEqual(len(found), 2)

    def test_no_drop_verdict_is_the_commands_rule(self):
        out = self.tmp / "release-2"
        self.assertEqual(build_public.no_drop_verdict(["p001", "p009"], out, []), {"drops": ["p009"], "unapproved": ["p009"]})
        self.assertEqual(build_public.no_drop_verdict(["p001", "p009"], out, ["p009"]), {"drops": ["p009"], "unapproved": []})

    def test_main_json_is_deterministic_and_exits_zero(self):
        runs = []
        for _ in range(2):
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(drill.main(["--json"]), 0)
            runs.append(buf.getvalue())
        self.assertEqual(runs[0], runs[1])
        self.assertTrue(json.loads(runs[0])["ok"])
        self.assertNotIn("/tmp", runs[0])

    def test_real_release_list_is_untouched(self):
        path = Path(__file__).resolve().parent.parent / "release" / "public.json"
        before = path.read_bytes()
        with redirect_stdout(io.StringIO()):
            drill.main([])
        self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
