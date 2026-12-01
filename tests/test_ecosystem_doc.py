"""docs/ecosystem.md stays true to this repository (journal-handwritten-web #206)."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "ecosystem.md"
sys.path.insert(0, str(ROOT / "tools"))

# The nine repositories the author named in #206.
NAMED = ("versforms", "narratological-algorithmic-lenses", "atomic-substrata", "linguistic-atomization-framework",
         "discourse-of-course", "chaucer", "chaucer-canterbury", "journal-handwritten-web", "hand-script")
PATH_RE = re.compile(r"`((?:tools|docs|source|release|studio|studio-cf|audio_build|tests)/[^`\s]*|README\.md)`")


def repo_reference(repo: str) -> "re.Pattern":
    """How a tool would name the repository: a hyphenated name anywhere, a one-word name (`chaucer`, also a
    poet the thesis committee seats, #203) only as an owner/repo pair, a URL or a path segment."""
    if "-" in repo:
        return re.compile(r"(?<![\w-])" + re.escape(repo) + r"(?![\w-])")
    return re.compile(r"(?:[\w.-]+/|\.\./|~/[\w./-]*?)" + re.escape(repo) + r"(?:\.git)?(?![\w-])")


class EcosystemDoc(unittest.TestCase):
    def setUp(self):
        self.text = DOC.read_text(encoding="utf-8")

    def test_every_cited_path_exists(self):
        paths = PATH_RE.findall(self.text)
        self.assertGreater(len(paths), 10)
        missing = [p for p in paths if not (ROOT / p.rstrip("/")).exists()]
        self.assertEqual(missing, [])

    def test_every_named_repository_has_a_row(self):
        rows = {m.group(1) for m in re.finditer(r"^\| `4444J99/([a-z0-9-]+)`", self.text, re.M)}
        self.assertEqual(set(NAMED) - rows, set())

    def test_every_row_states_a_seam_kind(self):
        for line in self.text.splitlines():
            if line.startswith("| `4444J99/") or line.startswith("| the scan-origin"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                self.assertTrue(cells[1] == "this repository" or re.match(r"\*\*(wired|contract|none)\*\*", cells[1]),
                                line)

    def test_wired_claims_match_the_code(self):
        self.assertIn("4444J99/versforms", (ROOT / "tools" / "build_public.py").read_text(encoding="utf-8")
                      + (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn("linguistic-atomization", (ROOT / "tools" / "linguistic_packet.py").read_text(encoding="utf-8"))
        self.assertIn("tool-notes-docs-capture", (ROOT / "tools" / "match_witnesses.py").read_text(encoding="utf-8"))

    def test_none_claims_match_the_code(self):
        # a repository marked `none` is not named by any tool
        tools = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in (ROOT / "tools").glob("*.py"))
        for repo in ("narratological-algorithmic-lenses", "atomic-substrata", "chaucer", "hand-script",
                     "discourse-of-course"):
            self.assertIsNone(repo_reference(repo).search(tools), repo)

    def test_repo_reference(self):
        # a poet's name is not the repository: tools/committee.py seats Chaucer by the slug "chaucer" (#203)
        for text in ('("chaucer", "Canterbury", "Geoffrey Chaucer")', "chaucer-canterbury", "a chaucer seat"):
            self.assertIsNone(repo_reference("chaucer").search(text), text)
        for text in ("4444J99/chaucer", "https://github.com/someone/chaucer.git", "../chaucer/x", "~/Workspace/chaucer"):
            self.assertIsNotNone(repo_reference("chaucer").search(text), text)
        # a hyphenated repository name is distinctive enough to count wherever it appears
        self.assertIsNotNone(repo_reference("hand-script").search('"hand-script"'))

    def test_never_names_the_music_project(self):
        import facsimile_post
        self.assertFalse(facsimile_post.names_music_project(self.text))


if __name__ == "__main__":
    unittest.main()
