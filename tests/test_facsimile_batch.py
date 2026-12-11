"""The hand-off batch for a posting agent (journal-handwritten-web #253, "Hand-off test")."""
import contextlib
import csv
import io
import json
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_batch as fb  # noqa: E402
import facsimile_post as fp  # noqa: E402

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"


def quiet(fn, *a):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fn(*a)
    return code, out.getvalue(), err.getvalue()


class Batch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.posts = Path(cls.tmp.name) / "posts"
        # a set of three a day (#253), four posts: the queue skips diary1, which is posted
        cls.queue = fp.queue(fp.Inputs(ROOT, DB), "2026-12-02", 3, 4, cls.posts)
        cls.res = fb.write(ROOT, cls.posts)
        cls.out = Path(cls.res["dir"])
        cls.doc = json.loads((cls.out / "manifest.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def copy(self, name):
        d = Path(self.tmp.name) / name
        shutil.copytree(self.out, d)
        return d

    def test_every_ready_package_in_slot_order_in_sets_of_three(self):
        slots = self.queue["slots"]
        self.assertEqual(len(slots), 4)
        posts = self.doc["posts"]
        self.assertEqual([p["page"] for p in posts], [s["page"] for s in slots])
        self.assertNotIn("diary1", [p["page"] for p in posts])
        self.assertEqual([p["n"] for p in posts], [1, 2, 3, 4])
        self.assertEqual([p["set"] for p in posts], [1, 1, 1, 2])
        self.assertEqual([p["day"] for p in posts], ["2026-12-02"] * 3 + ["2026-12-03"])
        self.assertTrue(all(p["time"] is None for p in posts))   # the times are the author's
        self.assertEqual(self.out.name, "batch-2026-12-02")
        self.assertEqual(self.res["problems"], [])

    def test_files_are_the_packages_own(self):
        for p, s in zip(self.doc["posts"], self.queue["slots"]):
            d = Path(s["dir"])
            self.assertEqual((self.out / p["image"]).read_bytes(), (d / f"{p['id']}_01.jpg").read_bytes())
            self.assertEqual(p["caption"], (d / "caption.txt").read_text())
            self.assertEqual(p["tags"], (d / "tags.txt").read_text().split())
            self.assertEqual("Slide 1: " + p["alt"], (d / "alt.txt").read_text().strip())
            self.assertEqual(p["package"], Path(s["dir"]).relative_to(self.posts).as_posix())
            with Image.open(self.out / p["image"]) as im:
                self.assertEqual(im.size, (1080, 1350))
        self.assertEqual(sorted(x.name for x in self.out.iterdir()),
                         sorted(["HANDOFF.md", "manifest.csv", "manifest.json"] + [p["image"] for p in self.doc["posts"]]))

    def test_csv_matches_json(self):
        rows = list(csv.DictReader(io.StringIO((self.out / "manifest.csv").read_text())))
        self.assertEqual(len(rows), 4)
        for r, p in zip(rows, self.doc["posts"]):
            self.assertEqual(tuple(r), fb.FIELDS)
            self.assertEqual(r["caption"], p["caption"])
            self.assertEqual(r["tags"], " ".join(p["tags"]))
            self.assertEqual(r["time"], "")

    def test_no_poem_text_in_the_batch(self):
        inp = fp.Inputs(ROOT, DB)
        body = (self.out / "manifest.json").read_text() + (self.out / "manifest.csv").read_text()
        for p in self.doc["posts"]:
            for ls in fp.page_blocks(inp, p["page"]):
                for ln in ls:
                    t = fp.line_text(inp, ln)[0]
                    if len(t.split()) > 2:
                        self.assertNotIn(t, body)

    def test_check_passes_and_cli(self):
        self.assertEqual(fb.check(self.out), [])
        code, out, _ = quiet(fb.main, ["check", str(self.out)])
        self.assertEqual((code, out.strip()), (0, "OK"))

    def test_check_finds_each_problem(self):
        d = self.copy("img")
        first = self.doc["posts"][0]["image"]
        Image.new("RGB", (1080, 1080), "white").save(d / first, "JPEG")
        out = fb.check(d)
        self.assertTrue(any("changed" in x for x in out))
        self.assertTrue(any("not 1080 x 1350" in x for x in out))

        d = self.copy("csv")
        (d / "manifest.csv").write_text("n\n1\n")
        self.assertIn("manifest.csv does not match manifest.json", fb.check(d))

        d = self.copy("fields")
        doc = json.loads((d / "manifest.json").read_text())
        doc["posts"][0]["time"] = "09:00"
        doc["posts"][1]["tags"] = doc["posts"][1]["tags"][:4]
        doc["posts"][2]["alt"] = "x" * 101
        doc["posts"][3]["caption"] = "x" * 2201
        doc["posts"][3]["set"] = 1
        (d / "manifest.json").write_text(json.dumps(doc))
        (d / "manifest.csv").write_text(fb.csv_text(doc["posts"]))
        out = fb.check(d)
        self.assertIn("post 1: time is set (09:00); times are the author's", out)
        self.assertIn("post 2: 4 tags (5 are required)", out)
        self.assertIn("post 3: alt text of 101 characters (at most 100)", out)
        self.assertIn("post 4: caption of 2201 characters (at most 2200)", out)
        self.assertIn("set 1: 4 posts (a set is at most 3)", out)
        code, _, _ = quiet(fb.main, ["check", str(d)])
        self.assertEqual(code, 2)

        d = self.copy("gone")
        (d / self.doc["posts"][0]["image"]).unlink()
        (d / "HANDOFF.md").unlink()
        out = fb.check(d)
        self.assertTrue(any("missing" in x for x in out))
        self.assertIn("HANDOFF.md missing", out)
        with tempfile.TemporaryDirectory() as e:
            self.assertTrue(fb.check(Path(e))[0].startswith("manifest.json unreadable"))

        d = self.copy("extra-tag")
        doc = json.loads((d / "manifest.json").read_text())
        doc["posts"][0]["caption"] = "#extra\n\n" + doc["posts"][0]["caption"]
        (d / "manifest.json").write_text(json.dumps(doc))
        (d / "manifest.csv").write_text(fb.csv_text(doc["posts"]))
        self.assertTrue(any("hashtags" in p for p in fb.check(d)))

    def test_posted_altered_and_failing_packages_are_left_out(self):
        posts = Path(self.tmp.name) / "posts2"
        shutil.copytree(self.posts, posts, ignore=shutil.ignore_patterns("batch-*"))
        s = self.queue["slots"]
        rel = lambda x: posts / Path(x["dir"]).relative_to(self.posts)  # noqa: E731
        (rel(s[0]) / "POSTED").write_text("2026-12-02\n")
        with open(rel(s[1]) / "caption.txt", "a") as f:
            f.write("edited\n")
        man = json.loads((rel(s[2]) / "manifest.json").read_text())
        man["limits"] = "fail"
        (rel(s[2]) / "manifest.json").write_text(json.dumps(man))
        res = fb.write(ROOT, posts)
        doc = json.loads((Path(res["dir"]) / "manifest.json").read_text())
        self.assertEqual([p["page"] for p in doc["posts"]], [s[3]["page"]])
        self.assertEqual(Path(res["dir"]).name, "batch-2026-12-03")

    def test_count_rewrite_and_refusals(self):
        out = Path(self.tmp.name) / "two"
        res = fb.write(ROOT, self.posts, out, count=2)
        self.assertEqual(res["count"], 2)
        res = fb.write(ROOT, self.posts, out, count=1)          # a batch folder is replaced
        self.assertEqual(sorted(x.name for x in out.iterdir() if x.suffix == ".jpg"),
                         [self.doc["posts"][0]["image"]])
        with self.assertRaises(fb.Refused):
            fb.write(ROOT, self.posts, out, count=0)
        other = Path(self.tmp.name) / "notabatch"
        other.mkdir()
        (other / "keep.txt").write_text("x")
        with self.assertRaisesRegex(fb.Refused, "not a batch folder"):
            fb.write(ROOT, self.posts, other)
        self.assertTrue((other / "keep.txt").exists())
        package = Path(self.queue["slots"][0]["dir"])
        keep = (package / "manifest.json").read_bytes()
        with self.assertRaisesRegex(fb.Refused, "overlaps a source package"):
            fb.write(ROOT, self.posts, package)
        self.assertEqual((package / "manifest.json").read_bytes(), keep)
        with self.assertRaisesRegex(fb.Refused, "private"):
            fb.write(ROOT, self.posts, ROOT / "site" / "batch")
        with tempfile.TemporaryDirectory() as e:
            with self.assertRaisesRegex(fb.Refused, "no package"):
                fb.write(ROOT, Path(e))
            code, _, err = quiet(fb.main, ["write", "--out-root", e])
            self.assertEqual(code, 2)
            self.assertIn("refused: no package", err)
        code, out_text, _ = quiet(fb.main, ["write", "--out-root", str(self.posts), "--out",
                                            str(Path(self.tmp.name) / "cli"), "--count", "3"])
        self.assertEqual(code, 0)
        self.assertTrue(out_text.startswith("3 post(s) in "))
        self.assertEqual(quiet(fb.main, [])[0], 64)
        self.assertEqual(quiet(fb.main, ["write", "--out-root", str(self.posts), "--out", str(ROOT / "site" / "x")])[0], 64)

    def test_count_never_lets_the_batch_folder_swallow_an_unselected_package(self):
        posts = Path(self.tmp.name) / "posts-count"
        shutil.copytree(self.posts, posts, ignore=shutil.ignore_patterns("batch-*"))
        last = Path(self.queue["slots"][-1]["dir"])
        day = posts / last.parent.name                      # a date folder holding a package --count leaves out
        unselected = day / last.name
        shutil.copy(self.out / "manifest.json", day / "manifest.json")  # it even looks like a batch folder
        keep = (unselected / "manifest.json").read_bytes()
        with self.assertRaisesRegex(fb.Refused, "overlaps a source package"):
            fb.write(ROOT, posts, day, count=1)
        self.assertEqual((unselected / "manifest.json").read_bytes(), keep)

    def test_handoff_names_the_rules(self):
        text = (self.out / "HANDOFF.md").read_text()
        for phrase in ("sets of three", "`time` is null", "exactly", "facsimile_batch.py check", "facsimile_post.py posted"):
            self.assertIn(phrase, text)


OLD_DOC = ("Facsimile posts handed off as one batch (tools/facsimile_batch.py, #253). time is null until "
           "the author sets it.")
NULL_CADENCE = {"_doc": "fixture", "schema": "versforms.cadence.v1",
                "start": None, "times": None, "per_set": None, "source": None, "stated": None}
# a fixture only: the 09:00 / 12:00 / 15:00 schedule floated in #253 is not the author's confirmed cadence
FIXTURE_CADENCE = dict(NULL_CADENCE, start="2026-12-10", times=["09:00", "12:00", "15:00"], per_set=3,
                       source="fixture", stated="2026-12-01")


class Cadence(unittest.TestCase):
    """Posting times from the author's stated cadence, and none before (#411)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name)
        cls.posts = t / "posts"
        cls.queue = fp.queue(fp.Inputs(ROOT, DB), "2026-12-02", 3, 6, cls.posts)
        cls.null = t / "null.json"
        cls.null.write_text(json.dumps(NULL_CADENCE))
        cls.fixture = t / "fixture.json"
        cls.fixture.write_text(json.dumps(FIXTURE_CADENCE))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_committed_record_is_all_null(self):
        doc = json.loads(fb.CADENCE.read_text())
        self.assertEqual(doc["schema"], "versforms.cadence.v1")
        self.assertEqual([doc[k] for k in fb.CADENCE_KEYS], [None] * 5)
        self.assertIn("author's word", doc["_doc"])
        self.assertIsNone(fb.load_cadence())
        self.assertEqual(fb.check_record(ROOT), [])

    def test_null_cadence_gives_the_current_batch_byte_for_byte(self):
        out = Path(self.tmp.name) / "null-batch"
        res = fb.write(ROOT, self.posts, out, cadence_path=self.null)
        self.assertEqual(res["problems"], [])
        self.assertEqual((out / "HANDOFF.md").read_bytes(), fb.HANDOFF.encode())
        rows = []
        for i, s in enumerate(self.queue["slots"]):
            d = Path(s["dir"])
            image = f"{i + 1:02d}_{s['id']}.jpg"
            rows.append({"n": i + 1, "set": i // 3 + 1, "day": s["day"], "time": None, "page": s["page"],
                         "id": s["id"], "image": image, "image_sha256": fb.posting_log.sha256_file(out / image),
                         "caption": (d / "caption.txt").read_text(),
                         "alt": (d / "alt.txt").read_text().strip().split(": ", 1)[-1],
                         "tags": (d / "tags.txt").read_text().split(),
                         "package": d.relative_to(self.posts).as_posix()})
        want = {"_doc": OLD_DOC, "count": 6, "set_size": 3, "posts": rows}
        self.assertEqual((out / "manifest.json").read_bytes(),
                         (json.dumps(want, indent=1, ensure_ascii=False) + "\n").encode())
        self.assertEqual((out / "manifest.csv").read_text(), fb.csv_text(rows))
        # the committed (null) record and the default path give the same bytes
        out2 = Path(self.tmp.name) / "default-batch"
        fb.write(ROOT, self.posts, out2)
        for name in ("manifest.json", "manifest.csv", "HANDOFF.md"):
            self.assertEqual((out / name).read_bytes(), (out2 / name).read_bytes(), name)

    def test_fixture_cadence_fills_day_and_time_across_two_days(self):
        out = Path(self.tmp.name) / "timed"
        res = fb.write(ROOT, self.posts, out, cadence_path=self.fixture)
        self.assertEqual(res["problems"], [])
        doc = json.loads((out / "manifest.json").read_text())
        got = [(p["n"], p["set"], p["day"], p["time"]) for p in doc["posts"]]
        self.assertEqual(got, [(1, 1, "2026-12-10", "09:00"), (2, 1, "2026-12-10", "12:00"),
                               (3, 1, "2026-12-10", "15:00"), (4, 2, "2026-12-11", "09:00"),
                               (5, 2, "2026-12-11", "12:00"), (6, 2, "2026-12-11", "15:00")])
        self.assertEqual(doc["cadence"]["source"], "fixture")
        rows = list(csv.DictReader(io.StringIO((out / "manifest.csv").read_text())))
        self.assertEqual([r["time"] for r in rows], ["09:00", "12:00", "15:00"] * 2)
        handoff = (out / "HANDOFF.md").read_text()
        self.assertIn("Cadence source: fixture (stated 2026-12-01)", handoff)
        self.assertNotIn("`time` is null", handoff)
        self.assertIn(f"--cadence {self.fixture}", handoff)
        self.assertNotIn("--cadence", fb.handoff_text(FIXTURE_CADENCE, fb.CADENCE))
        self.assertEqual(fb.check(out, self.fixture), [])
        code, text, _ = quiet(fb.main, ["check", str(out), "--cadence", str(self.fixture)])
        self.assertEqual((code, text.strip()), (0, "OK"))
        # the same batch checked against the null record: every time is an error, as before
        out_null = fb.check(out, self.null)
        self.assertEqual(sum("times are the author's" in x for x in out_null), 6)

    def test_null_time_and_wrong_slot_fail_against_complete_cadence(self):
        out = Path(self.tmp.name) / "null-against-fixture"
        fb.write(ROOT, self.posts, out, cadence_path=self.null)
        doc = json.loads((out / "manifest.json").read_text())
        doc["posts"][0]["set"] = 9
        doc["posts"][0]["day"] = "2026-12-25"
        (out / "manifest.json").write_text(json.dumps(doc))
        (out / "manifest.csv").write_text(fb.csv_text(doc["posts"]))
        problems = fb.check(out, self.fixture)
        self.assertEqual(sum("does not match the cadence" in x for x in problems), 6)
        self.assertIn("post 1: set 9, 2026-12-25 null does not match the cadence (set 1, 2026-12-10 09:00)", problems)
        code, _, _ = quiet(fb.main, ["check", str(out), "--cadence", str(self.fixture)])
        self.assertEqual(code, 2)

    def test_a_time_that_disagrees_with_the_record_fails_check(self):
        out = Path(self.tmp.name) / "timed-bad"
        fb.write(ROOT, self.posts, out, cadence_path=self.fixture)
        doc = json.loads((out / "manifest.json").read_text())
        doc["posts"][1]["time"] = "13:00"
        doc["posts"][4]["day"] = "2026-12-12"
        (out / "manifest.json").write_text(json.dumps(doc))
        (out / "manifest.csv").write_text(fb.csv_text(doc["posts"]))
        problems = fb.check(out, self.fixture)
        self.assertIn("post 2: set 1, 2026-12-10 13:00 does not match the cadence (set 1, 2026-12-10 12:00)", problems)
        self.assertIn("post 5: set 2, 2026-12-12 12:00 does not match the cadence (set 2, 2026-12-11 12:00)", problems)
        self.assertEqual(len(problems), 2)
        code, _, _ = quiet(fb.main, ["check", str(out), "--cadence", str(self.fixture)])
        self.assertEqual(code, 2)

    def test_record_shape(self):
        self.assertEqual(fb.cadence_problems(NULL_CADENCE), [])
        self.assertEqual(fb.cadence_problems(FIXTURE_CADENCE), [])
        bad = {
            "partly set": dict(NULL_CADENCE, start="2026-12-10"),
            "start is not a date": dict(FIXTURE_CADENCE, start="2026-13-01"),
            "stated is not a date": dict(FIXTURE_CADENCE, stated="Dec 1"),
            "times is not a non-empty list": dict(FIXTURE_CADENCE, times=["9:00"]),
            "not in order": dict(FIXTURE_CADENCE, times=["12:00", "09:00"]),
            "per_set is not": dict(FIXTURE_CADENCE, per_set=0),
            "source is empty": dict(FIXTURE_CADENCE, source=" "),
            "schema is not": dict(NULL_CADENCE, schema="x"),
            "unknown field": dict(NULL_CADENCE, extra=1),
        }
        for phrase, doc in bad.items():
            self.assertTrue(any(phrase in x for x in fb.cadence_problems(doc)), phrase)
        missing = dict(NULL_CADENCE)
        del missing["stated"]
        self.assertIn("missing field(s): stated", fb.cadence_problems(missing))
        path = Path(self.tmp.name) / "bad.json"
        path.write_text(json.dumps(bad["partly set"]))
        with self.assertRaises(ValueError):
            fb.load_cadence(path)
        with self.assertRaisesRegex(fb.Refused, "cadence record is malformed"):
            fb.write(ROOT, self.posts, Path(self.tmp.name) / "never", cadence_path=path)
        self.assertEqual(quiet(fb.main, ["cadence", "--cadence", str(path)])[0], 2)
        code, text, _ = quiet(fb.main, ["cadence"])
        self.assertEqual(code, 0)
        self.assertIn("cadence: null", text)
        code, text, _ = quiet(fb.main, ["cadence", "--cadence", str(self.fixture)])
        self.assertEqual(code, 0)
        self.assertIn("09:00, 12:00, 15:00", text)


class Season(unittest.TestCase):
    """A whole season folder, and a shift of its dates that leaves the package files alone (#785)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.fix = self.root / "fixtures"
        self.caption = "fixture label <kept>\n2014-01-01\n" + ("Z" * 80) + "\n"
        for name in ("fx-0001", "fx-0002", "fx-0003", "fx-0004"):
            d = self.fix / name
            d.mkdir(parents=True)
            Image.new("RGB", (4, 5), (10, 20, 30)).save(d / f"{name}_01.jpg", "JPEG")
            (d / "caption.txt").write_text(self.caption, encoding="utf-8")
            (d / "alt.txt").write_text(f"alt {name}\n", encoding="utf-8")
            (d / "tags.txt").write_text("a b c d e\n", encoding="utf-8")
        self.out = self.root / "season"

    def tearDown(self):
        self.tmp.cleanup()

    def test_season_copies_files_and_dates_two_per_day(self):
        code, text, err = quiet(fb.main, [
            "season", "--fixtures", str(self.fix), "--start", "2026-12-18",
            "--per-day", "2", "--count", "4", "--out", str(self.out)])
        self.assertEqual((code, err), (0, ""), err)
        self.assertIn("4 post(s)", text)
        days = ["2026-12-18", "2026-12-18", "2026-12-19", "2026-12-19"]
        digests = json.loads((self.out / "digests.json").read_text())
        for i, name in enumerate(("fx-0001", "fx-0002", "fx-0003", "fx-0004")):
            n = f"{i + 1:02d}"
            folder = self.out / "posts" / f"{n}-{name}"
            src = self.fix / name
            for file in (f"{name}_01.jpg", "caption.txt", "alt.txt", "tags.txt"):
                self.assertEqual((folder / file).read_bytes(), (src / file).read_bytes())
                rel = f"posts/{n}-{name}/{file}"
                self.assertEqual(digests[rel], fb.posting_log.sha256_file(folder / file))
            self.assertIn(f"| {n} | {days[i]} | {name} |", (self.out / "plan.md").read_text())
        sheet = (self.out / "sheet.html").read_text()
        self.assertEqual(sheet.count("2014-01-01"), 4)
        self.assertIn("&lt;kept&gt;", sheet)
        self.assertNotIn("http://", sheet)
        self.assertNotIn("https://", sheet)
        self.assertIn("width: min(390px, 100%)", sheet)
        self.assertIn("overflow-wrap: anywhere", sheet)
        self.assertIn("img-src 'self'", sheet)

    def test_season_after_skips_earlier_season_packages(self):
        first = self.root / "s1"
        fb.season(ROOT, first, "2026-12-18", 2, 2, fixtures=self.fix)
        code, text, err = quiet(fb.main, [
            "season", "--fixtures", str(self.fix), "--start", "2026-12-20", "--per-day", "1",
            "--count", "2", "--out", str(self.out), "--after", str(first)])
        self.assertEqual((code, err), (0, ""), err)
        plan = (self.out / "plan.md").read_text()
        self.assertIn("fx-0003", plan)
        self.assertIn("fx-0004", plan)
        self.assertNotIn("fx-0001", plan)
        self.assertNotIn("fx-0002", plan)

    def test_season_after_is_repeatable_and_refuses_when_too_few_remain(self):
        a, b = self.root / "a", self.root / "b"
        fb.season(ROOT, a, "2026-12-18", 1, 1, fixtures=self.fix)
        fb.season(ROOT, b, "2026-12-19", 1, 1, fixtures=self.fix, after=[a])
        self.assertIn("fx-0002", (b / "plan.md").read_text())
        code, _, err = quiet(fb.main, [
            "season", "--fixtures", str(self.fix), "--start", "2026-12-20", "--per-day", "1",
            "--count", "3", "--out", str(self.out), "--after", str(a), "--after", str(b)])
        self.assertEqual(code, 2)
        self.assertIn("2 package(s) ready after skipping 2 in --after; --count asked for 3", err)
        self.assertFalse(self.out.exists())

    def test_season_after_refuses_a_folder_that_is_not_a_season(self):
        code, _, err = quiet(fb.main, [
            "season", "--fixtures", str(self.fix), "--start", "2026-12-20", "--per-day", "1",
            "--count", "1", "--out", str(self.out), "--after", str(self.root / "nope")])
        self.assertEqual(code, 64)
        self.assertIn("is not a season folder", err)

    def test_shift_keeps_digests_and_caption_dates(self):
        fb.season(ROOT, self.out, "2026-12-18", 2, 4, fixtures=self.fix)
        before = (self.out / "digests.json").read_bytes()
        files = {p: p.read_bytes() for p in (self.out / "posts").rglob("*") if p.is_file()}
        code, text, err = quiet(fb.main, ["shift", str(self.out), "--start", "2026-12-25"])
        self.assertEqual((code, err), (0, ""), err)
        self.assertIn("+7 days", text)
        self.assertEqual((self.out / "digests.json").read_bytes(), before)
        for path, blob in files.items():
            self.assertEqual(path.read_bytes(), blob, path.name)
        plan = (self.out / "plan.md").read_text()
        self.assertIn("start: 2026-12-25", plan)
        self.assertIn("| 01 | 2026-12-25 | fx-0001 |", plan)
        self.assertIn("| 03 | 2026-12-26 | fx-0003 |", plan)
        self.assertNotIn("2026-12-18", plan)
        sheet = (self.out / "sheet.html").read_text()
        self.assertEqual(sheet.count("2014-01-01"), 4)
        self.assertNotIn("2026-12-18", sheet)
        self.assertIn("2026-12-25", sheet)
        digests = json.loads(before)
        for rel, digest in digests.items():
            self.assertEqual(fb.posting_log.sha256_file(self.out / rel), digest)

    def test_fixtures_refuse_a_built_package_anywhere(self):
        for mark in fb.LIVE_MARKS:
            marker = self.fix / "fx-0002" / mark
            marker.write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(fb.Refused, "live package"):
                fb.season(ROOT, self.out, "2026-12-18", 2, 4, out_root=self.fix, fixtures=self.fix)
            self.assertFalse(self.out.exists())
            marker.unlink()

    def test_shift_never_drops_a_post(self):
        fb.season(ROOT, self.out, "2026-12-18", 2, 4, fixtures=self.fix)
        plan = self.out / "plan.md"
        good = plan.read_text(encoding="utf-8")
        second = next(line for line in good.splitlines() if line.startswith("| 02 |"))
        plan.write_text(good.replace(second, second + "  "), encoding="utf-8")
        fb.shift_season(self.out, "2026-12-25")
        self.assertIn("| 02 | 2026-12-25 | fx-0002 |", plan.read_text(encoding="utf-8"))
        good = plan.read_text(encoding="utf-8")
        second = next(line for line in good.splitlines() if line.startswith("| 02 |"))
        for broken in (good.replace(second, second.replace(" | ", "  |  ")), good.replace(second + "\n", "")):
            plan.write_text(broken, encoding="utf-8")
            sheet = (self.out / "sheet.html").read_bytes()
            with self.assertRaises(fb.Refused):
                fb.shift_season(self.out, "2027-01-01")
            self.assertEqual(plan.read_text(encoding="utf-8"), broken)
            self.assertEqual((self.out / "sheet.html").read_bytes(), sheet)

    def test_sheet_encodes_an_image_name(self):
        folder = self.fix / "fx-0001"
        (folder / "fx-0001_01.jpg").rename(folder / "card#1.jpg")
        fb.season(ROOT, self.out, "2026-12-18", 2, 4, fixtures=self.fix)
        self.assertIn('src="posts/01-fx-0001/card%231.jpg"', (self.out / "sheet.html").read_text(encoding="utf-8"))

    def test_shift_restores_the_plan_when_the_sheet_cannot_be_replaced(self):
        fb.season(ROOT, self.out, "2026-12-18", 2, 4, fixtures=self.fix)
        before = {name: (self.out / name).read_bytes() for name in ("plan.md", "sheet.html")}
        real = fb.os.replace

        def fail_on_sheet(src, dst):
            if Path(dst).name == "sheet.html":
                raise PermissionError("denied")
            real(src, dst)

        with mock.patch.object(fb.os, "replace", fail_on_sheet):
            with self.assertRaisesRegex(fb.Refused, "not moved"):
                fb.shift_season(self.out, "2026-12-25")
        for name, blob in before.items():
            self.assertEqual((self.out / name).read_bytes(), blob)
        self.assertEqual(list(self.out.glob("*.new")), [])

    def test_season_check_passes_a_fresh_season_and_writes_nothing(self):
        fb.season(ROOT, self.out, "2026-12-18", 2, 4, fixtures=self.fix)
        before = {p: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        code, text, err = quiet(fb.main, ["season-check", str(self.out)])
        self.assertEqual((code, text, err), (0, "", ""))
        self.assertEqual({p: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}, before)
        fb.shift_season(self.out, "2026-12-25")
        self.assertEqual(quiet(fb.main, ["season-check", str(self.out)])[0], 0)

    def test_season_check_names_each_problem_without_package_text(self):
        fb.season(ROOT, self.out, "2026-12-18", 2, 4, fixtures=self.fix)
        (self.out / "posts" / "01-fx-0001" / "caption.txt").write_text("SECRETWORDS\n", encoding="utf-8")
        (self.out / "posts" / "02-fx-0002" / "alt.txt").unlink()
        plan = self.out / "plan.md"
        text = plan.read_text(encoding="utf-8")
        line3 = next(x for x in text.splitlines() if x.startswith("| 03 |"))
        line4 = next(x for x in text.splitlines() if x.startswith("| 04 |"))
        plan.write_text(text.replace(line3, line3.replace("2026-12-19", "2026-12-20")).replace(line4 + "\n", line3 + "\n"),
                        encoding="utf-8")
        code, out, err = quiet(fb.main, ["season-check", str(self.out)])
        self.assertEqual((code, err), (2, ""))
        self.assertNotIn("SECRETWORDS", out)
        for want in ("posts/01-fx-0001/caption.txt: does not match its digest",
                     "posts/02-fx-0002/alt.txt: missing",
                     "posts/04-fx-0004 is not listed",
                     "is dated 2026-12-20, expected 2026-12-19",
                     "sheet.html: cannot be re-rendered"):
            self.assertIn(want, out)
        self.assertTrue(all(len(x.splitlines()) == 1 for x in out.splitlines()))

    def test_season_check_catches_an_edited_sheet_and_a_stray_folder(self):
        fb.season(ROOT, self.out, "2026-12-18", 2, 4, fixtures=self.fix)
        sheet = self.out / "sheet.html"
        sheet.write_text(sheet.read_text(encoding="utf-8").replace("2026-12-18", "2026-12-17"), encoding="utf-8")
        (self.out / "posts" / "99-stray").mkdir()
        code, out, _ = quiet(fb.main, ["season-check", str(self.out)])
        self.assertEqual(code, 2)
        self.assertIn("sheet.html: differs from a fresh render", out)
        self.assertIn("posts/99-stray: folder is not in plan.md", out)

    def test_season_check_needs_a_digest_for_every_file_and_a_real_start(self):
        fb.season(ROOT, self.out, "2026-12-18", 2, 4, fixtures=self.fix)
        digests = self.out / "digests.json"
        doc = json.loads(digests.read_text())
        del doc["posts/01-fx-0001/tags.txt"]
        digests.write_text(json.dumps(doc), encoding="utf-8")
        (self.out / "posts" / "01-fx-0001" / "tags.txt").unlink()
        code, out, _ = quiet(fb.main, ["season-check", str(self.out)])
        self.assertEqual(code, 2)
        self.assertIn("posts/01-fx-0001/tags.txt: has no digest", out)
        shutil.rmtree(self.out)
        fb.season(ROOT, self.out, "2026-12-18", 2, 4, fixtures=self.fix)
        plan = self.out / "plan.md"
        text = plan.read_text(encoding="utf-8").replace("2026-12-18", "2026-13-18")
        plan.write_text(text, encoding="utf-8")
        code, out, err = quiet(fb.main, ["season-check", str(self.out)])
        self.assertEqual((code, err), (2, ""))
        self.assertIn("not a calendar date", out)

    def test_season_check_extra_file_unreadable_file_and_bad_plan_bytes(self):
        fb.season(ROOT, self.out, "2026-12-18", 2, 4, fixtures=self.fix)
        (self.out / "posts" / "01-fx-0001" / "notes.txt").write_text("x", encoding="utf-8")
        real = fb.posting_log.sha256_file

        def deny(path):
            if Path(path).name == "alt.txt":
                raise PermissionError("denied")
            return real(path)

        with mock.patch.object(fb.posting_log, "sha256_file", deny):
            code, out, _ = quiet(fb.main, ["season-check", str(self.out)])
        self.assertEqual(code, 2)
        self.assertIn("posts/01-fx-0001/notes.txt: has no digest", out)
        self.assertIn("posts/01-fx-0001/alt.txt: cannot be read", out)
        (self.out / "plan.md").write_bytes(b"\xff\xfe")
        code, out, err = quiet(fb.main, ["season-check", str(self.out)])
        self.assertEqual((code, err), (2, ""))
        self.assertIn("plan.md: cannot be read", out)

    def test_season_check_refuses_a_folder_that_is_not_a_season(self):
        self.out.mkdir()
        code, _, err = quiet(fb.main, ["season-check", str(self.out)])
        self.assertEqual(code, 64)
        self.assertIn("not a season folder", err)

    def test_refusals(self):
        with self.assertRaisesRegex(fb.Refused, "inside the repository"):
            fb.write_season(fb.fixture_packages(self.fix), ROOT / "not-a-season", "2026-12-18", 2, ROOT)
        self.assertFalse((ROOT / "not-a-season").exists())
        with self.assertRaisesRegex(fb.Refused, "site/"):
            fb.write_season(fb.fixture_packages(self.fix)[:1], ROOT / "site" / "not-a-season", "2026-12-18", 1, ROOT)
        code, _, err = quiet(fb.main, [
            "season", "--fixtures", str(self.fix), "--start", "2026-12-18",
            "--per-day", "2", "--count", "5", "--out", str(self.out)])
        self.assertEqual(code, 2)
        self.assertIn("4 package(s) ready", err)
        self.assertFalse(self.out.exists())
        self.assertEqual(quiet(fb.main, ["season", "--start", "yesterday", "--per-day", "2", "--count", "1",
                                         "--out", str(self.out), "--fixtures", str(self.fix)])[0], 64)


if __name__ == "__main__":
    unittest.main()
