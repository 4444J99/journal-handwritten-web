"""tools/test_inventory.py on a fixture tree and on the repository (issue #680)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import test_inventory as inv  # noqa: E402


class Fixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        (self.root / "tools").mkdir()
        (self.root / "tests").mkdir()

    def tool(self, name):
        (self.root / "tools" / name).write_text("x = 1\n")

    def put_test(self, name, text):
        (self.root / "tests" / name).write_text(text)

    def allow(self, data):
        (self.root / "tools" / "test-inventory-allow.json").write_text(json.dumps(data))

    def test_import_forms_cover(self):
        for t in ("a.py", "b.py", "c.py"):
            self.tool(t)
        self.put_test("test_x.py", "import a\nfrom b import f\nimport importlib\nimportlib.import_module('c')\n")
        self.assertEqual({k: bool(v) for k, v in inv.inventory(self.root).items()}, {"a.py": True, "b.py": True, "c.py": True})

    def test_path_and_quoted_file_name_cover_but_a_bare_word_does_not(self):
        for t in ("d.py", "e.mjs", "f.py"):
            self.tool(t)
        self.put_test("test_y.py", "run('tools/d.py')\n# f is mentioned here only\n")
        self.put_test("e.test.mjs", "const T = join(ROOT, 'tools', 'e.mjs');\n")
        got = inv.inventory(self.root)
        self.assertTrue(got["d.py"] and got["e.mjs"])
        self.assertEqual(got["f.py"], [])

    def test_a_substring_of_another_name_does_not_cover(self):
        self.tool("rel.py")
        self.put_test("test_z.py", "import release_gate\n")
        self.assertEqual(inv.inventory(self.root)["rel.py"], [])

    def test_the_older_name_check_does_not_count(self):
        self.tool("g.py")
        self.put_test("test_tool_coverage.py", "import g\n")
        self.assertEqual(inv.inventory(self.root)["g.py"], [])

    def test_a_new_tool_with_neither_test_nor_entry_fails(self):
        self.tool("new.py")
        self.assertEqual(len(inv.problems(self.root)), 1)
        self.assertIn("new.py", inv.problems(self.root)[0])
        self.allow({"new.py": "needs a live browser"})
        self.assertEqual(inv.problems(self.root), [])

    def test_the_allow_list_can_only_shrink(self):
        self.tool("h.py")
        self.put_test("test_h.py", "import h\n")
        self.allow({"h.py": "no test yet", "gone.py": "was removed"})
        got = "\n".join(inv.problems(self.root))
        self.assertIn("h.py is now covered", got)
        self.assertIn("gone.py is not a tool", got)

    def test_an_entry_needs_a_reason(self):
        self.tool("i.py")
        self.allow({"i.py": "  "})
        self.assertIn("has no reason", "\n".join(inv.problems(self.root)))

    def test_a_malformed_allow_file_is_a_problem_not_a_crash(self):
        self.allow(["i.py"])
        self.assertEqual(len(inv.problems(self.root)), 1)

    def test_main_exit_codes_and_report(self):
        self.tool("j.py")
        self.assertEqual(inv.main(["--root", str(self.root), "--check"]), 1)
        self.assertEqual(inv.main(["--root", str(self.root)]), 0)
        self.allow({"j.py": "reason"})
        self.assertEqual(inv.main(["--root", str(self.root), "--check"]), 0)


class Repository(unittest.TestCase):
    def test_the_repository_has_no_unlisted_gap(self):
        self.assertEqual(inv.problems(ROOT), [])

    def test_the_gaps_named_in_the_issue_are_now_covered(self):
        got = inv.inventory(ROOT)
        for t in ("release_canonical.py", "font_rename.py", "trace_reader_marks.py",
                  "build_t08_combination_fixture.py", "backfill_cut_up_method.py"):
            self.assertTrue(got[t], t)


if __name__ == "__main__":
    unittest.main()
