"""Offline tests for the flaky-test ledger (#697)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import flake_ledger  # noqa: E402


class FlakeLedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads((ROOT / "tests/fixtures/flake-ledger-api.json").read_text())

    def test_pagination_is_flattened_and_flake_is_counted(self):
        runs = flake_ledger.flatten_pages(self.fixture["run_pages"])
        self.assertEqual([11, 21, 12, 31, 32], [run["id"] for run in runs])
        rows = flake_ledger.build_ledger(runs, self.fixture["jobs"], self.fixture["logs"])
        self.assertEqual(["Job", "Test"], [row["kind"] for row in rows])
        self.assertEqual("py-tests (2/6)", rows[0]["name"])
        self.assertEqual(1, rows[0]["count"])
        self.assertEqual("2026-12-01", rows[0]["first"])
        self.assertIn("test_synthetic_delay", rows[1]["name"])

    def test_real_failure_and_cancelled_run_are_not_flakes(self):
        rows = flake_ledger.build_ledger(
            flake_ledger.flatten_pages(self.fixture["run_pages"]),
            self.fixture["jobs"], self.fixture["logs"])
        names = {row["name"] for row in rows}
        self.assertNotIn("node-tests", names)
        self.assertNotIn("speed-budget", names)

    def test_render_has_required_columns_and_run_link(self):
        rows = flake_ledger.build_ledger(
            flake_ledger.flatten_pages(self.fixture["run_pages"]),
            self.fixture["jobs"], self.fixture["logs"])
        body = flake_ledger.render(rows)
        self.assertIn("Failures that later passed", body)
        self.assertIn("First seen", body)
        self.assertIn("Last seen", body)
        self.assertIn("https://example.invalid/runs/11", body)


if __name__ == "__main__":
    unittest.main()
