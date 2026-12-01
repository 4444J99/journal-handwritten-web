"""Instagram's carousel limits as lighter-gate check 5 (journal-handwritten-web #278).

A package fails when a slide is not the 1080 x 1080 square, a scan image was drawn above its true
size, the caption is over 2,200 characters, it carries more than 30 hashtags, it has more than 10
slides, a slide has no alt text, or (check 3, reused) a slide still carries metadata. Rebuilding the
same page gives byte-identical files.
"""
import contextlib
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_gate as gate  # noqa: E402
import facsimile_post as fp  # noqa: E402
import public_audit  # noqa: E402

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"


def tree(d):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(d).iterdir())}


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fp.main(argv)
    return code, out.getvalue(), err.getvalue()


def square(path, size=(1080, 1080), **kw):
    Image.new("RGB", size, "white").save(path, "JPEG", **kw)
    return Path(path)


class CheckLimits(unittest.TestCase):
    """gate.check_limits on synthetic slides."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def slides(self, n, size=(1080, 1080)):
        return [square(self.d / f"vf-0009_{i + 1:02d}.jpg", size) for i in range(n)]

    def alt(self, n):
        return [f"Slide {i + 1}: text." for i in range(n)]

    def place(self, source, placed):
        return {"vf-0009_01.jpg": [{"what": "page", "source": list(source), "placed": list(placed)},
                                   {"what": "backdrop", "source": list(source), "placed": list(source)}]}

    def check(self, slides, placements, caption, alt, scan=0):
        return gate.check_limits(slides, placements, caption, alt, scan)

    def test_scan_slides_need_placement_records(self):
        """No evidence is not a pass: a scan slide without its page and backdrop records fails."""
        for pl in ({}, {"vf-0009_01.jpg": []},
                   {"vf-0009_01.jpg": [{"what": "backdrop", "source": [9, 9], "placed": [9, 9]}]},
                   {"vf-0009_01.jpg": [{"what": "page", "source": [9, 9], "placed": [9, 9]}]}):
            ok, why = self.check(self.slides(2), pl, "x", self.alt(2), scan=1)
            self.assertFalse(ok, pl)
            self.assertIn("enlarged: vf-0009_01.jpg has no placement record for its scan image and backdrop", why)
        self.assertTrue(self.check(self.slides(2), self.place((9, 9), (9, 9)), "x", self.alt(2), scan=1)[0])

    def test_truncated_slide_fails(self):
        s = self.slides(1)
        data = s[0].read_bytes()
        s[0].write_bytes(data[:len(data) // 2])
        ok, why = self.check(s, {}, "x", self.alt(1))
        self.assertFalse(ok)
        self.assertIn("size: vf-0009_01.jpg unreadable", why)

    def test_a_fitting_package_passes(self):
        ok, why = self.check(self.slides(10), self.place((1390, 1959), (639, 900)), "x #a #b", self.alt(10), scan=1)
        self.assertTrue(ok, why)
        self.assertIn("10 slides of 1080 x 1080", why)
        self.assertIn("2 hashtags", why)

    def test_slide_not_square(self):
        s = self.slides(3)
        square(s[1], (1080, 1350))
        ok, why = self.check(s, {}, "x", self.alt(3))
        self.assertFalse(ok)
        self.assertEqual(why, "size: vf-0009_02.jpg is 1080 x 1350 (not 1080 x 1080)")

    def test_slide_wrong_square(self):
        s = self.slides(1, (1000, 1000))
        ok, why = self.check(s, {}, "x", self.alt(1))
        self.assertFalse(ok)
        self.assertIn("size: vf-0009_01.jpg is 1000 x 1000", why)

    def test_unreadable_slide(self):
        s = self.slides(1)
        s[0].write_bytes(b"not a jpeg")
        ok, why = self.check(s, {}, "x", self.alt(1))
        self.assertFalse(ok)
        self.assertIn("size: vf-0009_01.jpg unreadable", why)

    def test_enlarged_past_true_size(self):
        for placed in ((1391, 900), (600, 1960)):
            ok, why = self.check(self.slides(1), self.place((1390, 1959), placed), "x", self.alt(1))
            self.assertFalse(ok, placed)
            self.assertTrue(why.startswith("enlarged: vf-0009_01.jpg page drawn at"), why)
        ok, _ = self.check(self.slides(1), self.place((1390, 1959), (1390, 1959)), "x", self.alt(1))
        self.assertTrue(ok)   # true size is allowed

    def test_placement_for_missing_slide_or_malformed(self):
        ok, why = self.check(self.slides(1), {"vf-0009_05.jpg": []}, "x", self.alt(1))
        self.assertFalse(ok)
        self.assertIn("not a slide", why)
        ok, why = self.check(self.slides(1), {"vf-0009_01.jpg": [{"what": "page"}]}, "x", self.alt(1))
        self.assertFalse(ok)
        self.assertIn("unreadable placement record", why)

    def test_caption_length(self):
        self.assertTrue(self.check(self.slides(1), {}, "x" * 2200, self.alt(1))[0])
        ok, why = self.check(self.slides(1), {}, "x" * 2201, self.alt(1))
        self.assertFalse(ok)
        self.assertEqual(why, "caption: 2201 characters (at most 2200)")

    def test_hashtags(self):
        thirty = " ".join(f"#t{i}" for i in range(30))
        self.assertTrue(self.check(self.slides(1), {}, thirty, self.alt(1))[0])
        ok, why = self.check(self.slides(1), {}, thirty + " #extra", self.alt(1))
        self.assertFalse(ok)
        self.assertEqual(why, "hashtags: 31 (at most 30)")
        # a '#' inside a word or doubled is not a new hashtag
        self.assertTrue(self.check(self.slides(1), {}, thirty + " a#b ##", self.alt(1))[0])

    def test_slide_count(self):
        ok, why = self.check(self.slides(11), {}, "x", self.alt(11))
        self.assertFalse(ok)
        self.assertEqual(why, "slides: 11 slides (1 to 10)")
        ok, why = self.check([], {}, "x", [])
        self.assertFalse(ok)
        self.assertIn("slides: 0 slides", why)

    def test_alt_text(self):
        alt = self.alt(4)
        ok, why = self.check(self.slides(4), {}, "x", alt[:2] + ["Slide 3: "] + alt[3:])
        self.assertFalse(ok)
        self.assertEqual(why, "alt: no alt text for vf-0009_03.jpg")
        ok, why = self.check(self.slides(4), {}, "x", alt[:3])
        self.assertFalse(ok)
        self.assertEqual(why, "alt: no alt text for vf-0009_04.jpg")
        ok, why = self.check(self.slides(2), {}, "x", alt)
        self.assertFalse(ok)
        self.assertIn("alt: alt text for slides that do not exist: 3, 4", why)

    def test_every_failing_part_is_named(self):
        s = self.slides(11)
        square(s[0], (1080, 1081))
        ok, why = self.check(s, self.place((10, 10), (20, 20)), "#a " * 31 + "x" * 2200, self.alt(10))
        self.assertFalse(ok)
        for part in ("slides:", "size:", "enlarged:", "caption:", "hashtags:", "alt:"):
            self.assertIn(part, why)

    def test_report_has_five_lines(self):
        r = {n: (True, "ok") for n in gate.NAMES}
        r["limits"] = (False, "alt: no alt text for vf-0009_03.jpg")
        lines = gate.report_lines(r)
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[4], "5 limits    FAIL  alt: no alt text for vf-0009_03.jpg")
        self.assertFalse(gate.passed(r))


class PackageLimits(unittest.TestCase):
    """The checker wired into the package build, the `page` command and the `limits` command."""

    @classmethod
    def setUpClass(cls):
        cls.inp = fp.Inputs(ROOT, DB)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.a = Path(cls.tmp.name) / "a"
        cls.res = fp.build(cls.inp, "diary1", "2026-11-30", cls.a)
        cls.first = tree(cls.a)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def copy(self):
        d = Path(self.tmp.name) / f"c{len(list(Path(self.tmp.name).iterdir()))}"
        shutil.copytree(self.a, d)
        return d

    def test_gate_has_five_passing_lines(self):
        lines = (self.a / "gate.txt").read_text().splitlines()
        self.assertEqual(len(lines), 5)
        self.assertTrue(lines[4].startswith("5 limits    PASS  10 slides of 1080 x 1080"), lines[4])
        self.assertTrue(all(" PASS " in ln for ln in lines), lines)

    def test_placements_recorded_and_within_true_size(self):
        man = json.loads((self.a / "manifest.json").read_text())
        pl = man["placements"]
        self.assertEqual(sorted(pl), ["vf-0001_01.jpg", "vf-0001_02.jpg", "vf-0001_03.jpg"])
        with Image.open(self.inp.scan_path("diary1")) as im:
            true = list(im.size)
        self.assertEqual(pl["vf-0001_01.jpg"][0], {"what": "page", "source": true,
                                                  "placed": pl["vf-0001_01.jpg"][0]["placed"]})
        for name, entries in pl.items():
            self.assertEqual([e["what"] for e in entries][1], "backdrop")
            for e in entries:
                self.assertLessEqual(e["placed"][0], e["source"][0], name)
                self.assertLessEqual(e["placed"][1], e["source"][1], name)
            self.assertLessEqual(entries[0]["source"][1], true[1])   # a half is no taller than the page

    def test_rebuild_same_page_is_byte_identical(self):
        """Rebuilding into the same folder, and into a fresh one, gives the same bytes."""
        fp.build(fp.Inputs(ROOT, DB), "diary1", "2026-11-30", self.a)
        self.assertEqual(tree(self.a), self.first)
        with tempfile.TemporaryDirectory() as d:
            fp.build(fp.Inputs(ROOT, DB), "diary1", "2026-11-30", Path(d))
            self.assertEqual(tree(d), self.first)

    def test_limits_command_passes_a_built_package(self):
        code, out, _ = run(["limits", str(self.a)])
        self.assertEqual(code, 0, out)
        self.assertIn("3 metadata  PASS", out)
        self.assertIn("5 limits    PASS", out)

    def test_limits_command_names_the_failed_check(self):
        cases = []
        d = self.copy()
        with Image.open(d / "vf-0001_05.jpg") as im:
            im.crop((0, 0, 1080, 1079)).save(d / "vf-0001_05.jpg", "JPEG")
        cases.append((d, "5 limits    FAIL  size: vf-0001_05.jpg is 1080 x 1079 (not 1080 x 1080)"))
        d = self.copy()
        exif = Image.Exif()
        exif[0x010F] = "maker"
        with Image.open(d / "vf-0001_01.jpg") as im:
            im.save(d / "vf-0001_01.jpg", "JPEG", exif=exif.tobytes())
        cases.append((d, "3 metadata  FAIL  vf-0001_01.jpg: APP1 (Exif/XMP)"))
        d = self.copy()
        (d / "alt.txt").write_text("\n".join((self.a / "alt.txt").read_text().splitlines()[:-1]) + "\n")
        cases.append((d, "5 limits    FAIL  alt: no alt text for vf-0001_10.jpg"))
        d = self.copy()
        (d / "caption.txt").write_text((self.a / "caption.txt").read_text() + "x" * 2200)
        cases.append((d, "5 limits    FAIL  caption:"))
        d = self.copy()
        (d / "caption.txt").write_text((self.a / "caption.txt").read_text() + " #t" * 27)
        cases.append((d, "5 limits    FAIL  hashtags: 31 (at most 30)"))
        d = self.copy()
        shutil.copy(d / "vf-0001_10.jpg", d / "vf-0001_11.jpg")
        cases.append((d, "5 limits    FAIL  slides: 11 slides (1 to 10)"))
        d = self.copy()
        man = json.loads((d / "manifest.json").read_text())
        man["placements"]["vf-0001_02.jpg"][0]["placed"] = [5000, 5000]
        (d / "manifest.json").write_text(json.dumps(man))
        cases.append((d, "5 limits    FAIL  enlarged: vf-0001_02.jpg half 1 drawn at 5000 x 5000"))
        d = self.copy()
        man = json.loads((d / "manifest.json").read_text())
        del man["placements"]
        (d / "manifest.json").write_text(json.dumps(man))
        cases.append((d, "5 limits    FAIL  enlarged: manifest.json records no placements"))
        d = self.copy()
        man = json.loads((d / "manifest.json").read_text())
        man["placements"] = {}
        (d / "manifest.json").write_text(json.dumps(man))
        cases.append((d, "5 limits    FAIL  enlarged: vf-0001_01.jpg has no placement record"))
        d = self.copy()
        data = (d / "vf-0001_06.jpg").read_bytes()
        (d / "vf-0001_06.jpg").write_bytes(data[:len(data) // 2])
        cases.append((d, "5 limits    FAIL  size: vf-0001_06.jpg unreadable"))
        for d, expect in cases:
            code, out, _ = run(["limits", str(d)])
            self.assertEqual(code, 2, (expect, out))
            self.assertIn(expect, out)

    def test_limits_command_refuses_a_missing_folder(self):
        code, _, err = run(["limits", str(Path(self.tmp.name) / "nope")])
        self.assertEqual(code, 64)
        self.assertIn("not a package folder", err)

    def test_enlarging_build_fails_the_gate_and_the_page_command(self):
        def enlarge(img, box):
            return img.resize((img.width * 2, img.height * 2))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fp, "contain_no_enlarge", enlarge):
            code, out, _ = run(["page", "diary1", "--date", "2026-11-30", "--db", str(DB), "--out", d])
            self.assertEqual(code, 2)
            self.assertIn("5 limits    FAIL  enlarged: vf-0001_01.jpg page drawn at", out)
            self.assertEqual(json.loads((Path(d) / "manifest.json").read_text())["gate"], "fail")

    def test_queue_skips_a_page_that_fails_limits(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(gate, "SLIDES_MAX", 9):
            res = fp.queue(self.inp, "2026-12-01", 1, 1, Path(d))
            skip = [s for s in res["skipped"] if s["page"] == "diary1"]
            self.assertEqual(len(skip), 1)
            self.assertIn("limits: slides: 10 slides (1 to 9)", skip[0]["reason"])

    def test_public_audit_wants_the_five_line_report(self):
        d = self.copy()
        self.assertEqual([f for f in public_audit.audit_package(d) if "gate.txt" in f], [])
        lines = (d / "gate.txt").read_text().splitlines()
        (d / "gate.txt").write_text("\n".join(lines[:4]) + "\n")
        self.assertIn("gate.txt: not a 5-line gate report (exposure, people, metadata, caption, limits)",
                      public_audit.audit_package(d))


if __name__ == "__main__":
    unittest.main()
