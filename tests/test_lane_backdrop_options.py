"""Lane backdrop colour options (journal-handwritten-web #718). Synthetic images only."""
import hashlib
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
import facsimile_post as fp  # noqa: E402
import lane_backdrop_options as lb  # noqa: E402


def synthetic(size):
    im = Image.new("RGB", size, (230, 225, 210))
    for x in range(0, size[0], 40):
        im.paste((30, 30, 30), (x, 0, x + 4, size[1]))
    return im


class LaneBackdropOptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name)
        cls.big = synthetic((3000, 4000))
        cls.small = synthetic((300, 400))
        cls.a, cls.b, cls.s = t / "a", t / "b", t / "s"
        cls.m = lb.build(cls.big, "test-page", cls.a)
        lb.build(cls.big, "test-page", cls.b)
        cls.ms = lb.build(cls.small, "test-page", cls.s)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_six_samples_none_chosen(self):
        self.assertEqual(len(self.m["samples"]), 6)
        self.assertIsNone(self.m["chosen"])
        keys = [s["key"] for s in self.m["samples"]]
        self.assertEqual(len(set(keys)), 6)
        for k in ("notebook-c", "yellow-notebook", "camera-roll", "notes", "derived-own-lane", "derived-frame"):
            self.assertIn(k, keys)

    def test_byte_determinism(self):
        for p in sorted(self.a.iterdir()):
            self.assertEqual(p.read_bytes(), (self.b / p.name).read_bytes(), p.name)

    def test_never_enlarged(self):
        for s in self.m["samples"] + self.ms["samples"]:
            self.assertLessEqual(s["drawn"][0], s["scan"][0])
            self.assertLessEqual(s["drawn"][1], s["scan"][1])
        for s in self.ms["samples"]:
            self.assertEqual(s["drawn"], s["scan"])      # a small scan is drawn at true size

    def test_manifest_valid_and_digests_exact(self):
        m = json.loads((self.a / "manifest.json").read_text())
        self.assertEqual(m, self.m)
        for name, digest in m["files"].items():
            self.assertEqual(hashlib.sha256((self.a / name).read_bytes()).hexdigest(), digest, name)
        for s in m["samples"]:
            with Image.open(self.a / s["file"]) as im:
                self.assertEqual(im.size, (fp.POST_W, fp.POST_H))
                self.assertEqual(im.getpixel((fp.POST_W - 1, fp.POST_H // 2)),
                                 tuple(s["frame"] or s["backdrop"]))

    def test_frame_mark_only_on_derived_frame(self):
        frames = {s["key"]: s["frame"] for s in self.m["samples"]}
        self.assertTrue(frames.pop("derived-frame"))
        self.assertTrue(all(v is None for v in frames.values()))

    def test_refuses_inside_repo(self):
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            rc = lb.main(["diary1", "--out", str(ROOT / "docs" / "lane-test-out")])
        self.assertEqual(rc, 64)
        self.assertFalse((ROOT / "docs" / "lane-test-out").exists())

    def test_refuses_unknown_page(self):
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            rc = lb.main(["no-such-page", "--out", str(Path(self.tmp.name) / "x")])
        self.assertEqual(rc, 64)


if __name__ == "__main__":
    unittest.main()
