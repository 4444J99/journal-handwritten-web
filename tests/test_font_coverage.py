"""Font coverage report against the transcriptions and the fill-in sheet (#9)."""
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
        self.save()

    def save(self):
        self.json.write_text(json.dumps(self.data), encoding="utf-8")

    def load(self):
        return fc.load(self.font, self.json)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = fc.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_requested_list_is_the_authors(self):
        self.assertEqual(fc.REQUESTED, "X0123456789!?&()")

    def test_report_counts_and_pages(self):
        rep = self.load()
        self.assertEqual(rep["font"]["mapped"], 4)
        self.assertNotIn("cmap", rep["font"])
        missing = {m["char"]: m for m in rep["missing"]}
        self.assertEqual(set(missing), {"(", ")", "1", "!", "?"})
        self.assertEqual(missing["("]["count"], 3)
        self.assertEqual(missing["("]["pages"], ["p1", "p3"])
        self.assertEqual(missing["?"]["pages"], ["p2"])
        self.assertEqual([m["char"] for m in rep["missing"]], sorted(missing, key=ord))
        # quotation blocks and whitespace are not counted
        self.assertNotIn("Z", missing)
        self.assertNotIn(" ", missing)
        self.assertEqual(rep["corpus"], {"pages": 3, "distinct_chars": 8, "chars_in_font": 3})

    def test_markup_is_not_handwriting(self):
        self.assertEqual(fc.strip_markup("A[[?]]B [[? C]] [[struck: (]] [[ins: ?]] [[struck: ?]]x"),
                         "AB C (  x")  # [[ins: ?]] is the illegible short form
        self.data["pages"].append(page("p4", (1, ["[[?]] [[? A]] [[struck: B]] [[ins: [[?]]]]"])))
        self.save()
        for m in self.load()["missing"]:
            self.assertNotIn(m["char"], "[]:")
            self.assertNotIn("p4", m["pages"])

    def test_requested_status_and_sheet(self):
        rep = self.load()
        req = {r["char"]: r for r in rep["requested"]}
        self.assertEqual(list(req), list(fc.REQUESTED))
        self.assertTrue(all(not r["in_font"] for r in req.values()))
        # every character the author listed has cells on the committed fill-in sheet
        self.assertTrue(all(r["on_sheet"] for r in req.values()))
        self.assertEqual(req["("]["corpus_count"], 3)
        self.assertEqual(req["X"]["corpus_count"], 0)
        self.assertEqual(req["&"]["codepoint"], "U+0026")
        self.assertEqual(req["&"]["name"], "AMPERSAND")
        self.assertEqual(rep["sheet"]["chars"], len(fc.fillin_font.read_layout()["characters"]))

    def test_missing_chars_not_on_sheet(self):
        self.data["pages"].append(page("p4", (1, ["é#"])))
        self.save()
        missing = {m["char"]: m for m in self.load()["missing"]}
        self.assertFalse(missing["é"]["on_sheet"])
        self.assertFalse(missing["#"]["on_sheet"])
        self.assertTrue(missing["("]["on_sheet"])

    def test_cli_prints_and_writes_json(self):
        dest = self.dir / "out" / "rep.json"
        code, stdout, _ = self.run_cli("--font", str(self.font), "--data", str(self.json), "--json", str(dest))
        self.assertEqual(code, 0)
        self.assertIn("corpus characters the font lacks: 5", stdout)
        self.assertIn("X  U+0058  in font NO  on sheet yes  used 0×", stdout)
        rep = json.loads(dest.read_text(encoding="utf-8"))
        self.assertEqual(rep["tool"], fc.TOOL_VERSION)

    def test_no_line_text_in_outputs(self):
        self.data["pages"].append(page("p4", (1, ["Ab?C secretword"])))
        self.save()
        code, stdout, _ = self.run_cli("--font", str(self.font), "--data", str(self.json))
        self.assertEqual(code, 0)
        dumped = json.dumps(self.load()) + stdout
        self.assertNotIn("secretword", dumped)
        self.assertNotIn("Ab?C", dumped)

    def test_unreadable_inputs(self):
        bad = self.dir / "bad.woff2"
        bad.write_bytes(b"not a font")
        self.assertEqual(self.run_cli("--font", str(bad), "--data", str(self.json))[0], 3)
        self.assertEqual(self.run_cli("--font", str(self.font), "--data", str(self.dir / "none.json"))[0], 3)
        self.assertEqual(self.run_cli("--font", str(self.font), "--data", str(self.json),
                                      "--sheet", str(bad))[0], 3)
        broken = self.dir / "broken.json"
        broken.write_text("{", encoding="utf-8")
        self.assertEqual(self.run_cli("--font", str(self.font), "--data", str(broken))[0], 3)
        broken.write_text("[]", encoding="utf-8")
        self.assertEqual(self.run_cli("--font", str(self.font), "--data", str(broken))[0], 3)

    def test_usage(self):
        self.assertEqual(self.run_cli("--nope")[0], 64)


if __name__ == "__main__":
    unittest.main()
