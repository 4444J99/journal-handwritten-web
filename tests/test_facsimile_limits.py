"""Platform limits for a facsimile package (journal-handwritten-web #278).

A package must post in a minute, so the build holds it to Instagram's carousel limits and the
tool's square format (facsimile_gate.check_limits, report in limits.txt), and the page command
names the exact check that failed. Rebuilding the same page gives byte-identical files.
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
import posting_log  # noqa: E402
import public_audit as pa  # noqa: E402


sys.path.insert(0, str(Path(__file__).resolve().parent))
import posted_isolation  # noqa: E402


def setUpModule():
    posted_isolation.isolate()   # these tests were written for an empty posting log (#253)


def tearDownModule():
    posted_isolation.restore()

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"


def tree(d):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(d).iterdir()) if p.is_file()}


def jpeg(size=(1080, 1350), **kw):
    b = io.BytesIO()
    Image.new("RGB", size, "white").save(b, "JPEG", **kw)
    return b.getvalue()


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = fp.main(argv)
    return rc, out.getvalue(), err.getvalue()


class BuiltPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.inp = fp.Inputs(ROOT, DB)
        cls.a = Path(cls.tmp.name) / "a" / "vf-0001"
        cls.res = fp.build(cls.inp, "diary1", "2026-11-30", cls.a)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def copy(self, name):
        d = Path(self.tmp.name) / name / "vf-0001"
        shutil.copytree(self.a, d)
        return d

    def failing(self, d):
        return {line.split(":")[0] for line in gate.limits_failures(fp.package_limits(d))}

    # ------------------------------------------------------------ the clean package

    def test_report_has_every_limit_and_all_pass(self):
        lines = (self.a / "limits.txt").read_text().splitlines()
        self.assertEqual([ln.split()[1] for ln in lines], list(gate.LIMIT_NAMES))
        self.assertTrue(all(ln.split()[2] == "PASS" for ln in lines), lines)
        self.assertTrue(gate.limits_passed(self.res["limits"]))
        man = json.loads((self.a / "manifest.json").read_text())
        self.assertEqual(man["limits"], "pass")
        self.assertIn("limits.txt", man["files"])

    def test_geometry_covers_the_page_slides_and_never_enlarges(self):
        man = json.loads((self.a / "manifest.json").read_text())
        geo = man["slides"]
        self.assertEqual([g["slide"] for g in geo], ["vf-0001_01.jpg"])   # one image per page (#253)
        with Image.open(ROOT / "site" / "img" / "p" / "diary1.jpg") as im:
            true = [im.width, im.height]
        for g in geo:
            self.assertEqual(g["scan"], true)
            self.assertLessEqual(g["drawn"][0], g["source"][0])
            self.assertLessEqual(g["drawn"][1], g["source"][1])
            self.assertNotIn("backdrop", g)            # flat grey: no backdrop made from the scan
        self.assertEqual(geo[0]["source"], true)   # slide 1 is the whole page

    def test_standalone_recheck_and_cli_pass(self):
        self.assertEqual(self.failing(self.a), set())
        rc, out, err = run(["limits", str(self.a)])
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(out.splitlines()), len(gate.LIMIT_NAMES))
        self.assertEqual(err, "")

    def test_cli_refuses_a_folder_that_is_not_a_package(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run(["limits", d])[0], 64)

    def test_public_audit_finds_nothing_on_the_clean_package(self):
        self.assertEqual([f for f in pa.audit_package(self.a) if f.startswith("limits")], [])

    # ------------------------------------------------------------ determinism

    def test_rebuild_is_byte_identical(self):
        b = Path(self.tmp.name) / "b" / "vf-0001"
        fp.build(fp.Inputs(ROOT, DB), "diary1", "2026-11-30", b)
        self.assertEqual(tree(self.a), tree(b))
        before = tree(b)
        fp.build(fp.Inputs(ROOT, DB), "diary1", "2026-11-30", b)   # in place, over its own files
        self.assertEqual(tree(b), before)

    def test_rebuild_of_a_one_block_page_is_byte_identical(self):
        inp = fp.Inputs(ROOT, DB)
        one = next(pid for pid in inp.order if len(fp.page_blocks(inp, pid)) == 1 and pid not in inp.flagged)
        with tempfile.TemporaryDirectory() as t:
            x, y = Path(t) / "x", Path(t) / "y"
            fp.build(inp, one, "2026-12-02", x)
            fp.build(fp.Inputs(ROOT, DB), one, "2026-12-02", y)
            self.assertEqual(tree(x), tree(y))
            self.assertEqual(len(json.loads((x / "manifest.json").read_text())["slides"]), 1)
            self.assertEqual(self.failing(x), set())

    # ------------------------------------------------------------ each limit fails on its own

    def test_size_fails_for_a_slide_not_1080_by_1350(self):
        d = self.copy("size")
        (d / "vf-0001_01.jpg").write_bytes(jpeg((1080, 1080)))
        self.assertEqual(self.failing(d), {"size"})
        rc, _, err = run(["limits", str(d)])
        self.assertEqual(rc, 2)
        self.assertIn("limits FAIL  size: not 1080 x 1350: vf-0001_01.jpg: 1080 x 1080", err)

    def test_size_fails_for_a_file_that_is_not_a_jpeg(self):
        d = self.copy("notjpeg")
        (d / "vf-0001_01.jpg").write_bytes(b"\x89PNG not a jpeg")
        self.assertIn("size", self.failing(d))

    def test_scale_fails_when_the_page_was_enlarged(self):
        d = self.copy("enlarged")
        man = json.loads((d / "manifest.json").read_text())
        g = man["slides"][0]
        g["drawn"] = [g["source"][0] + 1, g["source"][1] + 1]
        (d / "manifest.json").write_text(json.dumps(man))
        self.assertEqual(self.failing(d), {"scale"})
        self.assertIn("page enlarged", fp.package_limits(d)["scale"][1])

    def test_scale_uses_the_repository_scan_not_the_manifest_claim(self):
        d = self.copy("claim")
        man = json.loads((d / "manifest.json").read_text())
        for g in man["slides"]:
            g["scan"] = [g["scan"][0] * 3, g["scan"][1] * 3]
            g["backdrop"] = list(g["scan"])
        (d / "manifest.json").write_text(json.dumps(man))
        self.assertEqual(self.failing(d), {"scale"})
        self.assertIn("backdrop enlarged", fp.package_limits(d)["scale"][1])

    def test_scale_fails_without_geometry(self):
        d = self.copy("nogeo")
        man = json.loads((d / "manifest.json").read_text())
        del man["slides"]
        (d / "manifest.json").write_text(json.dumps(man))
        self.assertEqual(self.failing(d), {"scale"})

    def test_caption_over_2200_fails(self):
        d = self.copy("caption")
        (d / "caption.txt").write_text("x" * 2201)
        self.assertEqual(self.failing(d), {"caption"})
        self.assertEqual(fp.package_limits(d)["caption"][1], "2201 characters (at most 2200)")

    def test_more_than_5_tags_fails(self):
        d = self.copy("tags")
        tags = [f"#t{i}" for i in range(6)]
        (d / "tags.txt").write_text("\n".join(tags) + "\n")
        self.assertEqual(self.failing(d), {"tags"})
        d2 = self.copy("tagsincaption")
        (d2 / "caption.txt").write_text((d2 / "caption.txt").read_text() + " ".join(tags) + "\n")
        self.assertEqual(self.failing(d2), {"tags"})

    def test_more_than_10_slides_fails(self):
        d = self.copy("slides")
        alt = (d / "alt.txt").read_text()
        for n in range(2, 12):
            (d / f"vf-0001_{n:02d}.jpg").write_bytes(jpeg())
            alt += f"Slide {n}: an extra slide.\n"
        (d / "alt.txt").write_text(alt)
        self.assertEqual(self.failing(d), {"slides"})
        self.assertEqual(fp.package_limits(d)["slides"][1], "11 slides (at most 10)")

    def test_missing_alt_text_fails(self):
        d = self.copy("alt")
        lines = (d / "alt.txt").read_text().splitlines()
        self.assertEqual(len(lines), 1)
        (d / "alt.txt").write_text("")
        self.assertEqual(self.failing(d), {"alt"})
        self.assertIn("no alt text for slide 1", fp.package_limits(d)["alt"][1])
        d2 = self.copy("altempty")
        (d2 / "alt.txt").write_text("Slide 1: \n")
        self.assertIn("no alt text for slide 1", fp.package_limits(d2)["alt"][1])
        d4 = self.copy("altlong")
        (d4 / "alt.txt").write_text("Slide 1: " + "x" * 101 + "\n")
        self.assertEqual(self.failing(d4), {"alt"})
        self.assertIn("alt text of 101 characters (at most 100)", fp.package_limits(d4)["alt"][1])
        d3 = self.copy("altgone")
        (d3 / "alt.txt").unlink()
        self.assertEqual(self.failing(d3), {"alt"})

    def test_metadata_fails(self):
        d = self.copy("meta")
        exif = Image.Exif()
        exif[0x010F] = "maker"
        (d / "vf-0001_01.jpg").write_bytes(jpeg(exif=exif.tobytes()))
        self.assertEqual(self.failing(d), {"metadata"})
        self.assertIn("vf-0001_01.jpg: APP1 (Exif/XMP)", fp.package_limits(d)["metadata"][1])

    def test_public_audit_reports_a_failing_limit_and_a_bad_report(self):
        d = self.copy("audit")
        (d / "caption.txt").write_text("x" * 2201)
        lim = (d / "limits.txt").read_text().replace("3 caption   PASS", "3 caption   FAIL")
        (d / "limits.txt").write_text(lim)
        out = pa.audit_package(d)
        self.assertIn("limits: caption: 2201 characters (at most 2200)", out)
        self.assertIn("limits.txt: check 3 caption FAIL", out)
        d2 = self.copy("auditmissing")
        (d2 / "limits.txt").unlink()
        self.assertIn("limits.txt: missing (rebuild the package)", pa.audit_package(d2))

    def test_posting_log_holds_a_package_over_a_limit(self):
        root = Path(self.tmp.name) / "log"
        d = root / "2026-11-30" / "vf-0001"
        shutil.copytree(self.a, d)
        self.assertEqual([p["gate"] for p in posting_log.packages(root)], ["pass"])
        man = json.loads((d / "manifest.json").read_text())
        man["limits"] = "fail"
        (d / "manifest.json").write_text(json.dumps(man))
        self.assertEqual([p["gate"] for p in posting_log.packages(root)], ["fail"])


class PackageCommand(unittest.TestCase):
    """The page and queue commands report the exact limit that failed."""

    def test_page_command_names_the_failing_limit_and_exits_2(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(gate, "SLIDES_MAX", 0):
            rc, out, err = run(["page", "diary1", "--date", "2026-11-30", "--db", str(DB), "--out", str(Path(t) / "p")])
            self.assertEqual(rc, 2)
            self.assertIn("limits FAIL  slides: 1 slides (at most 0)", err)
            self.assertIn("5 slides    FAIL  1 slides (at most 0)", out)
            self.assertEqual(json.loads((Path(t) / "p" / "manifest.json").read_text())["limits"], "fail")

    def test_page_command_passes_and_prints_the_limits(self):
        with tempfile.TemporaryDirectory() as t:
            rc, out, err = run(["page", "diary1", "--date", "2026-11-30", "--db", str(DB), "--out", str(Path(t) / "p")])
            self.assertEqual(rc, 0, err)
            self.assertIn("7 metadata  PASS", out)

    def test_queue_skips_a_page_over_a_limit_with_the_check_named(self):
        inp = fp.Inputs(ROOT, DB)
        inp.order = inp.order[:3]   # every page fails the patched limit: keep the walk short
        with tempfile.TemporaryDirectory() as t, mock.patch.object(gate, "PLATFORM_TAGS_MAX", 1), \
                mock.patch.object(fp, "posted_pages", lambda root=None: {}):
            res = fp.queue(inp, "2026-11-30", 1, 1, Path(t))
            self.assertEqual(res["slots"], [])
            reasons = [s["reason"] for s in res["skipped"]
                       if "flagged" not in s["reason"] and not s["reason"].startswith("copied passage")]
            self.assertTrue(reasons)
            self.assertTrue(all(r.startswith("platform limits failed: tags: 5 hashtags (at most 1)") for r in reasons),
                            reasons)

    def test_rebuild_queue_reports_limits(self):
        inp = fp.Inputs(ROOT, DB)
        with tempfile.TemporaryDirectory() as t, mock.patch.object(fp, "posted_pages", lambda root=None: {}):
            fp.build(inp, "diary1", "2026-11-30", Path(t) / "2026-11-30" / "vf-0001")
            res = fp.rebuild_queue(inp, Path(t))
            self.assertEqual([r["limits"] for r in res["rebuilt"]], ["pass"])


class Checks(unittest.TestCase):
    """The limit functions on their own."""

    def test_jpeg_size_reads_the_frame_header(self):
        self.assertEqual(gate._jpeg_size(jpeg((640, 480))), (640, 480))
        self.assertEqual(gate._jpeg_size(jpeg((64, 32), progressive=True)), (64, 32))
        with self.assertRaises(ValueError):
            gate._jpeg_size(b"not a jpeg")
        with self.assertRaises(ValueError):
            gate._jpeg_size(b"\xff\xd8\xff\xd9")

    def test_size_holds_the_file_size_at_8_mb(self):
        """Meta's IG User Media reference: "File size: 8 MB maximum" (#453). The edge is 8,000,000 bytes."""
        self.assertEqual(gate.SLIDE_BYTES_MAX, 8_000_000)
        base = jpeg(gate.SLIDE_SIZE)
        with tempfile.TemporaryDirectory() as t:
            at, over = Path(t) / "at_01.jpg", Path(t) / "over_01.jpg"
            # padding after the end-of-image marker keeps the frame header readable
            at.write_bytes(base + b"\0" * (gate.SLIDE_BYTES_MAX - len(base)))
            over.write_bytes(base + b"\0" * (gate.SLIDE_BYTES_MAX - len(base) + 1))
            self.assertEqual(at.stat().st_size, gate.SLIDE_BYTES_MAX)
            ok, why = gate.check_slide_size([at])
            self.assertTrue(ok, why)
            ok, why = gate.check_slide_size([at, over])
            self.assertFalse(ok)
            self.assertEqual(why, f"over 8000000 bytes: over_01.jpg: 8000001 bytes")

    def test_scale(self):
        ok = {"slide": "s_01.jpg", "scan": [100, 200], "source": [100, 200], "drawn": [50, 100], "backdrop": [100, 200]}
        self.assertTrue(gate.check_scale(["s_01.jpg", "s_02.jpg"], [ok])[0])
        self.assertFalse(gate.check_scale(["s_01.jpg"], [])[0])
        self.assertFalse(gate.check_scale(["s_01.jpg"], None)[0])
        self.assertFalse(gate.check_scale(["s_01.jpg"], [ok, ok])[0])                       # listed twice
        self.assertFalse(gate.check_scale(["s_01.jpg"], [dict(ok, slide="s_09.jpg")])[0])   # not a slide
        self.assertFalse(gate.check_scale(["s_01.jpg"], [dict(ok, drawn=None)])[0])        # incomplete
        self.assertFalse(gate.check_scale(["s_01.jpg"], [dict(ok, source=[101, 200])])[0])
        self.assertFalse(gate.check_scale(["s_01.jpg"], [dict(ok, drawn=[100, 201])])[0])
        self.assertFalse(gate.check_scale(["s_01.jpg"], [dict(ok, backdrop=[100, 201])])[0])
        self.assertFalse(gate.check_scale(["s_01.jpg"], [dict(ok, drawn=[True, 1])])[0])   # not a size
        self.assertFalse(gate.check_scale(["s_01.jpg", "s_02.jpg"], [dict(ok, slide="s_02.jpg")])[0])  # no full page
        ten = [f"s_{i:02d}.jpg" for i in range(1, 11)]
        self.assertFalse(gate.check_scale(ten, [ok])[0])  # both half-page slides need geometry

    def test_truncated_jpeg_does_not_pass_slide_size(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "broken.jpg"
            p.write_bytes(jpeg(gate.SLIDE_SIZE)[:-20])
            self.assertFalse(gate.check_slide_size([p])[0])

    def test_tag_count_reads_tags_and_caption(self):
        self.assertTrue(gate.check_tag_count(["#a"] * 5, "")[0])
        self.assertFalse(gate.check_tag_count(["#a"] * 6, "")[0])
        self.assertFalse(gate.check_tag_count([], " ".join(f"#t{i}" for i in range(6)))[0])
        self.assertTrue(gate.check_tag_count([], "size#1 &#39; ##x " * 40)[0])   # not hashtags

    def test_slide_count(self):
        self.assertFalse(gate.check_slide_count(0)[0])
        self.assertTrue(gate.check_slide_count(10)[0])
        self.assertFalse(gate.check_slide_count(11)[0])

    def test_alt(self):
        good = ["Slide 1: a", "Slide 2: b"]
        self.assertTrue(gate.check_alt(good, 2)[0])
        self.assertFalse(gate.check_alt(good, 3)[0])
        self.assertFalse(gate.check_alt(good + ["Slide 3: c"], 2)[0])
        self.assertFalse(gate.check_alt(["Slide 1: a", "Slide 1: b"], 1)[0])
        self.assertFalse(gate.check_alt(["Slide 2: b", "Slide 1: a"], 2)[0])
        self.assertFalse(gate.check_alt(["a", "Slide 2: b"], 2)[0])
        self.assertFalse(gate.check_alt([], 1)[0])
        self.assertTrue(gate.check_alt(["Slide 1: " + "x" * gate.ALT_MAX], 1)[0])
        self.assertFalse(gate.check_alt(["Slide 1: " + "x" * (gate.ALT_MAX + 1)], 1)[0])

    def test_scale_without_a_backdrop(self):
        ok = {"slide": "s_01.jpg", "scan": [100, 200], "source": [100, 200], "drawn": [50, 100]}
        self.assertTrue(gate.check_scale(["s_01.jpg"], [ok])[0])
        self.assertFalse(gate.check_scale(["s_01.jpg"], [dict(ok, drawn=[101, 200])])[0])
        self.assertFalse(gate.check_scale(["s_01.jpg"], [dict(ok, backdrop=None)])[0])   # present but not a size

    def test_check_limits_with_no_slides(self):
        res = gate.check_limits([], "", [], [], None)
        self.assertEqual(gate.limits_failures(res)[0], "scale: no slide geometry recorded, so the scale cannot be checked")
        self.assertFalse(res["slides"][0])
        self.assertFalse(res["metadata"][0])
        self.assertEqual(len(gate.limits_lines(res)), len(gate.LIMIT_NAMES))


if __name__ == "__main__":
    unittest.main()


class Sources(unittest.TestCase):
    """Every limit constant in facsimile_gate has a row in the sources table (#453)."""

    def rows(self):
        text = (ROOT / "docs" / "facsimile.md").read_text(encoding="utf-8")
        start = text.index("### Sources for the limits")
        end = text.index("\n## ", start)
        rows = {}
        for line in text[start:end].splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 6 and cells[0].startswith("`") and not set(cells[0]) <= {"-"}:
                rows[cells[0].strip("`")] = cells
        return rows

    def test_every_limit_constant_has_a_row(self):
        import re
        names = sorted(n for n in vars(gate) if re.fullmatch(r"[A-Z][A-Z_]*_(MAX|MIN|SIZE)", n))
        self.assertIn("SLIDE_BYTES_MAX", names)
        rows = self.rows()
        self.assertEqual(sorted(set(names) - set(rows)), [], "a limit constant has no sources row")
        for n in names:
            v = getattr(gate, n)
            want = " x ".join(str(x) for x in v) if isinstance(v, tuple) else str(v)
            self.assertEqual(rows[n][1].replace(",", ""), want, f"{n}: the figure in code differs from the table")
            self.assertTrue(rows[n][3], f"{n}: no source")
            self.assertTrue(rows[n][4], f"{n}: no date read")

    def test_the_post_builders_alt_limit_matches(self):
        self.assertEqual(fp.ALT_MAX, gate.ALT_MAX)
