"""Tests for tools/chat_record.py (#646), including an actual two-branch Git conflict."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import chat_record as cr  # noqa: E402
import check  # noqa: E402

README = """# Chat log

Intro.

| Date | Chat | Status |
|---|---|---|
| 2026-12-01 | [Base](2026-12-01-base.md) | Done. |

After the table.
"""


class ChatRecord(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.chats = self.root / "docs" / "chats"
        self.chats.mkdir(parents=True)
        (self.chats / "README.md").write_text(README)

    def tearDown(self):
        self.temp.cleanup()

    def test_new_writes_complete_scaffold_and_sorted_row(self):
        record, _ = cr.new(self.root, "scaffold-tool", "2026-12-03")
        body = record.read_text()
        for heading in ("## Produced", "## Author decisions", "## Plan / next steps", "## Status"):
            self.assertIn(heading, body)
        readme = (self.chats / "README.md").read_text()
        self.assertLess(readme.index("2026-12-03-scaffold-tool.md"), readme.index("2026-12-01-base.md"))
        self.assertTrue(readme.endswith("After the table.\n"))
        self.assertEqual(check.record_conflicts(self.root), [])

    def test_new_refuses_bad_inputs_and_existing_record(self):
        for slug, date in (("Bad_Slug", "2026-12-03"), ("okay", "2026-02-30")):
            with self.subTest(slug=slug, date=date), self.assertRaises(cr.Refused):
                cr.new(self.root, slug, date)
        cr.new(self.root, "okay", "2026-12-03")
        with self.assertRaises(cr.Refused):
            cr.new(self.root, "okay", "2026-12-03")

    def git(self, *args, check=True):
        return subprocess.run(["git", *args], cwd=self.root, text=True, capture_output=True, check=check)

    def test_resolve_real_two_branch_conflict_and_restores_stranded_row(self):
        self.git("init", "-q", "--initial-branch=master")
        self.git("config", "user.email", "fixture" + "@" + "example.invalid")
        self.git("config", "user.name", "Fixture")
        (self.chats / "2026-12-01-base.md").write_text("base\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "first")
        cr.new(self.root, "first", "2026-12-03")
        self.git("add", ".")
        self.git("commit", "-qm", "first")
        self.git("checkout", "-q", "master")
        cr.new(self.root, "second", "2026-12-03")
        self.git("add", ".")
        self.git("commit", "-qm", "second")
        merge = self.git("merge", "first", check=False)
        self.assertNotEqual(merge.returncode, 0)
        path = self.chats / "README.md"
        # Reproduce a row that a prior manual resolution left below the table.
        stranded = "| 2026-11-30 | [Stranded](2026-11-30-stranded.md) | Done. |\n"
        path.write_text(path.read_text() + stranded)
        cr.resolve(path)
        result = path.read_text()
        for name in ("2026-12-03-first.md", "2026-12-03-second.md", "2026-12-01-base.md",
                     "2026-11-30-stranded.md"):
            self.assertEqual(result.count(name), 1)
        self.assertNotIn("<<<<<<<", result)
        self.assertLess(result.index("2026-11-30-stranded.md"), result.index("After the table."))
        positions = [result.index(name) for name in (
            "2026-12-03-second.md", "2026-12-03-first.md",
            "2026-12-01-base.md", "2026-11-30-stranded.md",
        )]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(check.record_conflicts(self.root), [])

    def test_resolve_deduplicates_by_record_filename(self):
        conflict = README.replace(
            "| 2026-12-01 |",
            "<<<<<<< ours\n| 2026-12-01 |") .replace(
            "| Done. |\n\nAfter", "| Done. |\n=======\n| 2026-12-01 | [Other title](2026-12-01-base.md) | Other. |\n>>>>>>> theirs\n\nAfter")
        result = cr.resolved(conflict)
        self.assertEqual(result.count("2026-12-01-base.md"), 1)

    def test_resolve_refuses_conflict_outside_table_without_writing(self):
        path = self.chats / "README.md"
        bad = path.read_text() + "<<<<<<< ours\nprose\n=======\nother prose\n>>>>>>> theirs\n"
        path.write_text(bad)
        with self.assertRaises(cr.Refused):
            cr.resolve(path)
        self.assertEqual(path.read_text(), bad)

    def test_resolve_refuses_row_shaped_conflict_after_table(self):
        row = "| 2026-12-02 | [A](2026-12-02-a.md) | Done. |"
        conflict = README + f"<<<<<<< ours\n{row}\n=======\n{row}\n>>>>>>> theirs\n"
        with self.assertRaises(cr.Refused):
            cr.resolved(conflict)


if __name__ == "__main__":
    unittest.main()
