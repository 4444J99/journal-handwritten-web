"""tools/studio_files.py: the republish file map must hold every path the studio requests."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import studio_files  # noqa: E402


def run_main(root=None):
    out, err = io.StringIO(), io.StringIO()
    ctx = mock.patch.object(studio_files, "ROOT", root) if root else mock.patch.object(studio_files, "ROOT", studio_files.ROOT)
    with ctx, redirect_stdout(out), redirect_stderr(err):
        studio_files.main()
    return out.getvalue(), err.getvalue()


class RealStudio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out, cls.err = run_main()
        cls.files = json.loads(cls.out)
        cls.review = json.loads((ROOT / "studio/data/review.json").read_text())

    def test_every_requested_path_is_mapped(self):
        for page in self.review["pages"]:
            wanted = [page["img"], page["thumb"]] + ([page["spread"]["img"]] if page.get("spread") else [])
            for path in wanted:
                self.assertIn(path, self.files, f"{path} requested by {page['id']} but not in the file map")

    def test_every_repo_path_exists(self):
        for published, repo in self.files.items():
            self.assertTrue((ROOT / repo).is_file(), f"{published} -> {repo} missing from the repository")

    def test_review_data_is_mapped_to_itself(self):
        self.assertEqual(self.files["data/review.json"], "studio/data/review.json")

    def test_map_holds_nothing_the_studio_does_not_request(self):
        wanted = {"data/review.json"}
        for page in self.review["pages"]:
            wanted |= {page["img"], page["thumb"]} | ({page["spread"]["img"]} if page.get("spread") else set())
        self.assertEqual(set(self.files), wanted)

    def test_no_duplicate_published_paths(self):
        pairs = json.loads(self.out, object_pairs_hook=lambda p: p)
        keys = [k for k, _ in pairs]
        self.assertEqual(len(keys), len(set(keys)))

    def test_output_is_sorted_and_stable(self):
        again, _ = run_main()
        self.assertEqual(self.out, again)
        self.assertEqual(list(self.files), sorted(self.files))

    def test_within_the_publish_limit(self):
        self.assertLessEqual(len(self.files), 255)
        self.assertIn(f"{len(self.files)} files", self.err)


class SyntheticStudio(unittest.TestCase):
    def make(self, pages):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "studio" / "data").mkdir(parents=True)
        (root / "studio" / "data" / "review.json").write_text(json.dumps({"pages": pages}))
        return root

    def test_spread_and_thumb_map_to_their_sources(self):
        root = self.make([{"img": "img/a.jpg", "thumb": "img/thumbs/a.jpg",
                           "spread": {"img": "img/spreads/a-b.jpg"}}])
        out, _ = run_main(root)
        self.assertEqual(json.loads(out), {
            "data/review.json": "studio/data/review.json",
            "img/a.jpg": "site/img/p/a.jpg",
            "img/spreads/a-b.jpg": "site/img/s/a-b.jpg",
            "img/thumbs/a.jpg": "studio/img/thumbs/a.jpg"})

    def test_a_page_missing_its_thumb_fails_loudly(self):
        root = self.make([{"img": "img/a.jpg"}])
        with self.assertRaises(KeyError):
            run_main(root)

    def test_a_page_shared_by_two_entries_is_listed_once(self):
        root = self.make([{"img": "img/a.jpg", "thumb": "img/thumbs/a.jpg"},
                          {"img": "img/a.jpg", "thumb": "img/thumbs/a.jpg"}])
        out, err = run_main(root)
        self.assertEqual(len(json.loads(out)), 3)
        self.assertIn("3 files", err)


if __name__ == "__main__":
    unittest.main()
