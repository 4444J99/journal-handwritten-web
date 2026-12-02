"""docs/sigla.md (#455): every genesis siglum and lane letter the code and README use is on the page,
and every path the page cites exists."""
import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import tei_emit  # noqa: E402
import validate_coord  # noqa: E402

PAGE = ROOT / "docs" / "sigla.md"
CITED_PATH = re.compile(r"`((?:docs|tools|tests|source|site|studio|release|README\.md)[^`\s<>…*]*)`")
LINK = re.compile(r"\]\(([^)#\s]+)\)")


def char_class(pattern: str, group: str) -> set[str]:
    """The letters of a named group's character class, e.g. (?P<genesis>[CS]) -> {C, S}."""
    m = re.search(r"\(\?P<" + group + r">\[([A-Z]+)\]\)", pattern)
    if not m:
        raise AssertionError(f"no [..] class for group {group} in {pattern!r}")
    return set(m.group(1))


def genesis_sigla() -> dict[str, set[str]]:
    """Genesis sigla per source, read from the validators' and builders' own constants."""
    out = {"tools/validate_coord.py PIECE_RE": char_class(validate_coord.PIECE_RE.pattern, "genesis"),
           "tools/tei_emit.py GENESIS_NAMES": set(tei_emit.GENESIS_NAMES)}
    src = (ROOT / "tools" / "validate_coord.py").read_text(encoding="utf-8")
    m = re.search(r'ast\.get\("genesis_class"\) not in (\([^)]*\))', src)
    out["tools/validate_coord.py genesis_class check"] = set(ast.literal_eval(m.group(1)))
    src = (ROOT / "tools" / "variorum_ast.py").read_text(encoding="utf-8")
    m = re.search(r'"--genesis",[^\n]*choices=(\([^)]*\))', src)
    out["tools/variorum_ast.py --genesis"] = set(ast.literal_eval(m.group(1)))
    js = (ROOT / "site" / "reader-coords.js").read_text(encoding="utf-8")
    m = re.search(r"const PIECE_RE = /\^JHW\\\.\(\\d\{3\}\)-\(\[([A-Z]+)\]\)", js)
    out["site/reader-coords.js PIECE_RE"] = set(m.group(1))
    return out


def lane_letters() -> dict[str, set[str]]:
    """Lane letters from the README's lanes list and the 2026-11-25 decision (no code constant holds them)."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    sec = readme.split("## Corpus lanes", 1)[1].split("\n## ", 1)[0]
    out = {"README.md lanes list": set(re.findall(r"^- `([A-Z])` — ", sec, re.M))}
    dec = (ROOT / "docs" / "decisions.md").read_text(encoding="utf-8")
    line = next(ln for ln in dec.splitlines() if "The corpus is multi-lane" in ln)
    out["docs/decisions.md 2026-11-25"] = set(re.findall(r"`([A-Z])` ", line))
    return out


def missing(letters: set[str], page: str) -> list[str]:
    """Letters that do not appear on the page as a `X` code span."""
    return sorted(x for x in letters if f"`{x}`" not in page)


def dead_paths(page: str, base: Path = PAGE.parent) -> list[str]:
    dead = []
    for p in CITED_PATH.findall(page):
        if not (ROOT / p).exists():
            dead.append(p)
    for link in LINK.findall(page):
        if not link.startswith("http") and not (base / link).resolve().exists():
            dead.append(link)
    return sorted(set(dead))


class SiglaPage(unittest.TestCase):
    def setUp(self):
        self.page = PAGE.read_text(encoding="utf-8")

    def test_the_sources_are_found(self):
        for src, letters in {**genesis_sigla(), **lane_letters()}.items():
            self.assertTrue(letters, src)
        self.assertEqual(set().union(*genesis_sigla().values()), {"C", "S"})
        self.assertEqual(set().union(*lane_letters().values()), {"C", "N", "P"})

    def test_every_genesis_siglum_in_the_code_is_on_the_page(self):
        for src, letters in genesis_sigla().items():
            self.assertEqual(missing(letters, self.page), [], src)

    def test_every_lane_letter_is_on_the_page(self):
        for src, letters in lane_letters().items():
            self.assertEqual(missing(letters, self.page), [], src)

    def test_retired_sigla_and_the_open_question_are_stated(self):
        self.assertIn("`A`, `I`", self.page)
        dec = (ROOT / "docs" / "decisions.md").read_text(encoding="utf-8")
        item = re.search(r"^12\. (.*)$", dec.split("## Left open", 1)[1], re.M).group(1)
        self.assertIn(" ".join(item.split()), " ".join(self.page.split()), "Left open 12 is quoted as written")

    def test_a_letter_missing_from_the_page_fails(self):
        fixture = {"C", "S", "Q"}
        self.assertEqual(missing(fixture, self.page), ["Q"])

    def test_every_cited_path_exists(self):
        self.assertEqual(dead_paths(self.page), [])

    def test_a_dead_path_fails(self):
        self.assertEqual(dead_paths("see `tools/no_such_tool.py` and [x](no-such.md)"),
                         ["no-such.md", "tools/no_such_tool.py"])

    def test_readme_and_the_coordinates_doc_link_the_page(self):
        self.assertIn("(docs/sigla.md)", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn("(../sigla.md)", (ROOT / "docs" / "integration" / "variorum-coordinates.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
