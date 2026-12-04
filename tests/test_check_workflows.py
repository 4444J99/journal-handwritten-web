"""The workflows that run tools/check.py provide what it imports (Codex 4758863909 on #296).

Once a corrections log is committed, tools/check.py reaches tools/corrections.py's edition check,
which imports build_edition.py and so Pillow. A workflow that runs the check without installing
Pillow would fail with ModuleNotFoundError on normal use of the feature.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"


def action_use(text: str, action: str):
    """The match of `action` used with a pinned major tag (`@vN`); version-agnostic (pinning is enforced by test_workflow_pins)."""
    return re.search(re.escape(action) + r"@v\d+\b", text)


class CheckWorkflows(unittest.TestCase):
    def test_action_use_does_not_depend_on_the_major_version(self):
        for version in ("v4", "v6", "v99"):
            text = "uses: actions/cache/save@%s\n" % version
            self.assertIsNotNone(action_use(text, "actions/cache/save"), version)
        self.assertIsNone(action_use("uses: actions/cache/save@main\n", "actions/cache/save"))
        self.assertIsNone(action_use("uses: actions/cache/save\n", "actions/cache/save"))

    def test_every_check_run_installs_pillow_on_a_managed_python_first(self):
        found = 0
        for wf in sorted(WORKFLOWS.glob("*.yml")):
            text = wf.read_text(encoding="utf-8")
            for job in re.split(r"\n  [A-Za-z0-9_-]+:\n", text):
                if "run: python3 tools/check.py" not in job:
                    continue
                found += 1
                before = job.split("run: python3 tools/check.py", 1)[0]
                self.assertIn("actions/setup-python@", before, wf.name)
                self.assertRegex(before, r'pip install "Pillow', wf.name)
        self.assertGreaterEqual(found, 2)

    def test_external_links_workflow_is_scheduled_and_can_report_one_labelled_issue(self):
        text = (WORKFLOWS / "external-links.yml").read_text(encoding="utf-8")
        self.assertIn("schedule:", text)
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("issues: write", text)
        self.assertIn("python3 tools/external_links.py", text)
        self.assertIn("labels: ['links']", text)
        self.assertIn("issues.update", text)
        self.assertIn("issues.create", text)
        self.assertIn("group: external-links", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIsNotNone(action_use(text, "actions/cache/restore"))
        save = action_use(text, "actions/cache/save")
        self.assertIsNotNone(save)
        self.assertIn("failure.kind === 'permanent_redirect' && failure.destination", text)
        self.assertIn("moved to ${failure.destination}", text)
        self.assertLess(save.start(), text.index("Return the link-check result"))


if __name__ == "__main__":
    unittest.main()
