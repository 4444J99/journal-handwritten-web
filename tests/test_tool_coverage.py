"""Every script in tools/ is named in a file under tests/, or is listed in NO_TEST_YET.

NO_TEST_YET can only shrink: an entry whose tool is now referenced by a test
fails until the entry is removed, and an entry for a tool that no longer exists
fails too. A name counts when the file name (with or without its extension)
appears in a test file other than this one.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
TESTS = ROOT / "tests"
SUFFIXES = {".py", ".mjs", ".cjs", ".js"}

# name -> reason it has no test yet.
NO_TEST_YET = {
    "verify-release-studio.mjs": "drives the release studio in a live browser",
    "verify_audio_pilot.mjs": "drives the audio pilot in a live browser",
    "verify_reader_integration.mjs": "drives the reader in a live browser",
    "verify_reader_menu.mjs": "drives the reader menu in a live browser",
    "verify_reader_packages.mjs": "drives the reader packages in a live browser",
    "verify_reader_review.mjs": "drives the reader review view in a live browser",
    "verify_release_preview.cjs": "drives the release preview in a live browser",
    "verify_script_realizations.mjs": "drives script realizations in a live browser",
    "verify_variorum.mjs": "drives the variorum in a live browser",
    "verify_variorum_promotions.mjs": "drives variorum promotions in a live browser",
    "t08_reproduce_alive.mjs": "reproduces the T08 alive visit; needs a live browser and the private T08 input",
    "build_t08_combination_fixture.py": "builds a T08 fixture from private input",
    "backfill_cut_up_method.py": "one-off backfill of the author's records",
    "check_sharpness_jhw39.py": "one-off scan-sharpness measure over the private scans",
    "font_rename.py": "one-off font rename over the author's font files",
    "trace_reader_marks.py": "traces reader marks against the author's private scans",
    "silent-init.js": "page-injected script for the silent browser; exercised only inside a live browser",
}


def tools():
    return sorted(p.name for p in TOOLS.iterdir() if p.is_file() and p.suffix in SUFFIXES)


def test_text():
    parts = []
    for p in sorted(TESTS.rglob("*")):
        if p.is_file() and p.resolve() != Path(__file__).resolve() and "__pycache__" not in p.parts:
            try:
                parts.append(p.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                pass
    return "\n".join(parts)


def referenced(name, text):
    stem = Path(name).stem
    return name in text or re.search(r"(?<![A-Za-z0-9_])" + re.escape(stem) + r"(?![A-Za-z0-9_])", text) is not None


class ToolCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = test_text()

    def test_every_tool_is_tested_or_listed(self):
        missing = [t for t in tools() if t not in NO_TEST_YET and not referenced(t, self.text)]
        self.assertEqual(missing, [], "tools with no test naming them; add a test or an explicit NO_TEST_YET entry with a reason")

    def test_list_only_shrinks(self):
        stale = [t for t in NO_TEST_YET if t in tools() and referenced(t, self.text)]
        self.assertEqual(stale, [], "now tested: remove from NO_TEST_YET")

    def test_listed_tools_exist(self):
        self.assertEqual([t for t in NO_TEST_YET if t not in tools()], [])

    def test_every_entry_has_a_reason(self):
        self.assertEqual([t for t, why in NO_TEST_YET.items() if not why.strip()], [])

    def test_the_detector_can_fail(self):
        self.assertFalse(referenced("no_such_tool_zz.py", self.text))
        self.assertTrue(referenced("release_gate.py", self.text))


if __name__ == "__main__":
    unittest.main()
