"""GRUW deposit copies (release/copyright/make_deposit.py, #15).

Uses the repository's own data: p001 has an author-verified top version (it has an Edition page),
p002 does not. Assertions compare the PDF's text with the Edition's verified reading without
printing either.
"""
from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import unittest
import zlib
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release" / "copyright"))
sys.path.insert(0, str(ROOT / "tools"))

import build_edition as be  # noqa: E402
import make_deposit as md  # noqa: E402


def pdf_objects(pdf: bytes) -> dict[int, bytes]:
    return {int(m.group(1)): m.group(2) for m in re.finditer(rb"(\d+) 0 obj\n(.*?)\nendobj\n", pdf, re.S)}


def stream_of(obj: bytes) -> bytes:
    data = re.search(rb"stream\n(.*)\nendstream", obj, re.S).group(1)
    return zlib.decompress(data) if b"/FlateDecode" in obj.split(b"stream\n", 1)[0] else data


def pdf_text_rows(pdf: bytes, font: md.Font) -> list[str]:
    """Each Tj of the content streams, decoded from glyph ids back to characters."""
    gid_to_char = {}
    for cp, name in font.cmap.items():
        gid_to_char.setdefault(font.gid[name], chr(cp))
    rows = []
    for obj in pdf_objects(pdf).values():
        if b"stream\n" not in obj or b"/Subtype" in obj.split(b"stream\n", 1)[0] or b"/Length1" in obj:
            continue
        for hexs in re.findall(rb"<([0-9A-F]*)> Tj", stream_of(obj)):
            rows.append("".join(gid_to_char[int(hexs[i:i + 4], 16)] for i in range(0, len(hexs), 4)))
    return rows


class Units(unittest.TestCase):
    def test_styled_line_marks_struck_and_inserted(self):
        chars = md.styled_line("a [[struck: bc]] d[[ins: e]]")
        self.assertEqual("".join(c for c, _ in chars), "a bc de")
        self.assertEqual("".join(s or "." for _, s in chars), "..ss..i")

    def test_unresolved_mark_refused(self):
        with self.assertRaises(md.Refused):
            md.styled_line("a [[?]] b")

    def test_wrap_at_spaces_with_indent(self):
        rows = md.wrap([(c, "") for c in "aaa bbb ccc ddd"], 8)
        self.assertEqual(["".join(c for c, _ in r) for r in rows], ["aaa bbb", "  ccc", "  ddd"])
        self.assertEqual(md.wrap([(c, "") for c in "abc"], 8), [[("a", ""), ("b", ""), ("c", "")]])

    def test_jpeg_info_reads_frame(self):
        w, h, comps = md.jpeg_info((ROOT / "site" / "img" / "p" / "diary1.jpg").read_bytes())
        from PIL import Image
        with Image.open(ROOT / "site" / "img" / "p" / "diary1.jpg") as im:
            self.assertEqual((w, h), im.size)
            self.assertEqual(comps, len(im.getbands()))
        with self.assertRaises(md.Refused):
            md.jpeg_info(b"\x89PNG....")

    def test_out_allowed(self):
        self.assertTrue(md.out_allowed(ROOT / "release" / "copyright" / "out" / "b1", ROOT))
        self.assertFalse(md.out_allowed(ROOT / "release" / "copyright" / "out", ROOT))
        self.assertFalse(md.out_allowed(ROOT / "site" / "x", ROOT))
        self.assertTrue(md.out_allowed(Path(tempfile.gettempdir()) / "x", ROOT))


class Batch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="deposit-test-")
        cls.out = Path(cls.tmp.name) / "batch"
        cls.manifest = md.make_batch(["p001", "p002"], cls.out, allow_unverified=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_files_and_manifest(self):
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["README.txt", "manifest.json", "p001.pdf", "p002.pdf"])
        w = {x["piece"]: x for x in self.manifest["works"]}
        self.assertTrue(w["p001"]["text"])
        self.assertFalse(w["p002"]["text"])
        self.assertIn("no author review", w["p002"]["why_no_text"])
        self.assertEqual(w["p001"]["version"], "p001-diary1-0")
        self.assertEqual([p["page"] for p in w["p001"]["pages"]], ["diary1"])
        self.assertEqual(json.loads((self.out / "manifest.json").read_text())["status"], "prepared, not filed")
        readme = (self.out / "README.txt").read_text()
        self.assertIn("Nothing has been filed", readme)
        self.assertIn("2 of at most 10", readme)

    def test_text_is_the_verified_edition_reading(self):
        data = be.Data(ROOT)
        piece = next(p for p in data.j["pieces"] if p["id"] == "p001")
        ed, why = be.edition_of(data, piece)
        self.assertIsNotNone(ed, why)
        expect = ["".join(c for c, _ in md.styled_line(ln["text"])).rstrip() for st in ed["stanzas"] for ln in st]
        font = md.Font(md.FONT)
        got = [r.rstrip() for r in pdf_text_rows((self.out / "p001.pdf").read_bytes(), font)]
        self.assertEqual(got, expect)  # short lines: one row per manuscript line, nothing added
        self.assertEqual(self.manifest["works"][0]["lines"], len(expect))
        self.assertEqual(self.manifest["works"][0]["stanzas"], len(ed["stanzas"]))

    def test_scan_embedded_byte_for_byte_and_page_count(self):
        pdf = (self.out / "p001.pdf").read_bytes()
        scan = (ROOT / "site" / "img" / "p" / "diary1.jpg").read_bytes()
        self.assertIn(scan, pdf)
        self.assertEqual(len(re.findall(rb"/Type /Page ", pdf)), 2)  # one text page, one scan page
        scan_only = (self.out / "p002.pdf").read_bytes()
        self.assertEqual(len(re.findall(rb"/Type /Page ", scan_only)), 1)
        self.assertEqual(pdf_text_rows(scan_only, md.Font(md.FONT)), [])
        self.assertTrue(pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF"))

    def test_xref_offsets_point_at_objects(self):
        pdf = (self.out / "p001.pdf").read_bytes()
        start = int(re.search(rb"startxref\n(\d+)", pdf).group(1))
        table = pdf[start:].split(b"trailer")[0].split(b"\n")[2:]
        for n, row in enumerate(r for r in table if r.strip()):
            if n == 0:
                continue
            off = int(row[:10])
            self.assertTrue(pdf[off:].startswith(f"{n} 0 obj".encode()), n)

    def test_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            md.make_batch(["p001", "p002"], Path(tmp) / "again", allow_unverified=True)
            for name in ("p001.pdf", "p002.pdf", "manifest.json", "README.txt"):
                self.assertEqual((Path(tmp) / "again" / name).read_bytes(), (self.out / name).read_bytes(), name)


class Refusals(unittest.TestCase):
    def run_main(self, *args):
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = md.main(list(args))
        return code, err.getvalue()

    def test_unverified_refused_and_nothing_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "b"
            code, err = self.run_main("p001", "p002", "--out", str(out))
            self.assertEqual(code, md.EXIT_REFUSED)
            self.assertIn("p002", err)
            self.assertIn("nothing written", err)
            self.assertFalse(out.exists())

    def test_usage_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            eleven = [f"p{n:03d}" for n in range(1, 12)]
            for args in (eleven, ["p001", "p001"], ["nope999"], ["../x"], []):
                code, _ = self.run_main(*args, "--out", str(Path(tmp) / "o"))
                self.assertEqual(code, md.EXIT_USAGE, args)
            code, _ = self.run_main("p001", "--out", str(ROOT / "site" / "deposit-never"))
            self.assertEqual(code, md.EXIT_USAGE)
            self.assertFalse((ROOT / "site" / "deposit-never").exists())
            full = Path(tmp) / "full"
            full.mkdir()
            (full / "x").write_text("x")
            code, _ = self.run_main("p001", "--out", str(full))
            self.assertEqual(code, md.EXIT_USAGE)

    def test_output_never_names_poem_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            buf = io.StringIO()
            with redirect_stdout(buf), redirect_stderr(buf):
                self.assertEqual(md.main(["p001", "--out", str(Path(tmp) / "b")]), 0)
            data = be.Data(ROOT)
            first = data.pages["diary1"]["B"][0]["L"][0]
            self.assertNotIn(first, buf.getvalue())
            self.assertNotIn(first, (Path(tmp) / "b" / "manifest.json").read_text())
            self.assertNotIn(first, (Path(tmp) / "b" / "README.txt").read_text())


if __name__ == "__main__":
    unittest.main()
