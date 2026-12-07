"""tools/backfill_cut_up_method.py on a copy of the repository layout (issue #680)."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def dump(d):
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode()


class Backfill(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        (self.root / "tools").mkdir()
        (self.root / "site" / "data").mkdir(parents=True)
        for name in ("backfill_cut_up_method.py", "cut_up.py"):
            shutil.copy(ROOT / "tools" / name, self.root / "tools" / name)
        self.j = self.root / "site" / "data" / "j.json"

    def write(self, versions):
        self.j.write_bytes(dump({"pieces": [{"id": "p001", "V": versions}]}))

    def run_tool(self):
        return subprocess.run([sys.executable, str(self.root / "tools" / "backfill_cut_up_method.py")], capture_output=True, text=True)

    def test_adds_method_original_only_where_missing(self):
        self.write([{"id": "a", "s": "j", "d": None}, {"id": "b", "s": "j", "d": None, "method": "original"}])
        p = self.run_tool()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("backfilled 1 versions", p.stdout)
        got = json.loads(self.j.read_bytes())["pieces"][0]["V"]
        self.assertEqual([v["method"] for v in got], ["original", "original"])

    def test_second_run_changes_nothing(self):
        self.write([{"id": "a", "s": "j", "d": None}])
        self.run_tool()
        first = self.j.read_bytes()
        p = self.run_tool()
        self.assertIn("backfilled 0 versions", p.stdout)
        self.assertEqual(self.j.read_bytes(), first)

    def test_refuses_a_file_that_does_not_round_trip(self):
        self.j.write_bytes(b'{"pieces": [{"id": "p", "V": [{"id": "a"}]}]}')  # spaces: not the compact form
        before = self.j.read_bytes()
        p = self.run_tool()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("round-trip", p.stderr)
        self.assertEqual(self.j.read_bytes(), before)

    def test_refuses_src_on_a_version_that_is_not_a_cut_up(self):
        self.write([{"id": "a", "s": "j", "d": None, "src": [None]}])
        before = self.j.read_bytes()
        p = self.run_tool()
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.j.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
