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


if __name__ == "__main__":
    unittest.main()
