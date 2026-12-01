"""The hand-off batch for a posting agent (journal-handwritten-web #253, "Hand-off test")."""
import contextlib
import csv
import io
import json
import shutil
import sys
import tempfile
import unittest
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

    def test_handoff_names_the_rules(self):
        text = (self.out / "HANDOFF.md").read_text()
        for phrase in ("sets of three", "`time` is null", "exactly", "facsimile_batch.py check", "facsimile_post.py posted"):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
