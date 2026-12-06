"""Fixture tests for tools/skip_budget.py (issue #647)."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from tools import skip_budget


class SkipBudgetFixtures(unittest.TestCase):
    def run_fixture(self, budget, reasons, output):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "budget.json"
            saved = root / "tests.txt"
            config.write_text(json.dumps({"budget": budget, "allowed_reasons": reasons}), encoding="utf-8")
            saved.write_text(output, encoding="utf-8")
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = skip_budget.main(["--budget", str(config), "--input", str(saved)])
            return code, stdout.getvalue(), config.read_text(encoding="utf-8")

    def test_new_unlisted_skip_fails(self):
        code, report, _ = self.run_fixture(0, [], "test_new (test_fixture.Case.test_new) ... skipped 'new dependency absent'\n")
        self.assertEqual(code, 1)
        self.assertIn("test_fixture.Case.test_new", report)
        self.assertIn("exceed budget by 1", report)

    def test_listed_reason_passes_and_is_still_reported(self):
        code, report, _ = self.run_fixture(0, ["optional service absent"], "test_ok (test_fixture.Case.test_ok) ... skipped 'optional service absent'\n")
        self.assertEqual(code, 0)
        self.assertIn("[listed reason]", report)
        self.assertIn("0 chargeable, 1 total", report)

    def test_fewer_skips_do_not_rewrite_or_lower_the_budget(self):
        code, report, before = self.run_fixture(3, [], "")
        self.assertEqual(code, 0)
        self.assertIn("budget 3", report)
        self.assertEqual(json.loads(before)["budget"], 3)

    def test_multiple_inputs_are_combined(self):
        text = "test_a (fixture.Case.test_a) ... skipped 'same reason'\n"
        self.assertEqual(skip_budget.parse_output(text + text), [("test_a (fixture.Case.test_a)", "same reason")] * 2)

    def test_double_quoted_reason_with_apostrophe_is_parsed(self):
        text = 'test_a (fixture.Case.test_a) ... skipped "tool isn\'t installed"\n'
        self.assertEqual(skip_budget.parse_output(text), [("test_a (fixture.Case.test_a)", "tool isn't installed")])

    def test_docstring_and_plain_verbose_skips_keep_test_identities(self):
        text = """test_doc (fixture.Case.test_doc)
Explains the behavior. ... skipped 'dependency absent'
test_plain (fixture.Case.test_plain) ... skipped 'other dependency absent'
"""
        self.assertEqual(skip_budget.parse_output(text), [
            ("test_doc (fixture.Case.test_doc)", "dependency absent"),
            ("test_plain (fixture.Case.test_plain)", "other dependency absent"),
        ])

    def test_boolean_budget_is_rejected_but_non_negative_integers_are_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "budget.json"
            for invalid in (True, False):
                config.write_text(json.dumps({"budget": invalid}), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "non-negative integer"):
                    skip_budget.load_budget(config)
            for valid in (0, 1):
                config.write_text(json.dumps({"budget": valid}), encoding="utf-8")
                self.assertEqual(skip_budget.load_budget(config), (valid, set()))

    def test_discovery_makes_the_supplied_repository_root_importable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "root_support.py").write_text("VALUE = 1\n", encoding="utf-8")
            (root / "tests" / "test_import.py").write_text(
                "import root_support\nimport unittest\n"
                "class ImportTest(unittest.TestCase):\n"
                "    def test_import(self): self.assertEqual(root_support.VALUE, 1)\n",
                encoding="utf-8",
            )
            _, successful = skip_budget.discover(root)
            self.assertTrue(successful)

    def test_chat_record_is_in_the_table_and_describes_the_ceiling(self):
        root = Path(__file__).resolve().parent.parent
        index = (root / "docs" / "chats" / "README.md").read_text(encoding="utf-8")
        row = "[CI ffmpeg coverage and skipped-test budget]"
        self.assertIn(row, index.split("## Repository state", 1)[0])
        self.assertIn("exceed the budget ceiling", next(line for line in index.splitlines() if row in line))
        record = (root / "docs" / "chats" / "2026-12-06-ffmpeg-skip-budget.md").read_text(encoding="utf-8")
        author, plan = record.split("## Author decisions", 1)[1].split("## Plan / next steps", 1)
        self.assertNotIn("Requirement from", author)
        self.assertIn("Agent-recorded requirement from workforce issue #647", plan)
        self.assertIn("exceed the budget ceiling", plan)

    def test_cli_accepts_several_files_after_one_input_like_the_workflow(self):
        import subprocess
        import sys
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            config = tmp / "budget.json"
            config.write_text(json.dumps({"budget": 2, "allowed_reasons": []}), encoding="utf-8")
            files = []
            for i in range(3):
                f = tmp / f"shard{i}.txt"
                f.write_text(f"test_{i} (fixture.Case.test_{i}) ... skipped 'absent {i}'\n", encoding="utf-8")
                files.append(str(f))
            run = subprocess.run([sys.executable, str(root / "tools" / "skip_budget.py"), "--budget", str(config),
                                  "--input", *files], capture_output=True, text=True)
            self.assertEqual(run.returncode, 1, run.stderr)
            self.assertIn("3 chargeable, 3 total, budget 2", run.stdout)
            config.write_text(json.dumps({"budget": 3, "allowed_reasons": []}), encoding="utf-8")
            run = subprocess.run([sys.executable, str(root / "tools" / "skip_budget.py"), "--budget", str(config),
                                  "--input", *files], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_committed_budget_has_no_blanket_dependency_exemption(self):
        budget, allowed = skip_budget.load_budget(skip_budget.DEFAULT_BUDGET)
        self.assertGreater(budget, 0)
        self.assertNotIn("Pillow/numpy/scipy required", allowed)


if __name__ == "__main__":
    unittest.main()
