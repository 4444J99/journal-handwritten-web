"""Facsimile packages never name the music project, a different work (journal-handwritten-web #4)."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_public  # noqa: E402
import facsimile_post as fp  # noqa: E402
import public_audit  # noqa: E402

NAME = build_public.OLD_NAME   # built from parts there, so this file is not itself a search hit


class NameTest(unittest.TestCase):
    def test_every_spelling_is_caught(self):
        for s in (NAME, NAME.upper(), NAME.title(), f"x/{NAME}/y", "​".join([NAME[:3], NAME[3:]])):
            self.assertTrue(fp.names_music_project(s), repr(s))
        full_width = "".join(chr(ord(c) + 0xFEE0) for c in NAME.upper())
        self.assertTrue(fp.names_music_project(full_width))
        for enc in ("utf-16-be", "utf-16-le"):
            self.assertTrue(fp.names_music_project(b"\xff\xd8" + NAME.upper().encode(enc) + b"\x00"), enc)

    def test_clean_text_passes(self):
        for s in ("diary_originals.zip", "etceter 4", "#manuscript #handwriting", "", b"\xff\xd8\x00"):
            self.assertFalse(fp.names_music_project(s), repr(s))

    def test_the_set_file_does_not_carry_it(self):
        self.assertFalse(fp.names_music_project(fp.SET_FILE.read_bytes()))


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = fp.Inputs(ROOT)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "pkg"
        fp.build(cls.inp, "diary1", "2026-11-30", cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_package_from_the_real_inputs_is_clean(self):
        files = [p for p in self.out.iterdir() if p.is_file()]
        self.assertTrue(any(p.name == "card.json" for p in files))
        for p in files:
            self.assertFalse(fp.names_music_project(p.read_bytes()), p.name)
        rec = json.loads((self.out / "card.json").read_text())
        self.assertIn("diary_originals.zip", rec["record"]["scan"]["archive"]["value"])

    def test_audit_finds_nothing_about_the_name_in_a_clean_package(self):
        self.assertFalse([f for f in public_audit.audit_package(self.out) if "music project" in f])

    def _inputs_with(self, change):
        inp = copy.copy(self.inp)
        inp.set = copy.deepcopy(self.inp.set)
        change(inp.set)
        return inp

    def _refuses_and_leaves_folder(self, inp, expect):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "caption.txt").write_text("earlier package\n")
            with self.assertRaises(fp.Refused) as cm:
                fp.build(inp, "diary1", "2026-11-30", out)
            msg = str(cm.exception)
            self.assertIn(expect, msg)
            self.assertFalse(fp.names_music_project(msg))   # the refusal never repeats the name
            self.assertEqual((out / "caption.txt").read_text(), "earlier package\n")
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["caption.txt"])

    def test_name_in_the_scan_provenance_is_refused_before_writing(self):
        def change(s):
            s["scan_provenance"]["archive"] = f"4444J99/{NAME} img/photos/diary/diary_originals.zip"
        self._refuses_and_leaves_folder(self._inputs_with(change), "card.json")

    def test_name_in_a_tag_is_refused_before_writing(self):
        real = fp.tags_for   # the five launch tags (#253)

        def leaky(*a, **k):
            return list(real(*a, **k)) + ["#" + NAME.upper()]

        inp = self.inp
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fp, "tags_for", leaky):
            with self.assertRaises(fp.Refused) as cm:
                fp.build(inp, "diary1", "2026-11-30", Path(d) / "x")
            self.assertIn("caption.txt", str(cm.exception))
            self.assertIn("tags.txt", str(cm.exception))
            self.assertFalse((Path(d) / "x").exists())

    def test_name_in_slide_bytes_is_refused_and_slides_removed(self):
        real = fp.save_jpeg

        def leaky(img, path):
            real(img, path)
            Path(path).write_bytes(Path(path).read_bytes() + NAME.encode("utf-16-le"))

        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "pkg"
            fp.build(self.inp, "diary1", "2026-11-30", out)   # an earlier package in the folder
            before = {p.name: p.read_bytes() for p in out.iterdir()}
            with mock.patch.object(fp, "save_jpeg", leaky), self.assertRaises(fp.Refused) as cm:
                fp.build(self.inp, "diary1", "2026-11-30", out)
            self.assertIn("vf-0001_01.jpg", str(cm.exception))
            self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, before)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["pkg"])   # no staging left behind

    def test_cli_exits_64_on_refusal(self):
        def change(s):
            s["scan_provenance"]["archive"] = NAME
        inp = self._inputs_with(change)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fp, "Inputs", lambda *a, **k: inp), \
                mock.patch("sys.stderr"):
            self.assertEqual(fp.main(["page", "diary1", "--date", "2026-11-30", "--out", str(Path(d) / "p")]), 64)

    def test_audit_reports_a_package_file_that_names_it(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "pkg"
            fp.build(self.inp, "diary1", "2026-11-30", out)
            (out / "alt.txt").write_text((out / "alt.txt").read_text() + NAME + "\n")
            found = public_audit.audit_package(out)
            self.assertIn("alt.txt: names the music project, a different work (#4)", found)
            ours = [f for f in found if "music project" in f]
            self.assertEqual(len(ours), 1)
            self.assertFalse(fp.names_music_project(ours[0]))   # the finding never repeats the name


if __name__ == "__main__":
    unittest.main()
