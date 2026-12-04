"""AGENTS.md cannot drift from CLAUDE.md, and what it names exists (#518).

AGENTS.md is the rule file for non-Claude workers. Three checks:

1. Each bullet of the "Every session logs itself", "Standing rules (author)" and "Daily facsimile
   release" sections of CLAUDE.md is a complete bullet of the same section of AGENTS.md. Only those
   sections are compared, and only in that direction: AGENTS.md may add bullets (it also has its own
   sections); CLAUDE.md's other sections are not checked.
2. Every repository path AGENTS.md names exists (the path rules are those of tests/test_readme_paths.py,
   imported, not copied).
3. Every `python3 tools/...` command AGENTS.md names points to a tool that exists, and every
   `--only` suite it names is a suite of tools/ci_local.py.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tools"))

from test_readme_paths import candidates  # noqa: E402

CLAUDE = ROOT / "CLAUDE.md"
AGENTS = ROOT / "AGENTS.md"

# named on purpose although absent: retired by docs/manifest.md, and CLAUDE.md says the same
RETIRED = {"MANIFEST.sha256"}


def section_bullets(text: str, heading: str) -> list[str]:
    """The top-level bullets under '## heading', each joined with its continuation lines."""
    m = re.search(r"^## " + re.escape(heading) + r"\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        return []
    out: list[str] = []
    for line in m.group(1).splitlines():
        if line.startswith("- "):
            out.append(line)
        elif line.startswith("  ") and out:
            out[-1] += "\n" + line
    return out


class AgentsMd(unittest.TestCase):
    def setUp(self):
        self.assertTrue(AGENTS.is_file(), "AGENTS.md is missing")
        self.claude = CLAUDE.read_text(encoding="utf-8")
        self.agents = AGENTS.read_text(encoding="utf-8")

    def test_standing_rules_are_verbatim(self):
        for heading in ("Standing rules (author)", "Every session logs itself", "Daily facsimile release"):
            bullets = section_bullets(self.claude, heading)
            self.assertTrue(bullets, f"CLAUDE.md has no bullets under {heading!r}")
            self.assertIn(f"## {heading}", self.agents, f"AGENTS.md lacks the section {heading!r}")
            carried = section_bullets(self.agents, heading)
            for b in bullets:
                with self.subTest(heading=heading, bullet=b[:60]):
                    self.assertIn(b, carried, f"AGENTS.md does not carry this CLAUDE.md bullet whole, in that section: {b}")

    def test_named_paths_exist(self):
        found = candidates(self.agents)
        self.assertGreater(len(found), 8)
        for p in sorted(found):
            if p in RETIRED:
                self.assertFalse((ROOT / p).exists(), f"{p} is back: drop it from RETIRED or git rm it")
                continue
            with self.subTest(path=p):
                if "/" not in p:
                    self.assertTrue(any(ROOT.rglob(p)), f"AGENTS.md names {p}, which is nowhere in the repository")
                else:
                    self.assertTrue((ROOT / p).exists(), f"AGENTS.md names {p}, which does not exist")

    def test_named_commands_exist(self):
        commands = re.findall(r"`python3 (tools/[\w./-]+)", self.agents)
        self.assertGreaterEqual(len(commands), 2)
        for tool in commands:
            with self.subTest(tool=tool):
                self.assertTrue((ROOT / tool).is_file(), f"AGENTS.md runs {tool}, which does not exist")
        suites = re.search(r"^SUITES = \[(.*?)\]", (ROOT / "tools" / "ci_local.py").read_text(encoding="utf-8"), re.M)
        known = set(re.findall(r'"([\w-]+)"', suites.group(1)))
        for name in re.findall(r"--only ([\w-]+)", self.agents):
            with self.subTest(suite=name):
                self.assertIn(name, known, f"AGENTS.md names the suite {name}, which tools/ci_local.py lacks")

    def test_covers_required_topics(self):
        for needle in ("tools/check.py", "tools/ci_local.py", "--write", "manifest/", "Left open",
                       "docs/tools.md", "docs/release-daily.md", "docs/decisions.md", "docs/asks.md",
                       "codex/", "own word"):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.agents)

    def test_parser_reads_bullets(self):
        text = "## A\n- one\n  more\n- two\n\n## B\n- x\n"
        self.assertEqual(section_bullets(text, "A"), ["- one\n  more", "- two"])


if __name__ == "__main__":
    unittest.main()
