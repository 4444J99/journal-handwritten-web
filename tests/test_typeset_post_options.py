"""Typeset post option samples (journal-handwritten-web #414; #253 decision 6).

No test prints or asserts poem text: line ids and counts only.
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_edition as be  # noqa: E402
import facsimile_gate as fg  # noqa: E402
import typeset_post_options as tp  # noqa: E402


def drawn_lines(path: Path, slide: dict, size: int, paper_hex: str, delta: int = 60) -> int:
    """Rows of text found in the pixels at the recorded baselines: the x-height band just above each
    baseline must hold ink, and the space between rows must not (no row drawn where none is recorded).
    Returns the number of rows that hold ink, or -1 when ink lies outside every row's band."""
    paper = tp.rgb(paper_hex)
    paper_l = 0.299 * paper[0] + 0.587 * paper[1] + 0.114 * paper[2]
    x0, y0, x1, y1 = slide["text_box"]
    with Image.open(path) as im:
        g = im.convert("L")
        w = g.width
        px = g.tobytes()
    inked = [any(v < paper_l - delta for v in px[y * w + x0:y * w + x1]) for y in range(g.height)]
    bands = [(round(b - size * 1.1), round(b + size * 0.35)) for b in slide["baselines"]]
    for y in range(y0, min(y1, len(inked))):
        if inked[y] and not any(a <= y <= z for a, z in bands):
            return -1
    return sum(1 for b in slide["baselines"] if any(inked[round(b - size * f)] for f in (0.1, 0.2, 0.3, 0.4)))


def fixture_edition(stanzas=((4, 3), (2, 2))):
    """A synthetic edition: plain words only (no poem text), with a struck and an inserted word."""
    out = []
    words = ["hold", "the", "lamp", "Dark", "field", "and", "old", "hand", "Light", "held"]
    k = 0
    for si, (n, extra) in enumerate(stanzas):
        st = []
        for li in range(n):
            t = " ".join(words[(k + j) % len(words)] for j in range(extra + li % 2))
            if k == 1:
                t += " [[struck: held]]"
            if k == 2:
                t += " [[ins: and]]"
            st.append({"id": f"fx-{si}-{li}", "text": t})
            k += 1
        out.append(st)
    return {"piece": "fx", "version": "fx-0", "pages": ["fxpage"], "stanzas": out}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "opts"

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_sample_is_a_clean_1080_by_1350_jpeg_within_limits(self):
        m = tp.build("fx", self.out, edition=fixture_edition())
        self.assertGreaterEqual(len(m["options"]), 5)
        for o in m["options"]:
            paths = [self.out / s["file"] for s in o["slides"]]
            for p in paths:
                data = p.read_bytes()
                self.assertEqual(fg.jpeg_metadata_segments(data), [], p.name)
                with Image.open(io.BytesIO(data)) as im:
                    self.assertEqual(im.format, "JPEG")
                    self.assertEqual(im.size, (1080, 1350))
            res = fg.check_limits(paths, "", [], [], [])
            for name in tp.APPLICABLE:
                self.assertTrue(res[name][0], f"{o['key']} {name}: {res[name][1]}")
                self.assertTrue(o["limits"][name]["ok"])
            self.assertEqual(set(o["limits_not_applicable"]), {"scale", "alt"})

    def test_line_count_equals_the_versions_in_the_record_and_in_the_pixels(self):
        ed = fixture_edition()
        n = sum(len(s) for s in ed["stanzas"])
        ids = [ln["id"] for s in ed["stanzas"] for ln in s]
        m = tp.build("fx", self.out, edition=ed)
        self.assertEqual(m["lines"], n)
        for o in m["options"]:
            self.assertEqual(o["lines"], n, o["key"])
            self.assertEqual([i for s in o["slides"] for i in s["line_ids"]], ids, o["key"])
            self.assertEqual(o["turnovers"], 0)
            drawn = sum(drawn_lines(self.out / s["file"], s, o["parameters"]["size_px"], o["parameters"]["paper"]) for s in o["slides"])
            self.assertEqual(drawn, n, f"option {o['key']}: {drawn} rows of ink, {n} lines")

    def test_sheet_marks_no_option_chosen_or_recommended(self):
        m = tp.build("fx", self.out, edition=fixture_edition())
        self.assertIsNone(m["chosen"])
        self.assertIsNone(m["recommended"])
        self.assertTrue(all(o["chosen"] is False for o in m["options"]))
        sheet = (self.out / "index.html").read_text(encoding="utf-8").lower()
        self.assertIn("none is chosen", sheet)
        self.assertIn("content=noindex", sheet)
        for word in ("recommend", "preferred", "best", "suggested", "selected", "favourite", "favorite"):
            self.assertNotIn(word, sheet)
        self.assertNotIn("chosen:", sheet)
        on_disk = json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))
        self.assertIsNone(on_disk["chosen"])

    def test_sheet_labels_parameters_and_font_licences(self):
        m = tp.build("fx", self.out, edition=fixture_edition())
        sheet = (self.out / "index.html").read_text(encoding="utf-8")
        for o in m["options"]:
            p = o["parameters"]
            for v in (p["typeface"], p["paper"], p["ink"], f"{p['size_px']} / {p['leading_px']} px"):
                self.assertIn(v, sheet)
        self.assertEqual({f["key"] for f in m["fonts"]}, {o["font"] for o in tp.OPTIONS})
        for f in m["fonts"]:
            self.assertTrue((ROOT / f["file"]).is_file(), f["file"])
            self.assertTrue((ROOT / f["licence_file"]).is_file(), f["licence_file"])
            self.assertIn(f["licence"], sheet)
            self.assertTrue(f["copyright"])

    def test_the_options_span_book_and_plain_settings(self):
        families = {tp.FONTS[o["font"]]["family"] for o in tp.OPTIONS}
        self.assertTrue({"Libre Caslon Text", "EB Garamond", "IM FELL English"} <= families)
        self.assertTrue(any(o["paper"] == "#ffffff" and not o["furniture"] for o in tp.OPTIONS))
        self.assertTrue(any(o["furniture"] for o in tp.OPTIONS))
        self.assertEqual(len({json.dumps(o, sort_keys=True) for o in tp.OPTIONS}), len(tp.OPTIONS))

    def test_deterministic(self):
        tp.build("fx", self.out, edition=fixture_edition())
        first = {p.relative_to(self.out): p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        tp.build("fx", self.out, edition=fixture_edition())
        second = {p.relative_to(self.out): p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        self.assertEqual(first, second)

    def test_manifest_carries_no_line_text(self):
        ed = fixture_edition()
        tp.build("fx", self.out, edition=ed)
        man = (self.out / "manifest.json").read_text(encoding="utf-8")
        sheet = (self.out / "index.html").read_text(encoding="utf-8")
        for s in ed["stanzas"]:
            for ln in s:
                self.assertNotIn(ln["text"], man)
                self.assertNotIn(ln["text"], sheet)

    def test_long_line_turns_over_and_is_still_one_line(self):
        ed = {"piece": "fx", "version": "fx-0", "pages": ["x"],
              "stanzas": [[{"id": "fx-0-0", "text": " ".join(["field"] * 60)}, {"id": "fx-0-1", "text": "hand"}]]}
        m = tp.build("fx", self.out, edition=ed)
        for o in m["options"]:
            self.assertEqual(o["lines"], 2)
            self.assertGreater(o["turnovers"], 0)

    def test_long_text_continues_on_further_slides_at_stanza_breaks(self):
        ed = fixture_edition(stanzas=tuple((4, 3) for _ in range(12)))
        m = tp.build("fx", self.out, edition=ed)
        for o in m["options"]:
            self.assertGreater(len(o["slides"]), 1)
            self.assertEqual(o["lines"], 48)
            for s in o["slides"]:
                self.assertEqual(s["lines"] % 4, 0, o["key"])      # whole stanzas only

    def test_turnover_rows_stay_together_when_long_stanza_splits(self):
        # Use option 06 (margins [160, 140, 160, 140], leading 54 -> capacity 19 rows) with a single
        # 20-row stanza where the line landing on the capacity boundary has two rows.
        opt = tp.OPTIONS[5]
        face = tp.Face(opt["font"], opt["size"])
        measure = tp.W - opt["margins"][1] - opt["margins"][3]
        cap = int((tp.H - opt["margins"][0] - opt["margins"][2]) // opt["leading"])
        n_words = 1
        while len(tp.turn_over(face, tp.runs_of(" ".join(["field"] * n_words)), measure)) < 2:
            n_words += 1
        long_line = " ".join(["field"] * n_words)
        self.assertEqual(len(tp.turn_over(face, tp.runs_of(long_line), measure)), 2)
        stanza = [{"id": f"fx-0-{i}", "text": "hand" if i != cap - 1 else long_line} for i in range(cap)]
        slides = tp.paginate(face, opt, [stanza], measure)
        self.assertEqual(len(slides), 2)
        self.assertEqual([it["line"] for it in slides[1]], [f"fx-0-{cap - 1}", f"fx-0-{cap - 1}"])
        self.assertEqual([it["turnover"] for it in slides[1]], [False, True])
        rec, _ = tp.render_option("06", opt, {"piece": "fx", "version": "fx-0", "pages": ["x"], "stanzas": [stanza]})
        self.assertEqual(rec["lines"], cap)
        self.assertEqual(rec["turnovers"], 1)
        self.assertEqual(rec["slides"][1]["line_ids"], [f"fx-0-{cap - 1}"])
        self.assertEqual(rec["slides"][1]["rows"], 2)

    def test_oversized_token_is_refused_without_writing_output(self):
        # Single token wider than the widest measure
        ed_row0 = {"piece": "fx", "version": "fx-0", "pages": ["x"],
                   "stanzas": [[{"id": "fx-0-0", "text": "x" * 120}]]}
        with self.assertRaises(tp.Refused):
            tp.build("fx", self.out, edition=ed_row0)
        self.assertFalse(self.out.exists())
        # Token that fits row 0 (> measure - face.size) or exceeds turnover measure after wrapping
        opt = tp.OPTIONS[5]
        face = tp.Face(opt["font"], opt["size"])
        measure = tp.W - opt["margins"][1] - opt["margins"][3]
        word = "a"
        while face.width([(word, "")]) <= measure - face.size:
            word += "a"
        self.assertLessEqual(face.width([(word, "")]), measure)
        with self.assertRaises(tp.Refused):
            tp.turn_over(face, [("word " + word, "")], measure)

    def test_rebuilding_shorter_edition_removes_obsolete_slides(self):
        long_ed = fixture_edition(stanzas=tuple((4, 3) for _ in range(12)))
        m1 = tp.build("fx", self.out, edition=long_ed)
        self.assertTrue(all(len(o["slides"]) > 1 for o in m1["options"]))
        short_ed = fixture_edition(stanzas=((2, 2),))
        m2 = tp.build("fx", self.out, edition=short_ed)
        for o in m2["options"]:
            opt_dir = self.out / o["key"]
            on_disk = sorted(p.name for p in opt_dir.iterdir() if p.is_file())
            listed = sorted(Path(s["file"]).name for s in o["slides"])
            self.assertEqual(on_disk, listed, o["key"])


class Refusals(unittest.TestCase):
    def test_out_inside_the_repository_is_refused(self):
        for bad in (ROOT / "docs" / "typeset", ROOT / "site" / "x", ROOT / "studio" / "x", ROOT / "release" / "posts" / "x"):
            with self.assertRaises(tp.Refused):
                tp.check_out(bad)
            self.assertFalse(bad.exists())
        tp.check_out(ROOT / "release" / "typeset-options" / "p001")
        tp.check_out(Path(tempfile.gettempdir()) / "typeset-options")

    def test_default_out_is_git_ignored(self):
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("/release/typeset-options/", ignore)

    def test_unverified_piece_is_refused_with_exit_3(self):
        data = be.Data(ROOT)
        unverified = next(p["id"] for p in data.j["pieces"] if be.edition_of(data, p)[0] is None)
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "o"
            err = io.StringIO()
            with redirect_stderr(err):
                self.assertEqual(tp.main(["--piece", unverified, "--out", str(out)]), 3)
                self.assertEqual(tp.main(["--piece", "no-such-piece", "--out", str(out)]), 3)
            self.assertFalse(out.exists())
            with self.assertRaises(tp.NotVerified):
                tp.load_edition(unverified)


class RealPiece(unittest.TestCase):
    """p001 is the piece with a verified top version today (docs/edition.md)."""

    def test_p001(self):
        data = be.Data(ROOT)
        piece = next((p for p in data.j["pieces"] if p["id"] == "p001"), None)
        ed = be.edition_of(data, piece)[0] if piece else None
        if ed is None:
            self.skipTest("p001 has no verified top version in this checkout")
        n = sum(len(s) for s in ed["stanzas"])
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "p001"
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(tp.main(["--piece", "p001", "--out", str(out)]), 0)
            printed = buf.getvalue()
            for s in ed["stanzas"]:
                for ln in s:
                    self.assertNotIn(ln["text"], printed)
            m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m["lines"], n)
            self.assertIsNone(m["chosen"])
            for o in m["options"]:
                self.assertEqual(o["lines"], n)
                self.assertEqual(o["missing_glyphs"], 0)
                for s in o["slides"]:
                    p = out / s["file"]
                    self.assertEqual(fg.jpeg_metadata_segments(p.read_bytes()), [])
                    with Image.open(p) as im:
                        self.assertEqual(im.size, (1080, 1350))
                if o["turnovers"] == 0:
                    drawn = sum(drawn_lines(out / s["file"], s, o["parameters"]["size_px"], o["parameters"]["paper"]) for s in o["slides"])
                    self.assertEqual(drawn, n, f"option {o['key']}")

    def test_nothing_added_to_the_queue_or_batch(self):
        watched = [ROOT / "release" / "facsimile"]
        before = {p: p.read_bytes() for d in watched if d.exists() for p in d.rglob("*") if p.is_file()}
        with tempfile.TemporaryDirectory() as t:
            tp.build("fx", Path(t) / "o", edition=fixture_edition())
        after = {p: p.read_bytes() for d in watched if d.exists() for p in d.rglob("*") if p.is_file()}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
