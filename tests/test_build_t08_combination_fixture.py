"""tools/build_t08_combination_fixture.py writes a verified synthetic fixture (issue #680)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "build_t08_combination_fixture.py"
sys.path.insert(0, str(ROOT / "tools"))
import source_regions as sr  # noqa: E402


class CombinationFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls._tmp.name) / "fixture.json"
        cls.run1 = subprocess.run([sys.executable, str(TOOL), "--out", str(cls.out)], capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_it_succeeds_and_reports_what_it_wrote(self):
        self.assertEqual(self.run1.returncode, 0, self.run1.stderr)
        self.assertIn("wrote", self.run1.stdout)

    def test_the_fixture_is_marked_synthetic_and_verifies(self):
        data = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(data["status"], "synthetic-fixture-for-tests-not-authored-work")
        self.assertIn("Synthetic combination fixture", data["scope"]["note"])
        self.assertTrue(sr.verify_manifest(data)["ok"])
        self.assertEqual(data["integrity"]["content_sha256"], sr.canonical_sha256({k: v for k, v in data.items() if k != "integrity"}))

    def test_it_declares_a_method_per_kind_and_no_generation(self):
        data = json.loads(self.out.read_text(encoding="utf-8"))
        kinds = {m["kind"] for m in data["methods"]}
        self.assertIn("author-cut", kinds)
        self.assertIn("book-cipher", kinds)
        cut = next(m for m in data["methods"] if m["kind"] == "author-cut")
        self.assertIs(cut["parameters"]["language_model"], False)

    def test_a_second_run_writes_the_same_bytes(self):
        again = self.out.with_name("again.json")
        p = subprocess.run([sys.executable, str(TOOL), "--out", str(again)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(again.read_bytes(), self.out.read_bytes())

    def test_a_missing_manifest_fails(self):
        p = subprocess.run([sys.executable, str(TOOL), "--manifest", str(self.out.with_name("nope.json")), "--out", str(self.out.with_name("x.json"))], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()
