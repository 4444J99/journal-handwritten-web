import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import html_lint  # noqa: E402


GOOD_HEAD = '<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width"></head>'


class HtmlLintTests(unittest.TestCase):
    def lint(self, body):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.html"
            path.write_text(body, encoding="utf-8")
            return [message for _, message in html_lint.lint_file(path)]

    def test_valid_document(self):
        findings = self.lint(GOOD_HEAD + '<body><h1 id="heading">Heading</h1><label for="field">Field</label>'
                             '<input id="field"><a href="#heading">Jump</a><img src="x" alt=""></body></html>')
        self.assertEqual([], findings)

    def test_bad_fixture_reports_structure_ids_targets_and_image(self):
        findings = self.lint('<html><head></head><body><div id="same"><span></div>'
                             '<p id="same"><label for="absent">Field</label>'
                             '<span aria-labelledby="missing"></span><a href="#nowhere">Jump</a>'
                             '<img src="x"></body></html>')
        joined = "\n".join(findings)
        for expected in ("missing a non-empty lang", "missing viewport", "does not match",
                         "duplicate id", 'for target "absent"', 'aria-labelledby target "missing"',
                         'href target "nowhere"', "image is missing alt"):
            self.assertIn(expected, joined)

    def test_gate_scope_includes_site_pages_and_only_studio_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("site/index.html", "site/ui/help.html", "site/edition/p001.html",
                        "site/links/index.html", "studio/index.html", "studio/notes.html"):
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(GOOD_HEAD + "<body></body></html>", encoding="utf-8")
            rels = [p.relative_to(root).as_posix() for p in html_lint.html_paths(root)]
            self.assertEqual(["site/edition/p001.html", "site/index.html", "site/links/index.html",
                              "site/ui/help.html", "studio/index.html"], rels)

    def test_self_closing_slash_does_not_close_ordinary_element(self):
        findings = self.lint(GOOD_HEAD + '<body><div id="panel"/><p>Content</p></body></html>')
        self.assertTrue(any("unclosed <div>" in f or "does not match" in f for f in findings), findings)

    def test_self_closing_svg_children_are_fine(self):
        findings = self.lint(GOOD_HEAD + '<body><svg><path d="M0 0"/></svg></body></html>')
        self.assertEqual([], findings)

    def test_omitted_optional_end_tags_are_valid(self):
        findings = self.lint(GOOD_HEAD + '<body><ul><li>A<li>B</ul><p>One<p>Two<div></div>'
                             '<table><tr><td>1<td>2<tr><td>3</table></body></html>')
        self.assertEqual([], findings)

    def test_generated_public_pages_are_linted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            (root / "tools" / "build_public.py").write_text(
                'SHELL = "<html><body><div></body></html>"\nNOT_FOUND = "<html lang=\'en\'></html>"\n',
                encoding="utf-8")
            findings = html_lint.run_check(root)
            self.assertTrue(any("build_public.py:SHELL" in f for f in findings), findings)
            self.assertTrue(any("build_public.py:NOT_FOUND" in f and "viewport" in f for f in findings), findings)

    def test_real_generated_pages_present(self):
        self.assertEqual(["SHELL", "NOT_FOUND"], sorted(html_lint.generated_pages(ROOT), key=["SHELL", "NOT_FOUND"].index))


if __name__ == "__main__":
    unittest.main()
