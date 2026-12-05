"""Section-drift reporting for docs/plan.md and claude/plan.md (issue #556)."""
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import plan_sync  # noqa: E402


class PlanSyncTest(unittest.TestCase):
    def fixture(self):
        root = Path(tempfile.mkdtemp())
        (root / "docs").mkdir()
        (root / "claude").mkdir()
        (root / "tools").mkdir()
        (root / "docs/plan.md").write_text("# Plan\n\n## Shared\n\n## Repository detail\n")
        (root / "claude/plan.md").write_text("# Plan\n\n## Shared\n")
        (root / plan_sync.ALLOW).write_text(json.dumps({
            "docs_only": [{"section": "## Repository detail", "reason": "Repository detail only."}],
            "claude_only": [],
        }))
        return root

    def test_reasoned_existing_drift_passes(self):
        root = self.fixture()
        self.assertEqual(plan_sync.run_check(root), [])
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(plan_sync.main(["--root", str(root), "--check"]), 0)
        self.assertIn("[allowed: Repository detail only.]", output.getvalue())

    def test_new_drift_fails_check(self):
        root = self.fixture()
        with (root / "claude/plan.md").open("a") as stream:
            stream.write("\n### New Project section\n")
        problems = plan_sync.run_check(root)
        self.assertEqual(problems, ["unlisted claude_only section: ### New Project section"])

    def test_report_mode_lists_unlisted_drift_without_failing(self):
        root = self.fixture()
        with (root / "docs/plan.md").open("a") as stream:
            stream.write("\n## Newly added\n")
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(plan_sync.main(["--root", str(root)]), 0)
        self.assertIn("## Newly added  [UNLISTED]", output.getvalue())

    def test_repository_drift_is_declared(self):
        self.assertEqual(plan_sync.run_check(ROOT), [])


if __name__ == "__main__":
    unittest.main()
