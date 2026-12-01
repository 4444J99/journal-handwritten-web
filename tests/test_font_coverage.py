"""Font coverage report and the private font sheet (#9)."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import font_coverage as fc
from make_test_font import build

ROOT = Path(__file__).resolve().parents[1]


def page(pid, *blocks):
    return {"id": pid, "B": [{"t": t, "L": list(lines)} for t, lines in blocks]}


class FontCoverageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="font-coverage-")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.font = self.dir / "f.woff2"
        self.font.write_bytes(build("Test Hand", "woff2"))  # maps space, A, B, C
        self.data = {"pages": [
            page("p1", (1, ["AB (C)", "A1!"])),
            page("p2", (1, ["CC?"]), (fc.QUOTATION, ["Zq"])),
            page("p3", (1, ["A ((", 7])),
        ]}
        self.json = self.dir / "j.json"
        self.json.write_text(json.dumps(self.data), encoding="utf-8")

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = fc.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_requested_list_is_the_authors(self):
        self.assertEqual(fc.REQUESTED, "X0123456789!?&()")

    def test_report_counts_and_pages(self):
        rep = fc.load(self.font, self.json)
        self.assertEqual(rep["font"]["mapped"], 4)
        self.assertNotIn("cmap", rep["font"])
        missing = {m["char"]: m for m in rep["missing"]}
        self.assertEqual(set(missing), {"(", ")", "1", "!", "?"})
        self.assertEqual(missing["("]["count"], 3)
        self.assertEqual(missing["("]["pages"], ["p1", "p3"])
        self.assertEqual(missing["?"]["pages"], ["p2"])
        # sorted by code point
        self.assertEqual([m["char"] for m in rep["missing"]], sorted(missing, key=ord))
        # quotation blocks and whitespace are not counted
        self.assertNotIn("Z", missing)
        self.assertNotIn(" ", missing)
        self.assertEqual(rep["corpus"], {"pages": 3, "distinct_chars": 8, "chars_in_font": 3})

    def test_markup_is_not_handwriting(self):
        self.assertEqual(fc.strip_markup("A[[?]]B [[? C]] [[struck: (]] [[ins: ?]] [[struck: ?]]x"),
                         "AB C (  x")  # [[ins: ?]] is the illegible short form
        self.data["pages"].append(page("p4", (1, ["[[?]] [[? A]] [[struck: B]] [[ins: [[?]]]]"])))
        self.json.write_text(json.dumps(self.data), encoding="utf-8")
        missing = {m["char"] for m in fc.load(self.font, self.json)["missing"]}
        self.assertFalse(missing & set("[]:"), missing)
        for m in fc.load(self.font, self.json)["missing"]:
            self.assertNotIn("p4", m["pages"])

    def test_requested_status(self):
        rep = fc.load(self.font, self.json)
        req = {r["char"]: r for r in rep["requested"]}
        self.assertEqual(list(req), list(fc.REQUESTED))
        self.assertTrue(all(not r["in_font"] for r in req.values()))
        self.assertEqual(req["("]["corpus_count"], 3)
        self.assertEqual(req["X"]["corpus_count"], 0)
        self.assertEqual(req["&"]["codepoint"], "U+0026")
        self.assertEqual(req["&"]["name"], "AMPERSAND")

    def test_sheet_rows_requested_first_without_duplicates(self):
        rep = fc.load(self.font, self.json)
        rows = fc.sheet_rows(rep)
        chars = [r["char"] for r in rows]
        self.assertEqual(chars[:len(fc.REQUESTED)], list(fc.REQUESTED))
        self.assertEqual(len(chars), len(set(chars)))
        self.assertEqual(len(rows), len(fc.REQUESTED))  # every missing corpus char is already requested

    def test_sheet_adds_corpus_characters(self):
        self.data["pages"].append(page("p4", (1, ["é—"])))
        self.json.write_text(json.dumps(self.data), encoding="utf-8")
        rows = fc.sheet_rows(fc.load(self.font, self.json))
        extra = rows[len(fc.REQUESTED):]
        self.assertEqual([r["char"] for r in extra], ["é", "—"])
        self.assertTrue(all(r["source"] == "corpus" for r in extra))
        self.assertIn("1× on 1 page(s)", extra[0]["status"])

    def test_sheet_html_escapes_and_has_three_boxes(self):
        self.data["pages"].append(page("p4", (1, ["<"])))
        self.json.write_text(json.dumps(self.data), encoding="utf-8")
        out = self.dir / "sheet.html"
        code, stdout, _ = self.run_cli("sheet", "--font", str(self.font), "--data", str(self.json), "--out", str(out))
        self.assertEqual(code, 0, stdout)
        text = out.read_text(encoding="utf-8")
        self.assertIn("&lt;", text)
        self.assertNotIn('<td class="ch"><</td>', text)
        self.assertEqual(text.count('<td class="box"></td>'), 3 * (len(fc.REQUESTED) + 1))
        self.assertIn('name="robots" content="noindex,nofollow"', text)
        self.assertNotIn("<script", text)

    def test_sheet_refused_under_published_folders(self):
        for d in fc.PUBLISHED:
            with self.assertRaises(fc.Refused):
                fc.check_out(ROOT / d / "x" / "sheet.html", ROOT)
        code, _, err = self.run_cli("sheet", "--font", str(self.font), "--data", str(self.json),
                                    "--out", str(ROOT / "site" / "font-sheet.html"))
        self.assertEqual(code, 64)
        self.assertIn("refused", err)
        self.assertFalse((ROOT / "site" / "font-sheet.html").exists())

    def test_default_out_is_git_ignored_review_folder(self):
        self.assertEqual(fc.DEFAULT_OUT.parent, ROOT / "release" / "review")
        self.assertIn("/release/review/", (ROOT / ".gitignore").read_text(encoding="utf-8"))
        fc.check_out(fc.DEFAULT_OUT, ROOT)  # not refused

    def test_report_cli_writes_json(self):
        dest = self.dir / "out" / "rep.json"
        code, stdout, _ = self.run_cli("report", "--font", str(self.font), "--data", str(self.json), "--json", str(dest))
        self.assertEqual(code, 0)
        self.assertIn("corpus characters the font lacks: 5", stdout)
        self.assertIn("X  U+0058  MISSING  used 0×", stdout)
        rep = json.loads(dest.read_text(encoding="utf-8"))
        self.assertEqual(rep["tool"], fc.TOOL_VERSION)

    def test_no_line_text_in_outputs(self):
        self.data["pages"].append(page("p4", (1, ["Ab?C secretword"])))
        self.json.write_text(json.dumps(self.data), encoding="utf-8")
        rep = fc.load(self.font, self.json)
        dumped = json.dumps(rep) + fc.render_sheet(rep)
        self.assertNotIn("secretword", dumped)
        self.assertNotIn("Ab?C", dumped)

    def test_unreadable_inputs(self):
        bad = self.dir / "bad.woff2"
        bad.write_bytes(b"not a font")
        self.assertEqual(self.run_cli("report", "--font", str(bad), "--data", str(self.json))[0], 3)
        self.assertEqual(self.run_cli("report", "--font", str(self.font), "--data", str(self.dir / "none.json"))[0], 3)
        broken = self.dir / "broken.json"
        broken.write_text("{", encoding="utf-8")
        self.assertEqual(self.run_cli("report", "--font", str(self.font), "--data", str(broken))[0], 3)
        broken.write_text("[]", encoding="utf-8")
        self.assertEqual(self.run_cli("report", "--font", str(self.font), "--data", str(broken))[0], 3)

    def test_usage(self):
        self.assertEqual(self.run_cli()[0], 64)
        self.assertEqual(self.run_cli("draw")[0], 64)


if __name__ == "__main__":
    unittest.main()
