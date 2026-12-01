"""9:16 story assembly: the author's own clips fill the photo and background layers (#68)."""

import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def module(name, relative):
    spec = importlib.util.spec_from_file_location(name, REPO / relative)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


kit = module("media_kit_clips", "production/kit/kit.py")
checker = module("media_check_clips", "production/tools/check_substitution.py")


def config(pid):
    path = REPO / "production/kit/config" / f"{pid}.json"
    value = json.loads(path.read_text())
    value.update(_config_name=path.name, _config_path=str(path), _no_ocr=True)
    return value


def make_clip(path: Path, seconds: float, size="320x240", colour="testsrc"):
    """A synthetic test clip (ffmpeg's built-in test pattern), never author material."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
                    "-i", f"{colour}=size={size}:rate=30:duration={seconds}",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg/ffprobe not on PATH")
class ClipDecodeTests(unittest.TestCase):
    def test_long_clip_is_cut_to_the_intended_loop_and_cover_fitted(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = make_clip(Path(tmp) / "long.mp4", 5)
            frames = kit.decode_clip(clip, 372, 462, 3.0)
            self.assertEqual(len(frames), 90)
            self.assertTrue(all(f.size == (372, 462) and f.mode == "RGB" for f in frames))

    def test_short_clip_loops_at_its_own_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = make_clip(Path(tmp) / "short.mp4", 2)
            frames = kit.decode_clip(clip, 1080, 1920, 4.5)
            self.assertEqual(len(frames), 60)
            spec = kit.clip_layer_spec(3, "background", {"background": frames},
                                       {"background": kit.clip_source("background", clip)},
                                       270, "stand-in")
            self.assertEqual(spec["loop_frames"], 60)
            self.assertEqual(spec["loop_seconds"], 2.0)
            self.assertFalse(spec["repeats_cleanly"])
            self.assertEqual(spec["intended_loop_seconds"], 4.5)

    def test_unreadable_clip_is_refused_by_name_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "notes.mov"
            bad.write_text("not a video")
            with self.assertRaises(ValueError) as ctx:
                kit.decode_clip(bad, 100, 100, 3.0)
            self.assertIn("notes.mov", str(ctx.exception))
            self.assertNotIn(tmp, str(ctx.exception))

    def test_clip_source_records_hash_and_name_not_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = make_clip(Path(tmp) / "IMG_0001.mov", 1)
            meta = kit.clip_source("photo", clip)
            self.assertEqual(meta["source"], "author-clip:photo")
            self.assertEqual(meta["file_name"], "IMG_0001.mov")
            self.assertEqual(meta["source_sha256"], kit.sha256(clip))
            self.assertNotIn(tmp, json.dumps(meta))


class StoryLayerSpecTests(unittest.TestCase):
    def test_missing_layer_keeps_its_stand_in(self):
        spec = kit.clip_layer_spec(1, "photo", {}, {}, 270, "empty slot")
        self.assertEqual(spec, {"order": 1, "name": "photo", "kind": "clip slot",
                                "intended_loop_seconds": 3.0, "supplied": False,
                                "provisional": "empty slot"})

    def test_movie_name_says_provisional_until_both_clips(self):
        self.assertEqual(kit.story_movie_name("p001", False),
                         "p001-story-assembly-provisional-1080x1920.mp4")
        self.assertEqual(kit.story_movie_name("p001", True), "p001-story-assembly-1080x1920.mp4")

    def test_unknown_layer_and_missing_file_are_refused(self):
        src = kit.SourcePackage(REPO, config("p004"))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                kit.make_story(Path(tmp) / "story", src, None, src.cfg, {"sky": Path(tmp)})
            with self.assertRaises(ValueError) as ctx:
                kit.make_story(Path(tmp) / "story", src, None, src.cfg,
                               {"photo": Path(tmp) / "absent.mov"})
            self.assertIn("absent.mov", str(ctx.exception))


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg/ffprobe not on PATH")
class FinishedStoryTests(unittest.TestCase):
    """One full render with both clips, checked end to end through the manifest."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.clip_dir = root / "clips"
        cls.clip_dir.mkdir()
        cls.photo = make_clip(cls.clip_dir / "photo.mov", 3, "480x640")
        cls.background = make_clip(cls.clip_dir / "wall.mp4", 4.5, "360x640", "smptebars")
        cls.out = root / "out"
        cls.out.mkdir()
        cls.src = kit.SourcePackage(REPO, config("p004"))
        cfg = cls.src.cfg
        cls.story = kit.make_story(cls.out / "story", cls.src, None, cfg,
                                   {"photo": cls.photo, "background": cls.background})
        cfg["_story_clips"] = cls.story["clip_sources"]
        cfg["_story_finished"] = cls.story["finished"]
        widget = kit.make_widget_kit(cls.src, cls.out, cfg)
        stills = kit.render_still_set(cls.src, cls.out, None, cfg)
        qa = kit.run_qa(cls.src, cls.out, stills, cfg)
        cls.manifest = kit.build_manifest(cls.src, cls.out, cfg, stills, {}, cls.story,
                                          widget, qa, REPO)
        cls.spec = json.loads((cls.out / "story" / "assembly-spec.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_story_is_finished_and_named_so(self):
        self.assertTrue(self.story["finished"])
        self.assertEqual(self.story["file"], "p004-story-assembly-1080x1920.mp4")
        self.assertTrue((self.out / "story" / self.story["file"]).is_file())
        self.assertEqual(self.spec["missing_clips"], [])
        self.assertTrue(self.spec["finished"])

    def test_layers_record_each_clip_and_clean_loops(self):
        layers = {l["name"]: l for l in self.spec["layers"]}
        self.assertEqual(layers["photo"]["loop_frames"], 90)
        self.assertEqual(layers["background"]["loop_frames"], 135)
        self.assertTrue(layers["photo"]["repeats_cleanly"])
        self.assertTrue(layers["background"]["repeats_cleanly"])
        self.assertEqual(layers["photo"]["clip"]["sha256"], kit.sha256(self.photo))
        self.assertEqual(layers["background"]["clip"]["file_name"], "wall.mp4")

    def test_stand_in_layers_are_replaced(self):
        names = {p.name for p in (self.out / "story" / "layers").iterdir()}
        self.assertIn("02-photo-clip-first-frame.png", names)
        self.assertIn("00-background-clip-first-frame.jpg", names)
        self.assertNotIn("02-photo-slot-empty.png", names)
        self.assertNotIn("00-background-provisional.jpg", names)

    def test_frames_show_the_clips_looping(self):
        from PIL import Image
        frames = self.out / "story" / "_frames"
        x, y, w, h = kit.STORY_PHOTO_BOX
        centre = (x + w // 2, y + h // 2)

        def pixel(i, at):
            with Image.open(frames / f"f{i:04d}.png") as im:
                return im.getpixel(at)

        # photo loops every 90 frames, background every 135 frames
        self.assertEqual(pixel(0, centre), pixel(90, centre))
        self.assertEqual(pixel(0, (8, 1900)), pixel(135, (8, 1900)))
        self.assertEqual(len(list(frames.glob("f*.png"))), 270)

    def test_manifest_declares_clips_and_verifies(self):
        inputs = {e["path"]: e for e in self.manifest["source_inputs"]}
        self.assertEqual(inputs["author-clip:photo"]["sha256"], kit.sha256(self.photo))
        self.assertEqual(inputs["author-clip:background"]["role"], "author clip (background layer)")
        self.assertFalse(any("Live Photo / video clips" in m for m in self.manifest["missing"]))
        self.assertFalse(self.manifest["clearance"]["may_publish"])
        self.assertEqual(checker.verify_export(self.out, self.manifest), [])
        text = json.dumps(self.manifest) + json.dumps(self.spec)
        self.assertNotIn(self.tmp.name, text)

    def test_tampered_clip_hash_is_caught(self):
        import copy
        bad = copy.deepcopy(self.manifest)
        for e in bad["source_inputs"]:
            if e["path"] == "author-clip:photo":
                e["sha256"] = "0" * 64
        self.assertTrue(any("undeclared source bytes" in e
                            for e in checker.verify_export(self.out, bad)))


if __name__ == "__main__":
    unittest.main()
