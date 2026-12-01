"""The playground's Facsimile section (journal-handwritten-web #423).

Builds the playground into a temporary folder and checks that the section lists every page the
release list names (release/facsimile/posted.json, read through tools/release_list.py) and every
item of the Waiting list (studio/data/waiting.json), that each listed page has its package, and that
a missing optional input (--posts, --options) degrades to the command that makes it.
"""
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import release_list  # noqa: E402


def load_build():
    spec = importlib.util.spec_from_file_location("playground_build", ROOT / "playground" / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PlaygroundFacsimile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pg = load_build()
        cls.tmp = Path(tempfile.mkdtemp(prefix="pg-facsimile-"))
        cls.out = cls.tmp / "dist"
        cls.pg.main(["--out", str(cls.out)])
        cls.core = json.loads((cls.out / "data" / "core.json").read_text())
        cls.fx = cls.core["facsimile"]
        cls.posted_doc = json.loads((ROOT / release_list.POSTED_REL).read_text())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_every_posted_page_is_listed(self):
        named = set(self.posted_doc.get("posted", {})) | {c["page"] for c in self.posted_doc.get("changes", [])}
        self.assertTrue(named, "posted.json names no page")
        listed = {p["page"] for p in self.fx["pages"]}
        self.assertEqual(named - listed, set())
        self.assertEqual(set(self.fx["first_posted"]), set(release_list.first_posted(self.posted_doc)))
        self.assertEqual(self.fx["current"], release_list.current(self.posted_doc))
        self.assertEqual(self.fx["withdrawn"], release_list.withdrawn(self.posted_doc))
        self.assertEqual(self.fx["history"], release_list.history(self.posted_doc))

    def test_every_posted_page_has_its_package_built(self):
        for p in self.fx["pages"]:
            if p["first_posted"] is None:
                continue
            k = p["package"]
            self.assertIsNotNone(k, p["page"])
            self.assertTrue(k["slides"], p["page"])
            for s in k["slides"]:
                self.assertTrue((self.out / s).is_file(), s)
            for name in ("caption.txt", "tags.txt", "alt.txt"):
                self.assertTrue((self.out / k["dir"] / name).is_file(), name)
            self.assertEqual(k["caption"], (self.out / k["dir"] / "caption.txt").read_text(encoding="utf-8"))
            self.assertEqual(len(k["tags"]), 5)
            self.assertTrue(k["alt"])

    def test_every_waiting_item_is_listed(self):
        items = json.loads((ROOT / "studio" / "data" / "waiting.json").read_text())["items"]
        self.assertTrue(items)
        self.assertEqual([i["id"] for i in self.fx["waiting"]["items"]], [i["id"] for i in items])

    def test_notebook_rows_cover_the_notebook_order(self):
        order = json.loads((ROOT / "source" / "canonical.json").read_text())["order"]["pages"]
        self.assertEqual(len(self.fx["notebooks"]), 1)
        self.assertEqual([r["page"] for r in self.fx["notebooks"][0]["rows"]], order)

    def test_without_options_every_sheet_is_a_command(self):
        self.assertIsNone(self.fx["options"])
        names = [s["name"] for s in self.fx["sheets"]]
        self.assertEqual(names, ["media_options", "reel_audio_pairs", "sharpness_options", "palette_options", "grid_preview"])
        for s in self.fx["sheets"]:
            self.assertEqual(s["sheets"], [])
            self.assertTrue(s["command"].startswith("python3 " + s["tool"]), s["command"])

    def test_page_has_the_room(self):
        page = (self.out / "index.html").read_text()
        self.assertIn("['facsimile', 'Facsimile']", page)
        self.assertIn("function renderFacsimile", page)

    def test_given_posts_and_options_are_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            posts, options, out = tmp / "posts", tmp / "options", tmp / "out"
            pkg = posts / "2026-12-31" / "vf-0002"
            sys.path.insert(0, str(ROOT / "tools"))
            import facsimile_post
            facsimile_post.build(facsimile_post.Inputs(ROOT), "diary2", "2026-12-31", pkg)
            (options / "grid_preview").mkdir(parents=True)
            (options / "grid_preview" / "index.html").write_text("<!doctype html><title>grid</title>")
            fx = self.pg.build_facsimile(out, posts, options, today="2026-12-31")
            row = next(p for p in fx["pages"] if p["page"] == "diary2")
            self.assertEqual(row["package"]["source"], "--posts 2026-12-31/vf-0002")
            self.assertIn(row["state"], ("queued", "held"))
            self.assertTrue((out / row["package"]["dir"] / "caption.txt").is_file())
            sheets = {s["name"]: s for s in fx["sheets"]}
            self.assertEqual(sheets["grid_preview"]["sheets"], ["facsimile/options/grid_preview/index.html"])
            self.assertTrue((out / "facsimile/options/grid_preview/index.html").is_file())
            self.assertEqual(sheets["palette_options"]["sheets"], [])
            self.assertIn("tools/palette_options.py", sheets["palette_options"]["command"])

    def test_missing_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                self.pg.main(["--out", str(Path(tmp) / "o"), "--options", str(Path(tmp) / "absent")])


if __name__ == "__main__":
    unittest.main()
