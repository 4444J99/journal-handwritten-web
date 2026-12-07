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


if __name__ == "__main__":
    unittest.main()
