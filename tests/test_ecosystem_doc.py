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
        # A repository marked `none` is not referenced by any tool: no owner/repo, path segment or .git
        # remote, and no bare hyphenated name. "chaucer" alone is also a poet's name (the committee seat
        # in tools/committee.py, #203), so a one-word name counts only in a repository-shaped reference.
        tools = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in (ROOT / "tools").glob("*.py"))
        for repo in ("narratological-algorithmic-lenses", "atomic-substrata", "chaucer", "hand-script",
                     "discourse-of-course"):
            name = re.escape(repo)
            shapes = [rf"/{name}(?![\w-])", rf"(?<![\w-]){name}(?:/|\.git\b)"]
            if "-" in repo:
                shapes.append(rf"(?<![\w-]){name}(?![\w-])")
            self.assertIsNone(re.search("|".join(shapes), tools, re.I), repo)

    def test_repository_reference_shapes(self):
        # the shapes the check above looks for, on made-up text
        for text, found in (("see 4444J99/chaucer", True), ("clone chaucer.git", True), ("../chaucer/x", True),
                            ('("chaucer", "Canterbury")', False), ("chaucer-canterbury", False)):
            hit = re.search(r"/chaucer(?![\w-])|(?<![\w-])chaucer(?:/|\.git\b)", text, re.I)
            self.assertEqual(bool(hit), found, text)

    def test_never_names_the_music_project(self):
        import facsimile_post
        self.assertFalse(facsimile_post.names_music_project(self.text))


if __name__ == "__main__":
    unittest.main()
