"""tools/tools_index.py against a fixture directory (issue #500)."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import tools_index  # noqa: E402


class ToolsIndexTest(unittest.TestCase):
    def make(self, headless=False):
        d = Path(tempfile.mkdtemp())
        (d / "tools").mkdir()
        (d / "docs").mkdir()
        (d / "tools" / "alpha.py").write_text('#!/usr/bin/env python3\n"""Alpha does a thing (issue #7).\n\n    python3 tools/alpha.py --go\n"""\n')
        (d / "tools" / "beta.mjs").write_text("#!/usr/bin/env node\n// Beta checks | a thing.\n//   node tools/beta.mjs x\nimport fs from 'node:fs';\n")
        if headless:
            (d / "tools" / "gamma.py").write_text("print('no header')\n")
        (d / "docs" / "notes.md").write_text("Run tools/alpha.py first.\n")
        return d

    def test_rows(self):
        text, problems = tools_index.build(self.make())
        self.assertEqual(problems, [])
        self.assertIn("| `alpha.py` | Alpha does a thing (issue #7). | `python3 tools/alpha.py --go` | #7 | [notes.md](notes.md) |", text)
        self.assertIn("| `beta.mjs` | Beta checks \\| a thing. | `node tools/beta.mjs x` | — | — |", text)

    def test_headless_tool_is_a_problem(self):
        _, problems = tools_index.build(self.make(headless=True))
        self.assertEqual(len(problems), 1)
        self.assertIn("tools/gamma.py", problems[0])

    def test_stale_and_fresh(self):
        d = self.make()
        self.assertTrue(any("missing" in p for p in tools_index.run_check(d)))
        self.assertEqual(tools_index.main(["--root", str(d), "--write"]), 0)
        self.assertEqual(tools_index.run_check(d), [])
        (d / "tools" / "beta.mjs").write_text("// Beta changed.\n")
        self.assertTrue(any("stale" in p for p in tools_index.run_check(d)))

    def test_repository_index_is_current(self):
        self.assertEqual(tools_index.run_check(ROOT), [])


if __name__ == "__main__":
    unittest.main()
