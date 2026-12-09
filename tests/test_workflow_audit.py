"""Regression tests for tools/workflow_audit.py (issue #755)."""
import json
from pathlib import Path
import tempfile
import unittest

from tools import workflow_audit


GOOD = """name: fixture
on: push
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: python3 tools/check.py
"""


class WorkflowAuditTests(unittest.TestCase):
    def audit(self, source, allow=None):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            workflow = root / "fixture.yml"
            workflow.write_text(source)
            allow_path = root / "allow.json"
            allow_path.write_text(json.dumps(allow or {}))
            return workflow_audit.audit([workflow], allow_path)

    def test_clean_workflow_passes(self):
        self.assertEqual([], self.audit(GOOD))

    def test_rule_one_requires_least_privilege_permissions(self):
        missing = GOOD.replace("permissions:\n  contents: read\n", "")
        self.assertTrue(any("no top-level or per-job permissions" in p for p in self.audit(missing)))

        broad = GOOD.replace("contents: read", "contents: write")
        self.assertTrue(any("unneeded write permission: contents" in p for p in self.audit(broad)))

    def test_rule_two_rejects_pr_target_checkout_of_pr_code(self):
        source = GOOD.replace("on: push", "on: pull_request_target").replace(
            "- uses: actions/checkout@v4", "- uses: actions/checkout@v4\n        with:\n          ref: ${{ github.event.pull_request.head.sha }}"
        )
        self.assertTrue(any("checks out pull-request code" in p for p in self.audit(source)))

    def test_rule_three_rejects_unpinned_third_party_action(self):
        source = GOOD.replace("actions/checkout@v4", "vendor/example@v2")
        self.assertTrue(any("unpinned or unlisted action" in p for p in self.audit(source)))
        self.assertEqual([], self.audit(source, {"vendor/example@v2": "Upstream does not publish immutable refs."}))

    def test_rule_four_rejects_echo_and_command_line_secrets(self):
        for command, expected in (
            ('echo "$TOKEN"', "echoes secret"),
            ('curl -H "Authorization: $TOKEN" https://example.invalid', "passes secret"),
        ):
            with self.subTest(command=command):
                source = GOOD.replace(
                    "- run: python3 tools/check.py",
                    "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n          " + command,
                )
                self.assertTrue(any(expected in p for p in self.audit(source)))

    def test_workflow_level_secret_env_is_checked(self):
        source = GOOD.replace(
            "jobs:", "env:\n  TOKEN: ${{ secrets.TOKEN }}\njobs:"
        ).replace("- run: python3 tools/check.py", '- run: echo "$TOKEN"')
        self.assertTrue(any("echoes secret" in p for p in self.audit(source)))

    def test_reusable_workflow_reference_is_validated(self):
        source = GOOD.replace(
            "    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - run: python3 tools/check.py\n",
            "    uses: vendor/repo/.github/workflows/build.yml@main\n",
        )
        self.assertTrue(any("unpinned or unlisted action" in p for p in self.audit(source)))
        pinned = source.replace("@main", "@" + "a" * 40)
        self.assertEqual([], self.audit(pinned))

    def test_ci_workflows_install_pyyaml(self):
        root = Path(__file__).resolve().parent.parent / ".github/workflows"
        for name in ("check.yml", "pages.yml"):
            self.assertIn("PyYAML", (root / name).read_text(), name)


if __name__ == "__main__":
    unittest.main()
