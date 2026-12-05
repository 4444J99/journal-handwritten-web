"""Section-drift reporting for docs/plan.md and claude/plan.md (issue #556)."""
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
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
        with redirect_stderr(StringIO()):
            self.assertEqual(plan_sync.main(["--root", str(root), "--check"]), 1)

    def write(self, root, docs, claude):
        (root / "docs/plan.md").write_text(docs)
        (root / "claude/plan.md").write_text(claude)

    def test_stale_allowlist_entry_fails(self):
        root = self.fixture()
        (root / "claude/plan.md").write_text("# Plan\n\n## Shared\n\n## Repository detail\n")
        self.assertEqual(plan_sync.run_check(root), [
            "stale allow-list entry (no longer one-sided): docs_only: ## Repository detail"])

    def test_literal_trailing_hash_is_content(self):
        root = self.fixture()
        self.write(root, "# P\n\n## C#\n", "# P\n\n## C\n")
        self.assertEqual(plan_sync.drift(root), {"docs_only": ["## C#"], "claude_only": ["## C"]})
        self.write(root, "# P\n\n## C #\n", "# P\n\n## C\n")
        self.assertEqual(plan_sync.drift(root), {"docs_only": [], "claude_only": []})

    def test_indented_heading_counts(self):
        root = self.fixture()
        self.write(root, "# P\n\n   ## Indented\n", "# P\n")
        self.assertEqual(plan_sync.drift(root)["docs_only"], ["## Indented"])

    def test_fenced_headings_are_ignored(self):
        root = self.fixture()
        self.write(root, "# P\n\n```sh\n## Example\n```\n~~~\n## Tilde\n~~~\n## Real\n", "# P\n")
        self.assertEqual(plan_sync.drift(root)["docs_only"], ["## Real"])

    def test_repeated_heading_is_presence_not_count(self):
        root = self.fixture()
        self.write(root, "# P\n\n## Shared\n\n## Shared\n", "# P\n\n## Shared\n")
        self.assertEqual(plan_sync.drift(root), {"docs_only": [], "claude_only": []})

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
