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


class CheckWorkflows(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
