"""The Cloudflare Pages build installs only studio-cf/requirements-build.txt, then runs tools/check.py.
Every third-party module the gate imports must therefore be pinned there (JHW #791: PyYAML was not)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class BuildRequirements(unittest.TestCase):
    def test_pyyaml_pinned_for_workflow_audit(self):
        self.assertIn("import yaml", (ROOT / "tools" / "workflow_audit.py").read_text(encoding="utf-8"))
        text = (ROOT / "studio-cf" / "requirements-build.txt").read_text(encoding="utf-8")
        self.assertRegex(text, re.compile(r"^PyYAML==\d", re.M | re.I))


if __name__ == "__main__":
    unittest.main()
