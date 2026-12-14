"""Branch coverage for the facsimile tooling (journal-handwritten-web #273).

tools/facsimile_post.py and tools/facsimile_gate.py decide what goes public each day. These
tests exercise every branch of both: each of the four lighter-gate checks failing alone and
all together (in the checker and in a built package), a held page, a posted page never being
rebuilt, deterministic output, and every command-line path. tests/test_facsimile_post.py
covers the main package; this file covers the rest. No test reads or prints poem text, and
no test writes inside the repository: every package goes to a temporary folder.
"""
import contextlib
import copy
import hashlib
import io
import json
import runpy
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
import prosody  # noqa: E402


sys.path.insert(0, str(Path(__file__).resolve().parent))
import no_rulings  # noqa: E402
import posted_isolation  # noqa: E402


def setUpModule():
    posted_isolation.isolate()   # these tests were written for an empty posting log (#253)


def tearDownModule():
    posted_isolation.restore()

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"
GOOD_CARD = {"time": {"written": "2014/2015 est.", "written.basis": "null"}}
GOOD_PAGE = {"reader": {"sp": {"s": "right", "cb": [1, 2, 3, 4]}}}


def tree(d):
    """Every file under d (relative path -> sha256)."""
    d = Path(d)
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(d.rglob("*")) if p.is_file()}


def inputs(**over):
    """A fresh Inputs with the delta export; attributes in `over` replace the loaded ones."""
    inp = fp.Inputs(ROOT, DB)
    for k, v in over.items():
        setattr(inp, k, v)
    return inp


def cleared(**over):
    """inputs() with the author's Studio decision quoted-diary2 = post (#409)."""
    inp = inputs(**over)
    inp.db = copy.deepcopy(inp.db)
    inp.db.setdefault("decisions", {})["quoted-diary2"] = {"choice": "post"}
    return inp


def quiet(fn, *a, **kw):
    """Run fn with stdout and stderr captured; returns (result, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        res = fn(*a, **kw)
    return res, out.getvalue(), err.getvalue()


def jpeg(**kw):
    b = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(b, "JPEG", **kw)
    return b.getvalue()


# ================================================================== the checker, check by check

class JpegParser(unittest.TestCase):
    def test_not_a_jpeg(self):
        with self.assertRaisesRegex(ValueError, "no SOI"):
            gate.jpeg_metadata_segments(b"\x89PNG\r\n")
        with self.assertRaisesRegex(ValueError, "no SOI"):
            gate.jpeg_metadata_segments(b"")

    def test_garbage_where_a_marker_belongs(self):
        with self.assertRaisesRegex(ValueError, "marker expected at byte 2"):
            gate.jpeg_metadata_segments(b"\xff\xd8\x00\x00")

    def test_fill_bytes_and_standalone_markers_are_skipped(self):
        # fill bytes (FF FF), a repeated SOI, TEM (01) and a restart marker carry no length
        data = jpeg()
        body = b"\xff\xff\xff\xd8\xff\x01\xff\xd3" + data[2:]
        self.assertEqual(gate.jpeg_metadata_segments(data[:2] + body), [])

    def test_every_app_segment_is_named(self):
        for marker in range(0xE1, 0xF0):
            seg = bytes([0xFF, marker]) + (4).to_bytes(2, "big") + b"ab"
            data = jpeg()
            segs = gate.jpeg_metadata_segments(data[:2] + seg + data[2:])
            self.assertEqual(segs, [gate.METADATA_MARKERS[marker]], hex(marker))
        self.assertEqual(gate.METADATA_MARKERS[0xE3], "APP3")
        self.assertNotIn(0xE0, gate.METADATA_MARKERS)  # APP0 (JFIF) is only pixel density

    def test_truncated_length(self):
        with self.assertRaisesRegex(ValueError, "truncated segment length"):
            gate.jpeg_metadata_segments(b"\xff\xd8\xff\xe0\x00")

    def test_header_ending_before_the_image_is_refused(self):
        # A file that stops before its start of scan holds no image: it must not pass as clean.
        for data, why in ((b"\xff\xd8", "SOI only"),
                          (b"\xff\xd8\xff", "fill byte at the end"),
                          (b"\xff\xd8\xff\xd9", "EOI before any scan"),
                          (b"\xff\xd8\xff\xe0\x00\x10" + b"\0" * 14, "JFIF header only"),
                          (b"\xff\xd8\xff\xe0\x00\x40", "length runs past the end")):
            with self.assertRaisesRegex(ValueError, "start of scan", msg=why):
                gate.jpeg_metadata_segments(data)

    def test_segments_after_the_scan_are_not_read(self):
        data = jpeg() + b"\xff\xfe\x00\x04ab"   # a comment after EOI is not header metadata
        self.assertEqual(gate.jpeg_metadata_segments(data), [])


class ExposureCheck(unittest.TestCase):
    def test_pass(self):
        ok, why = gate.check_exposure(GOOD_PAGE, [], {"p001": "series", "p002": "unsorted"})
        self.assertTrue(ok)
        self.assertIn("page crop only", why)

    def test_each_failure_alone(self):
        cases = {
            "whole spread": ({"reader": {"sp": {"s": "whole spread", "cb": [1, 2, 3, 4]}}}, [], {}),
            "no crop box": ({"reader": {"sp": {"s": "left"}}}, [], {}),
            "no reader record": ({}, [], {}),
            "identical scan": (GOOD_PAGE, ["diary9", "diary2"], {}),
            "reserve": (GOOD_PAGE, [], {"p001": "reserve"}),
            "archive": (GOOD_PAGE, [], {"p001": "archive"}),
            "unknown pool": (GOOD_PAGE, [], {"p001": "unknown"}),
        }
        for name, (page, same, pools) in cases.items():
            ok, why = gate.check_exposure(page, same, pools)
            self.assertFalse(ok, name)
        self.assertIn("diary2, diary9", gate.check_exposure(GOOD_PAGE, ["diary9", "diary2"], {})[1])
        why = gate.check_exposure(GOOD_PAGE, [], {"p2": "archive", "p1": "reserve", "p3": "series"})[1]
        self.assertTrue(why.endswith("p1 (reserve), p2 (archive)"))

    def test_spread_reason_comes_first(self):
        why = gate.check_exposure({"reader": {"sp": {"s": "whole spread"}}}, ["d"], {"p": "archive"})[1]
        self.assertIn("whole two-page spread", why)


class PeopleCheck(unittest.TestCase):
    def test_every_branch(self):
        self.assertEqual(gate.check_people("d", set(), {}),
                         (True, "not a visibility-flagged page (record check, not a visual one)"))
        self.assertEqual(gate.check_people("d", {"d"}, {"vis-d": {"choice": "public"}}),
                         (True, "flagged page the author marked public"))
        self.assertFalse(gate.check_people("d", {"d"}, {})[0])
        self.assertFalse(gate.check_people("d", {"d"}, {"vis-d": {"choice": "Public"}})[0])
        self.assertFalse(gate.check_people("d", set(), {"vis-d": {"choice": "private"}})[0])
        self.assertFalse(gate.check_people("d", {"d"}, {"vis-d": {"choice": "private"}})[0])
        # a decision that is not a document counts as no decision
        self.assertFalse(gate.check_people("d", {"d"}, {"vis-d": "public"})[0])
        self.assertTrue(gate.check_people("d", set(), {"vis-d": "private"})[0])
        # another page's decision does not apply
        self.assertFalse(gate.check_people("d", {"d"}, {"vis-e": {"choice": "public"}})[0])


class MetadataCheck(unittest.TestCase):
    def test_clean_files_and_every_problem_listed(self):
        with tempfile.TemporaryDirectory() as d:
            clean, com, bad = Path(d) / "a.jpg", Path(d) / "b.jpg", Path(d) / "c.jpg"
            clean.write_bytes(jpeg())
            com.write_bytes(jpeg(comment=b"x"))
            bad.write_bytes(b"not a jpeg")
            self.assertEqual(gate.check_metadata([clean]),
                             (True, "1 JPEG(s), no Exif, XMP, ICC, IPTC or comment segments"))
            self.assertEqual(gate.check_metadata([]), (True, "0 JPEG(s), no Exif, XMP, ICC, IPTC or comment segments"))
            ok, why = gate.check_metadata([clean, com, bad])
            self.assertFalse(ok)
            self.assertEqual(why, "b.jpg: COM (comment); c.jpg: not a JPEG (no SOI marker)")


class CaptionCheck(unittest.TestCase):
    def test_honest_written_values(self):
        for w in ("2014 est.", "2014/2015 est.", "2014/2015", "2014-05/2015", "2014-05-01/2014-06-30"):
            self.assertTrue(gate.check_caption("x", "x", {"time": {"written": w, "written.basis": "b"}}, [])[0], w)
        for w in (None, "", "2014", "2014-05-01", "c. 2014", "2014 est", "2014/2015 est. ", 2014):
            ok, why = gate.check_caption("x", "x", {"time": {"written": w, "written.basis": "b"}}, [])
            self.assertFalse(ok, w)
            self.assertIn("'written'", why)
        self.assertFalse(gate.check_caption("x", "x", {}, [])[0])

    def test_each_failure_alone_and_all_together(self):
        cases = {
            "caption is not the card text": ("x", "y", GOOD_CARD, []),
            "'written.basis' is missing": ("x", "x", {"time": {"written": "2014 est."}}, []),
            "6 tags (at most 5)": ("x", "x", GOOD_CARD, ["#t"] * 6),
            "#versforms is not used yet": ("x", "x", GOOD_CARD, ["#VersForms"]),
            "caption carries a URL": ("see www.example.org", "see www.example.org", GOOD_CARD, []),
            "2201 characters (at most 2200)": ("x" * 2201, "x" * 2201, GOOD_CARD, []),
        }
        for want, args in cases.items():
            self.assertEqual(gate.check_caption(*args), (False, want))
        self.assertTrue(gate.check_caption("x" * 2200, "x" * 2200, GOOD_CARD, ["#t"] * 5)[0])
        cap = "http://e.x " + "x" * 2200
        ok, why = gate.check_caption(cap, "other", {"time": {}}, ["#versforms"] * 6)
        self.assertFalse(ok)
        self.assertEqual(why.split("; "), [
            "caption is not the card text", "'written' is not a year range or an estimate",
            "'written.basis' is missing", "6 tags (at most 5)", "#versforms is not used yet",
            "caption carries a URL", f"{len(cap)} characters (at most 2200)"])

    def test_pass_detail(self):
        self.assertEqual(gate.check_caption("ab", "ab", GOOD_CARD, ["#a"]),
                         (True, "card text, written 2014/2015 est., 1 tags, 2 characters"))


class Report(unittest.TestCase):
    def test_each_check_failing_alone_and_together(self):
        for name in gate.NAMES:
            r = {n: (True, "ok") for n in gate.NAMES}
            r[name] = (False, "why")
            self.assertFalse(gate.passed(r), name)
            lines = gate.report_lines(r)
            self.assertEqual([("FAIL" in l) for l in lines], [n == name for n in gate.NAMES])
        r = {n: (False, "why") for n in gate.NAMES}
        self.assertFalse(gate.passed(r))
        self.assertEqual(gate.report_lines(r), [f"{i + 1} {n:<9} FAIL  why" for i, n in enumerate(gate.NAMES)])
        self.assertTrue(gate.passed({n: (True, "ok") for n in gate.NAMES}))


# ================================================================== the gate in a built package

def failing_jpeg(img, path):
    """save_jpeg, but with a comment segment (metadata the gate must catch)."""
    img.convert("RGB").save(path, "JPEG", comment=b"device", **fp.JPEG)


def breakers():
    """For each check, a function that makes a fresh Inputs fail it, and a context for the build."""
    def exposure(inp):
        inp.db = copy.deepcopy(inp.db)
        inp.db["release"]["p001"] = {"pool": "archive"}

    def people(inp):
        inp.flagged = set(inp.flagged) | {"diary1"}

    def caption(inp):
        inp.set = dict(inp.set, tags=dict(inp.set["tags"], form_unset="#versforms"))

    return {"exposure": (exposure, contextlib.nullcontext),
            "people": (people, contextlib.nullcontext),
            "metadata": (lambda inp: None, lambda: mock.patch.object(fp, "save_jpeg", failing_jpeg)),
            "caption": (caption, contextlib.nullcontext)}


class GateInPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def build_with(self, names, out):
        inp = inputs()
        b = breakers()
        with contextlib.ExitStack() as st:
            for n in names:
                b[n][0](inp)
                st.enter_context(b[n][1]())
            return fp.build(inp, "diary1", "2026-11-30", out)

    def test_each_check_failing_alone(self):
        for name in gate.NAMES:
            out = self.base / f"alone-{name}"
            res = self.build_with([name], out)
            failing = [n for n in gate.NAMES if not res["gate"][n][0]]
            self.assertEqual(failing, [name])
            report = (out / "gate.txt").read_text().splitlines()
            self.assertEqual([("FAIL" in l) for l in report], [n == name for n in gate.NAMES])
            self.assertEqual(json.loads((out / "manifest.json").read_text())["gate"], "fail")

    def test_all_four_failing_together(self):
        out = self.base / "together"
        res = self.build_with(list(gate.NAMES), out)
        self.assertEqual([n for n in gate.NAMES if res["gate"][n][0]], [])
        self.assertTrue(all("FAIL" in l for l in (out / "gate.txt").read_text().splitlines()))

    def test_exposure_from_an_identical_scan_and_a_spread(self):
        inp = inputs()
        digest = fp.sha256_bytes(inp.scan_path("diary1").read_bytes())
        self.assertEqual(fp.identical_scans(inp, "diary1", digest), [])
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "site" / "img" / "p").mkdir(parents=True)
            for pid in ("diary1", "diary2"):
                (root / "site" / "img" / "p" / f"{pid}.jpg").write_bytes(b"same")
            twin = inputs(root=root)
            self.assertEqual(fp.identical_scans(twin, "diary1", fp.sha256_bytes(b"same")), ["diary2"])
        inp.pages = copy.deepcopy(inp.pages)
        inp.pages["diary1"]["reader"]["sp"]["s"] = "whole spread"
        with tempfile.TemporaryDirectory() as d:
            res = fp.build(inp, "diary1", "2026-11-30", Path(d))
            self.assertFalse(res["gate"]["exposure"][0])
            self.assertTrue(all(res["gate"][n][0] for n in ("people", "metadata", "caption")))

    def test_people_decision_from_the_export(self):
        inp = inputs(flagged={"diary1"})
        inp.db = copy.deepcopy(inp.db)
        inp.db["decisions"]["vis-diary1"] = {"choice": "public"}
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(gate.passed(fp.build(inp, "diary1", "2026-11-30", Path(d))["gate"]))
            inp.db["decisions"]["vis-diary1"] = {"choice": "private"}
            self.assertFalse(fp.build(inp, "diary1", "2026-11-30", Path(d))["gate"]["people"][0])


# ================================================================== a held page, a posted page, the queue

class Queue(unittest.TestCase):
    def test_held_page_is_skipped_never_built(self):
        # diary2a: diary2 holds a copied passage and is held for that (#409, tests/test_facsimile_quoted.py)
        with no_rulings.patch():   # the rulings are merged when Inputs is built
            inp = inputs(order=["diary1", "diary4a", "diary2a"])
        self.assertIn("diary4a", inp.flagged)
        with tempfile.TemporaryDirectory() as d:
            res = fp.queue(inp, "2026-12-01", 1, 5, Path(d))
            self.assertEqual([s["page"] for s in res["slots"]], ["diary1", "diary2a"])
            self.assertEqual([s["day"] for s in res["slots"]], ["2026-12-01", "2026-12-02"])
            self.assertEqual(res["skipped"], [{"page": "diary4a", "id": inp.vf("diary4a"),
                                               "reason": "flagged page, held until the author rules on it"}])
            self.assertEqual(list(Path(d).glob(f"*/{inp.vf('diary4a')}")), [])

    def test_ruled_flagged_page_is_slated_and_built(self):
        inp = inputs(order=["diary1", "diary4a", "diary2a"])
        self.assertIn("diary4a", inp.flagged)
        with tempfile.TemporaryDirectory() as d:
            res = fp.queue(inp, "2026-12-01", 1, 5, Path(d))
            self.assertEqual([s["page"] for s in res["slots"]], ["diary1", "diary4a", "diary2a"])
            self.assertEqual(res["skipped"], [])
            self.assertTrue((Path(res["slots"][1]["dir"]) / "manifest.json").is_file())

    def test_failing_page_is_skipped_with_every_reason_and_its_folder_kept(self):
        inp = inputs(order=["diary1", "diary2a"])
        inp.db = copy.deepcopy(inp.db)
        inp.db["release"]["p001"] = {"pool": "reserve"}
        inp.flagged = set(inp.flagged) | {"x"}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fp, "save_jpeg", failing_jpeg):
            res = fp.queue(inp, "2026-12-01", 2, 5, Path(d))
            self.assertEqual(res["slots"], [])
            self.assertEqual([s["page"] for s in res["skipped"]], ["diary1", "diary2a"])
            r = res["skipped"][0]["reason"]
            self.assertTrue(r.startswith("lighter gate failed: exposure: "))
            self.assertIn("; metadata: ", r)
            self.assertNotIn("people:", r)
            # the failing package stays where it was built (kept, not retired)
            self.assertEqual(res["retired"], [])
            self.assertTrue((Path(res["skipped"][0]["dir"]) / "gate.txt").is_file())

    def test_posted_json_page_is_never_built(self):
        inp = inputs(order=["diary1", "diary2a"])
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(fp, "posted_pages", lambda root=ROOT: {"diary1": "2026-11-30"}):
            res = fp.queue(inp, "2026-12-01", 2, 5, Path(d))
            self.assertEqual([s["page"] for s in res["slots"]], ["diary2a"])
            self.assertEqual(res["posted"], ["diary1"])
            self.assertEqual(list(Path(d).glob("*/vf-0001")), [])

    def test_order_runs_out_before_the_count(self):
        inp = inputs(order=["diary1"])
        with tempfile.TemporaryDirectory() as d:
            res = fp.queue(inp, "2026-12-01", 2, 16, Path(d))
            self.assertEqual(len(res["slots"]), 1)
            self.assertEqual(res["retired"], [])

    def test_start_must_be_a_calendar_date(self):
        inp = inputs(order=["diary1"])
        with tempfile.TemporaryDirectory() as d:
            for bad in ("20261201", "2026-W49-2", "2026-12-32", "tomorrow"):
                with self.assertRaises(ValueError, msg=bad):
                    fp.queue(inp, bad, 2, 1, Path(d))
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_queue_is_deterministic(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            # diary2 holds a copied passage: the author's clearance (#409) keeps it in this queue
            fp.queue(cleared(order=["diary1", "diary2", "diary2a"]), "2026-12-01", 2, 3, Path(a))
            fp.queue(cleared(order=["diary1", "diary2", "diary2a"]), "2026-12-01", 2, 3, Path(b))
            self.assertEqual(tree(a), tree(b))
            self.assertEqual(len([k for k in tree(a) if k.endswith("manifest.json")]), 3)
            before = tree(a)
            r = fp.rebuild_queue(cleared(), Path(a))
            self.assertEqual(len(r["rebuilt"]), 3)
            self.assertEqual(tree(a), before)

    def test_retire_on_a_missing_root(self):
        self.assertEqual(fp.retire_stale(Path(tempfile.gettempdir()) / "facsimile-no-such-root", set(), "2026-12-01"), [])


class PostedNeverRebuilt(unittest.TestCase):
    def test_build_refuses_a_marked_folder_and_leaves_it_as_it_is(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "POSTED").write_text("2026-11-30\n")
            (out / "caption.txt").write_text("as posted\n")
            before = tree(out)
            with self.assertRaisesRegex(fp.Refused, "never rebuilt"):
                fp.build(inputs(), "diary1", "2026-11-30", out)
            self.assertEqual(tree(out), before)

    def test_page_command_refuses_a_page_in_posted_json(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(fp, "posted_pages", lambda root=ROOT: {"diary1": "2026-11-30"}):
            code, _, err = quiet(fp.main, ["page", "diary1", "--date", "2026-12-01", "--db", str(DB), "--out", d])
            self.assertEqual(code, 64)
            self.assertIn("diary1 is posted", err)
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_page_command_refuses_a_page_marked_posted_in_any_folder(self):
        with tempfile.TemporaryDirectory() as d:
            marked = Path(d) / "2026-11-30" / "vf-0001"
            marked.mkdir(parents=True)
            (marked / "manifest.json").write_text(json.dumps({"tool": "facsimile-post/2", "page": "diary1", "date": "2026-11-30"}))
            (marked / "POSTED").write_text("2026-11-30\n")
            out = Path(d) / "new"
            with mock.patch.object(fp, "_package_dirs", lambda root, retired=False: iter([marked])):
                code, _, err = quiet(fp.main, ["page", "diary1", "--date", "2026-12-01", "--db", str(DB),
                                               "--out", str(out)])
            self.assertEqual(code, 64)
            self.assertIn("never rebuilt", err)
            self.assertFalse(out.exists())

    def test_posted_pages_without_a_file(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(fp.posted_pages(Path(d)), {})
            (Path(d) / "release" / "facsimile").mkdir(parents=True)
            (Path(d) / "release" / "facsimile" / "posted.json").write_text('{"posted": null}')
            self.assertEqual(fp.posted_pages(Path(d)), {})


class BuildRefusals(unittest.TestCase):
    def test_unknown_page_bad_date_and_missing_scan(self):
        inp = inputs()
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "p"
            with self.assertRaisesRegex(fp.Refused, "unknown page"):
                fp.build(inp, "diary999", "2026-11-30", out)
            # the date names the folder and the card: only a real YYYY-MM-DD is accepted
            for bad in ("20261130", "2026-W48-1", "2026-11-31", "30/11/2026", ""):
                with self.assertRaises(ValueError, msg=bad):
                    fp.build(inp, "diary1", bad, out)
            with mock.patch.object(fp.Inputs, "scan_path", lambda self, pid: Path(d) / "none.jpg"):
                with self.assertRaisesRegex(fp.Refused, "no page scan for diary1"):
                    fp.build(inp, "diary1", "2026-11-30", out)
            self.assertFalse(out.exists())

    def test_no_permanent_identifier(self):
        inp = inputs()
        with self.assertRaisesRegex(fp.Refused, "no permanent identifier"):
            inp.vf("diary999")

    def test_damaged_export_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(fp.Refused, "^export: "):
                fp.Inputs(ROOT, Path(d) / "missing")

    def test_stale_prosody_is_refused(self):
        def stale(*a):
            raise prosody.Refused("stale")
        with mock.patch.object(prosody, "for_page", stale):
            with self.assertRaisesRegex(fp.Refused, "^stale$"):
                fp.page_prosody(inputs(), "diary1")

    def test_card_that_drops_a_field_is_caught(self):
        inp = inputs()
        scan = inp.scan_path("diary1")
        with Image.open(scan) as im:
            img = im.convert("RGB")
        fields = dict(fp.CARD_FIELDS, state=fp.CARD_FIELDS["state"] + ("extra",))
        with mock.patch.object(fp, "CARD_FIELDS", fields):
            with self.assertRaisesRegex(AssertionError, "card domain state"):
                fp.build_card(inp, "diary1", "2026-11-30", scan.read_bytes(), img)


# ================================================================== pieces of the package

class Pieces(unittest.TestCase):
    def test_cut_fraction(self):
        box = lambda y0, y1: {"geometry": {"studioBox": [0, y0, 1, y1]}}  # noqa: E731
        self.assertIsNone(fp.cut_fraction([]))
        self.assertIsNone(fp.cut_fraction([[box(0.1, 0.6)], [box(0.5, 0.9)]]))          # overlapping
        self.assertIsNone(fp.cut_fraction([[{"geometry": {}}], [{}]]))                    # no geometry
        self.assertEqual(fp.cut_fraction([[box(0.1, 0.2)], [box(0.3, 0.4)], [box(0.6, 0.9)]]), 0.5)
        # ties go to the earlier gap
        self.assertEqual(fp.cut_fraction([[box(0.0, 0.25)], [box(0.25, 0.75)], [box(0.75, 1.0)]]), 0.25)

    def test_page_slides_ignore_a_cut_at_the_edge(self):
        img = Image.new("RGB", (40, 60), "white")
        for cut, n in ((None, 1), (0.0, 1), (1.0, 1), (0.004, 1), (0.5, 3)):
            self.assertEqual(len(fp.page_slides(img, cut)), n, cut)

    def test_evidence_label(self):
        self.assertIsNone(fp.evidence_label(None))
        self.assertIsNone(fp.evidence_label([]))
        self.assertEqual(fp.evidence_label(["source/chronology.json C diary1 after x"]), "chronology C diary1")
        self.assertEqual(fp.evidence_label(["set estimate 2014"]), "set estimate")
        self.assertEqual(fp.evidence_label(["scan date (EXIF)", "set estimate", "other"]), "scan date +2")

    def test_weather_label(self):
        self.assertIsNone(fp.weather_label({}))
        self.assertIsNone(fp.weather_label({"value": "unknown"}))
        self.assertIsNone(fp.weather_label({"value": {}}))
        self.assertEqual(fp.weather_label({"value": {"temperature_2m_max": 20}}), "null..20 °C")
        self.assertEqual(fp.weather_label({"value": {"temperature_2m_min": 3, "temperature_2m_max": 9,
                                                     "precipitation_sum": 1.5, "wind_speed_10m_max": 12,
                                                     "weather_code": 61}}),
                         "3..9 °C · 1.5 mm · wind 12 km/h · WMO 61")
        self.assertEqual(fp.weather_label({"value": {"weather_code": 0}}), "WMO 0")

    def test_record_rows_without_a_chart_or_measurements(self):
        import card_fields
        u = {"value": card_fields.UNKNOWN}
        record = {
            "date_estimate": {k: u for k in ("earliest", "earliest_evidence", "latest", "latest_evidence", "precision")},
            "scan": {k: u for k in ("date", "clock_time", "time_zone", "precision", "basis", "device", "resolution",
                                    "embedded_metadata")},
            "prosody": {k: u for k in ("syllables_per_line", "stanza_shape", "metre", "syllables_per_stanza",
                                       "syllables_total")},
            "weather": u, "planets": {"written": u, "scanned": u},
        }
        rows = fp.record_rows(record, "2026-11-30")
        self.assertEqual(rows["planets"], [("domain", "planets"), ("event", None)] +
                         [(k, None) for k in fp.CARD_FIELDS["planets"][2:]])
        self.assertEqual(tuple(k for k, _ in rows["planets"]), fp.CARD_FIELDS["planets"])
        self.assertEqual(dict(rows["prosody"])["syllables"], None)
        self.assertEqual(dict(rows["prosody"])["syllables.basis"], None)
        self.assertEqual(dict(rows["prosody"])["syllables.total"], None)
        self.assertEqual(dict(rows["time"])["entered"], "2026-11-30")

    def test_card_too_long_for_the_square(self):
        with self.assertRaisesRegex(fp.Refused, "does not fit the square slide"):
            fp.card_panel([("k", "v")] * 30)

    def test_wrap_value(self):
        self.assertEqual(fp.wrap_value(""), [""])
        self.assertEqual(fp.wrap_value("[1,2]"), ["[1,2]"])
        long = "[1,2,3,4,5][6,7,8,9,10][11,12,13]"
        self.assertEqual(fp.wrap_value(long), ["[1,2,3,4,5][6,7,8,9,10]", "[11,12,13]"])

    def test_card_slide_overrides(self):
        rows = [("domain", "object")]
        s = fp.card_slide(rows, 1, background=(1, 2, 3), colour=(4, 5, 6))
        self.assertEqual(s.getpixel((0, 0)), (1, 2, 3))
        self.assertEqual(fp.card_slide(rows, 1).getpixel((0, 0)), fp.default_palette()["card"]["background"])

    def test_alt_lines_without_halves(self):
        card = {"text": [("lines", "4"), ("stanzas", "1")], "object": [("medium", "ink"), ("id", "vf-0002")]}
        lines = fp.alt_lines(card, False, None)
        self.assertEqual(len(lines), 1 + len(fp.DOMAINS))
        self.assertTrue(lines[0].startswith("Slide 1: scan of a handwritten notebook page, ink, 4 lines in 1 block."))

    def test_post_alt_line_counts_agree_with_their_nouns(self):
        for lines, stanzas, want in (("1", "1", "1 line in 1 block"), ("2", "1", "2 lines in 1 block"),
                                     ("30", "2", "30 lines in 2 blocks")):
            card = {"text": [("lines", lines), ("stanzas", stanzas)], "object": [("medium", "ink"), ("id", "vf-0002")]}
            self.assertEqual(fp.post_alt_lines(card),
                             [f"Slide 1: Scan of a handwritten page, ink, {want}. vf-0002."])

    def test_piece_pools_without_an_export(self):
        self.assertEqual(fp.piece_pools(fp.Inputs(ROOT), "diary1"), {})

    def test_unknown_module_attribute(self):
        with self.assertRaises(AttributeError):
            fp.NO_SUCH_CONSTANT  # noqa: B018
        self.assertEqual(fp.CARD_BG, fp.default_palette()["card"]["background"])


class PaletteRefusals(unittest.TestCase):
    def palette(self, mutate):
        doc = json.loads(fp.PALETTE_FILE.read_text())
        mutate(doc)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "palette.json"
            p.write_text(json.dumps(doc))
            return fp.load_palette(p)

    def test_missing_subset_and_options_not_a_list(self):
        with self.assertRaisesRegex(fp.Refused, "page_set.subset is missing"):
            self.palette(lambda d: d["page_set"].pop("subset"))
        with self.assertRaisesRegex(fp.Refused, r"card_set.options.frame is not a list"):
            self.palette(lambda d: d["card_set"].setdefault("options", {}).__setitem__("frame", {"x": 1}))

    def test_sliver_for_and_frame_spec(self):
        pal = fp.default_palette()
        with self.assertRaises(ValueError):
            fp.sliver_for(pal["card"]["subset"], 0)
        with self.assertRaises(ValueError):
            fp.frame_spec(pal, "card")
        self.assertIsNone(fp.frame_spec(pal, "page")["sliver"])


# ================================================================== the command line

class CommandLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, *argv):
        return quiet(fp.main, list(argv))

    def test_help_and_usage_errors(self):
        self.assertEqual(self.run_main("--help")[0], 0)
        self.assertEqual(self.run_main()[0], 64)
        self.assertEqual(self.run_main("page", "diary1")[0], 64)          # --date is required
        self.assertEqual(self.run_main("nope")[0], 64)

    def test_page_passes_and_fails(self):
        code, out, _ = self.run_main("page", "diary1", "--date", "2026-11-30", "--db", str(DB), "--out", str(self.d / "a"))
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[-1], str(self.d / "a"))
        # four gate lines, then the platform limits (#278)
        self.assertEqual(sum("PASS" in l for l in out.splitlines()), 4 + len(gate.LIMIT_NAMES))
        code, out, _ = self.run_main("page", "diary1", "--date", "2026-11-30", "--out", str(self.d / "b"))
        self.assertEqual(code, 2)                                          # no export: exposure fails
        self.assertIn("FAIL", out)
        code, _, err = self.run_main("page", "diary999", "--date", "2026-11-30", "--out", str(self.d / "c"))
        self.assertEqual(code, 64)
        self.assertIn("refused:", err)
        code, _, err = self.run_main("page", "diary1", "--date", "20261130", "--db", str(DB), "--out", str(self.d / "e"))
        self.assertEqual(code, 64)
        self.assertFalse((self.d / "e").exists())

    def test_queue_paths(self):
        self.assertEqual(self.run_main("queue", "--start", "2026-12-01", "--per-day", "4")[0], 64)   # 3 is a set of three (#253)
        self.assertEqual(self.run_main("queue", "--start", "2026-12-01", "--per-day", "0")[0], 64)
        out_root, js = self.d / "posts", self.d / "q.json"
        # the standing rulings: the flagged page takes its slot
        with mock.patch.object(fp.Inputs, "__init__", _short_order_init(["diary1", "diary4a"])):
            code, out, _ = self.run_main("queue", "--start", "2026-12-01", "--count", "2", "--db", str(DB),
                                         "--out-root", str(self.d / "ruled"))
        self.assertEqual(code, 0)
        self.assertIn("2026-12-01  " + fp.Inputs(ROOT).vf("diary4a") + "  diary4a", out)
        self.assertNotIn("skip  ", out)
        # with no ruling it is held, and the command says so
        with no_rulings.patch(), \
                mock.patch.object(fp.Inputs, "__init__", _short_order_init(["diary1", "diary4a"])):
            code, out, _ = self.run_main("queue", "--start", "2026-12-01", "--count", "2", "--db", str(DB),
                                         "--out-root", str(out_root), "--json", str(js))
        self.assertEqual(code, 0)
        self.assertIn("2026-12-01  vf-0001  diary1", out)
        self.assertIn("skip  " + fp.Inputs(ROOT).vf("diary4a") + "  diary4a  flagged page", out)
        self.assertEqual([s["page"] for s in json.loads(js.read_text())["slots"]], ["diary1"])
        # a later start slips the package: the old folder is retired and reported
        with mock.patch.object(fp.Inputs, "__init__", _short_order_init(["diary1"])):
            code, out, _ = self.run_main("queue", "--start", "2026-12-02", "--count", "1", "--db", str(DB),
                                         "--out-root", str(out_root))
        self.assertEqual(code, 0)
        self.assertIn("retired  ", out)
        # rebuild in place, posted and odd folders reported
        (out_root / "2026-12-02" / "vf-0001" / "POSTED").write_text("2026-12-02\n")
        odd = out_root / "2026-12-03" / "vf-0050"
        odd.mkdir(parents=True)
        (odd / "manifest.json").write_text(json.dumps({"tool": "facsimile-post/2"}))
        rj = self.d / "r.json"
        code, out, _ = self.run_main("queue", "--rebuild-queue", "--db", str(DB), "--out-root", str(out_root),
                                     "--json", str(rj))
        self.assertEqual(code, 0)
        self.assertIn("posted, untouched  diary1", out)
        self.assertIn(f"left  {odd}  manifest names no known page and date", out)
        self.assertEqual(json.loads(rj.read_text())["rebuilt"], [])
        unposted = out_root / "2026-12-04" / "vf-0002"
        fp.build(fp.Inputs(ROOT, DB), "diary2", "2026-12-04", unposted)
        code, out, _ = self.run_main("queue", "--rebuild-queue", "--db", str(DB), "--out-root", str(out_root))
        self.assertIn(f"rebuilt  2026-12-04  vf-0002  diary2  gate pass  limits pass  {unposted}", out)

    def test_posted_paths(self):
        code, out, _ = self.run_main("posted", "--out-root", str(self.d))
        self.assertEqual((code, out), (0, "nothing new to record\n"))
        self.assertEqual(self.run_main("posted", "--date", "2026-12-01")[0], 64)
        calls = []

        def record(root, out_root, page, date, order, caption_file=None, captioned=None):
            calls.append((page, date, "diary1" in order))
            if page == "nopage":
                raise ValueError("nopage is not a page in the notebook order")
            return {page: date}
        with mock.patch.object(fp, "record_posted", record):
            code, out, _ = self.run_main("posted", "--page", "diary2", "--date", "2026-12-02", "--out-root", str(self.d))
            self.assertEqual((code, out), (0, "posted  diary2  2026-12-02\n"))
            code, _, err = self.run_main("posted", "--page", "nopage", "--date", "2026-12-02", "--out-root", str(self.d))
            self.assertEqual(code, 64)
            self.assertIn("refused: nopage", err)
        self.assertEqual(calls, [("diary2", "2026-12-02", True), ("nopage", "2026-12-02", True)])

    def test_posting_log_commands(self):
        out_root = self.d / "posts"
        fp.build(fp.Inputs(ROOT, DB), "diary1", "2026-12-01", out_root / "2026-12-01" / "vf-0001")
        code, out, _ = self.run_main("check", "--out-root", str(out_root))
        self.assertEqual((code, out.splitlines()[-1]), (0, "OK"))
        # a second package in the same slot is a finding
        fp.build(fp.Inputs(ROOT, DB), "diary2", "2026-12-01", out_root / "2026-12-01" / "vf-0002")
        code, out, _ = self.run_main("check", "--out-root", str(out_root), "--per-day", "1")
        self.assertEqual(code, 2)
        self.assertTrue(out.splitlines()[-1].endswith("finding(s)"))
        self.assertEqual(self.run_main("check", "--out-root", str(out_root), "--per-day", "4")[0], 64)
        js = self.d / "report.json"
        code, out, _ = self.run_main("report", "--out-root", str(out_root), "--today", "2026-12-01", "--json", str(js))
        self.assertEqual(code, 0)
        self.assertTrue(out)
        self.assertIsInstance(json.loads(js.read_text()), dict)
        code, _, _ = self.run_main("report", "--out-root", str(out_root), "--today", "2026-12-01")
        self.assertEqual(code, 0)
        self.assertEqual(self.run_main("report", "--out-root", str(out_root), "--today", "01/12/2026")[0], 64)
        code, out, _ = self.run_main("dashboard", "--out-root", str(out_root), "--today", "2026-12-01")
        self.assertEqual((code, out.strip()), (0, str(out_root / "dashboard.html")))
        self.assertTrue((out_root / "dashboard.html").is_file())
        page = self.d / "elsewhere" / "dash.html"
        self.assertEqual(self.run_main("dashboard", "--out-root", str(out_root), "--today", "2026-12-01",
                                       "--out", str(page))[0], 0)
        self.assertTrue(page.is_file())
        code, _, err = self.run_main("dashboard", "--out-root", str(out_root), "--today", "2026-12-01",
                                     "--out", str(ROOT / "site" / "dashboard.html"))
        self.assertEqual(code, 64)
        self.assertIn("private", err)
        self.assertFalse((ROOT / "site" / "dashboard.html").exists())

    def test_run_as_a_script(self):
        with mock.patch.object(sys, "argv", ["facsimile_post.py", "--help"]):
            with self.assertRaises(SystemExit) as e:
                quiet(runpy.run_path, str(ROOT / "tools" / "facsimile_post.py"), run_name="__main__")
        self.assertEqual(e.exception.code, 0)


def _short_order_init(order):
    """Inputs.__init__ that keeps only `order` (so a command-line queue builds a few pages)."""
    real = fp.Inputs.__init__

    def init(self, root=ROOT, db_dir=None):
        real(self, root, db_dir)
        self.order = list(order)
    return init


class RecordPosted(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.out = self.root / "posts"

    def tearDown(self):
        self.tmp.cleanup()

    def doc(self):
        return json.loads((self.root / "release" / "facsimile" / "posted.json").read_text())

    def test_author_word_fingerprints_the_one_live_package(self):
        pkg = self.out / "2026-12-01" / "vf-0002"
        fp.build(fp.Inputs(ROOT, DB), "diary2", "2026-12-01", pkg)
        # no posted.json yet: it is created
        self.assertEqual(fp.record_posted(self.root, self.out, "diary2", "2026-12-01"), {"diary2": "2026-12-01"})
        doc = self.doc()
        self.assertEqual(doc["posted"], {"diary2": "2026-12-01"})
        self.assertEqual(set(doc["packages"]), {"diary2"})
        self.assertEqual(doc["packages"]["diary2"]["manifest"],
                         hashlib.sha256((pkg / "manifest.json").read_bytes()).hexdigest())

    def test_two_live_packages_get_no_fingerprint(self):
        for day in ("2026-12-01", "2026-12-02"):
            (self.out / day / "vf-0002").mkdir(parents=True)
            (self.out / day / "vf-0002" / "manifest.json").write_text(json.dumps({"tool": "facsimile-post/2", "page": "diary2", "date": day}))
        self.assertEqual(fp.record_posted(self.root, self.out, "diary2", "2026-12-02"), {"diary2": "2026-12-02"})
        self.assertEqual(self.doc()["packages"], {})

    def test_marker_whose_manifest_names_no_page_is_not_recorded(self):
        for name, manifest in (("vf-0003", {"tool": "facsimile-post/2", "date": "2026-12-01"}),
                               ("vf-0004", {"tool": "facsimile-post/2", "page": "nope"})):
            d = self.out / "2026-12-01" / name
            d.mkdir(parents=True)
            (d / "manifest.json").write_text(json.dumps(manifest))
            (d / "POSTED").write_text("2026-12-01")
        added, _, err = quiet(fp.record_posted, self.root, self.out, order=["diary1"])
        self.assertEqual(added, {})
        self.assertEqual(err.count("names no page; not recorded"), 2)
        self.assertFalse((self.root / "release" / "facsimile" / "posted.json").exists())


if __name__ == "__main__":
    unittest.main()
