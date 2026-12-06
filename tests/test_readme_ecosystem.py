"""README "Public and private" agrees with docs/ecosystem.md on which repositories are wired and their status (#625)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THIS = "journal-handwritten-web"
REPO = r"`4444J99/([A-Za-z0-9._-]+)`"


def readme_section() -> str:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    m = re.search(r"^## Public and private\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert m, "README has no 'Public and private' section"
    return m.group(1)


def status_near(text: str, repo: str) -> str:
    """'private' or 'public' when the text gives it right after the repository's name, else ''."""
    m = re.search(r"`4444J99/" + re.escape(repo) + r"`\**\s*\((private|public)\)", text)
    return m.group(1) if m else ""


def ecosystem_rows() -> dict:
    """repository -> (seam kind, status) for each table row of docs/ecosystem.md."""
    rows = {}
    for line in (ROOT / "docs" / "ecosystem.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| `4444J99/([A-Za-z0-9._-]+)`(?: \((private|public)\))?(?: \([^)]*\))? \| \*{0,2}(wired|contract|none)\*{0,2}", line)
        if m:
            rows[m.group(1)] = (m.group(3), m.group(2) or "")
    return rows


class ReadmeEcosystem(unittest.TestCase):
    def setUp(self):
        self.section = readme_section()
        self.rows = ecosystem_rows()

    def test_ecosystem_table_is_parsed(self):
        self.assertIn("versforms", self.rows)
        self.assertGreaterEqual(len(self.rows), 9)

    def test_every_repository_named_in_the_section_is_in_the_ecosystem_table(self):
        named = set(re.findall(REPO, self.section)) - {THIS}
        self.assertTrue(named)
        self.assertEqual(named - set(self.rows), set())

    def test_every_wired_repository_is_named_in_the_section(self):
        wired = {r for r, (kind, _) in self.rows.items() if kind == "wired"}
        named = set(re.findall(REPO, self.section))
        self.assertTrue(wired)
        self.assertEqual(wired - named, set())

    def test_status_stated_in_the_readme_matches_the_table(self):
        for repo in set(re.findall(REPO, self.section)) - {THIS}:
            stated = status_near(self.section, repo)
            if stated and repo in self.rows:
                self.assertEqual(self.rows[repo][1], stated, repo)

    def test_private_in_the_table_is_private_in_the_readme(self):
        for repo, (_, status) in self.rows.items():
            if status == "private":
                self.assertEqual(status_near(self.section, repo), "private", repo)

    def test_readme_does_not_call_this_repository_private(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("public by design", self.section)
        self.assertNotRegex(text, r"(?i)(?<!this )\bwhen the repository is private")

    def test_checker_detects_drift(self):
        self.assertEqual(status_near("`4444J99/x` (private)", "x"), "private")
        self.assertEqual(status_near("**`4444J99/x`** (public)", "x"), "public")
        self.assertEqual(status_near("`4444J99/x` holds", "x"), "")


if __name__ == "__main__":
    unittest.main()
