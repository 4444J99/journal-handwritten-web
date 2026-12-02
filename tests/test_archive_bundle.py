"""Private archive bundle rebuilt from the repository (journal-handwritten-web #8)."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import archive_bundle as ab  # noqa: E402

SPREAD_PAGES = ["diary37", "diary37a", "diary43", "diary48", "diary53a", "diary59", "diary59a", "diary60a"]


class Collect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ab.collect(ROOT)
        cls.canon = json.loads((ROOT / "source/canonical.json").read_text())
        cls.review = json.loads((ROOT / "studio/data/review.json").read_text())
        cls.by = {p["id"]: p for p in cls.data["pages"]}

    def test_every_page_in_notebook_order(self):
        self.assertEqual([p["id"] for p in self.data["pages"]], self.canon["order"]["pages"])
        self.assertEqual([p["seq"] for p in self.data["pages"]], list(range(1, len(self.canon["pages"]) + 1)))

    def test_every_line_once_with_its_recorded_text(self):
        lines = {ln["id"]: ln for ln in self.canon["lines"]}
        reviews = self.canon["reviews"]["current"]
        seen = [ln for p in self.data["pages"] for b in p["blocks"] for ln in b["lines"]]
        self.assertEqual(sorted(ln["id"] for ln in seen), sorted(lines))
        for ln in seen:
            r = reviews.get(ln["id"]) or {}
            if r.get("status") == "corrected" and isinstance(r.get("text"), str):
                self.assertEqual(ln["text"], r["text"])
                self.assertEqual(ln["reading"], "author-corrected")
                self.assertEqual(ln["transcribed"], lines[ln["id"]]["originalText"])
            else:
                self.assertEqual(ln["text"], lines[ln["id"]]["originalText"])
                self.assertEqual(ln["reading"], "author-confirmed" if r.get("status") == "confirmed" else "transcribed-unverified")

    def test_line_reading_rules(self):
        line = {"id": "x-0-0", "originalText": "as written"}
        self.assertEqual(ab.line_reading(line, {})["reading"], "transcribed-unverified")
        self.assertEqual(ab.line_reading(line, {"x-0-0": {"status": "confirmed"}})["text"], "as written")
        got = ab.line_reading(line, {"x-0-0": {"status": "corrected", "text": "as corrected"}})
        self.assertEqual((got["text"], got["transcribed"]), ("as corrected", "as written"))
        # a corrected status without text keeps the transcription rather than inventing one
        self.assertEqual(ab.line_reading(line, {"x-0-0": {"status": "corrected"}})["text"], "as written")

    def test_flagged_pages_match_review_json(self):
        flagged = {f["page"] for f in self.review["flagged"]}
        self.assertEqual({p["id"] for p in self.data["pages"] if p["flagged"]}, flagged)
        self.assertEqual(self.data["counts"]["flaggedPages"], len(flagged))
        for f in self.review["flagged"]:
            self.assertIn(f["key"], self.by[f["page"]]["flagKeys"])

    def test_text_recovered_from_the_spreads(self):
        self.assertEqual([p["id"] for p in self.data["pages"] if p["recoveredFromSpread"]], SPREAD_PAGES)
        for pid in SPREAD_PAGES:
            spread = self.by[pid]["spread"]
            self.assertTrue(spread and spread["image"]["file"].startswith("images/s/"), pid)

    def test_draft_groups(self):
        pieces = {p["id"]: p for p in self.data["pieces"]}
        self.assertEqual(set(pieces), {p["id"] for p in self.canon["pieces"]})
        multi = [p for p in self.data["pieces"] if p["draftCount"] > 1]
        self.assertEqual(self.data["counts"]["draftGroups"], len(multi))
        self.assertGreater(len(multi), 0)
        for piece in self.canon["pieces"]:
            self.assertEqual([d["version"] for d in pieces[piece["id"]]["drafts"]], piece["versionIds"])

    def test_images_match_canonical_hashes(self):
        assets = {a["path"]: a["sha256"] for a in self.canon["assets"]}
        for f in self.data["_files"]:
            if f["src"] in assets:
                self.assertEqual(assets[f["src"]], "sha256:" + f["sha256"])
        self.assertEqual(len([f for f in self.data["_files"] if f["dest"].startswith("images/p/")]), 123)


class Markdown(unittest.TestCase):
    def test_escape_keeps_lines_literal(self):
        cases = {"- dash": "\\- dash", "1. one": "1\\. one", "a*b_c": "a\\*b\\_c", "===": "\\===",
                 "plain - words": "plain - words", "1.5 miles": "1.5 miles", "[[note]]": "\\[\\[note\\]\\]"}
        for raw, want in cases.items():
            self.assertEqual(ab._md_escape(raw), want, raw)

    def test_page_rendering(self):
        page = {"id": "x1", "seq": 4, "flagged": True, "flagKeys": ["vis-x1"], "spread": None, "uncertain": ["note"],
                "blocks": [{"type": "text", "fromSpread": False, "lines": [{"text": "one"}, {"text": "two"}]},
                           {"type": "quotation", "fromSpread": True, "lines": [{"text": "three"}]}]}
        self.assertEqual(ab.page_text(page), "one\ntwo\n\nthree\n")
        md = ab.page_markdown(page)
        self.assertIn("# x1 · page 4", md)
        self.assertIn("Flagged for review: vis-x1", md)
        self.assertIn("one  \ntwo\n", md)
        self.assertIn("*[quotation; from the spread, outside the page crop]*", md)
        self.assertIn("> three", md)
        self.assertIn("- note", md)


class Build(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_build_verify_and_tamper(self):
        out = self.tmp / "bundle"
        result = ab.build(out)
        self.assertEqual(ab.verify(out), [])
        for rel in ("README.txt", "journal.json", "flagged.json", "journal.txt", "journal.md",
                    "text/diary1.txt", "markdown/diary1.md", "images/p/diary1.jpg", "images/i/diary1.jpg",
                    "images/s/diary37.jpg"):
            self.assertTrue((out / rel).is_file(), rel)
        self.assertEqual(result["counts"]["pages"], 123)
        self.assertNotIn("_files", json.loads((out / "journal.json").read_text()))
        (out / "text/diary1.txt").write_text("changed\n")
        (out / "extra.txt").write_text("x")
        (out / "markdown/diary2.md").unlink()
        problems = ab.verify(out)
        self.assertIn("changed: text/diary1.txt", problems)
        self.assertIn("not in manifest: extra.txt", problems)
        self.assertIn("missing: markdown/diary2.md", problems)

    def test_deterministic(self):
        a, b = self.tmp / "a", self.tmp / "b"
        ab.build(a, with_images=False)
        ab.build(b, with_images=False)
        self.assertEqual((a / "MANIFEST.sha256").read_text(), (b / "MANIFEST.sha256").read_text())
        self.assertFalse((a / "images").exists())
        page = json.loads((a / "journal.json").read_text())["pages"][0]
        self.assertIsNone(page["images"]["p"]["file"])
        self.assertEqual(len(page["images"]["p"]["sha256"]), 64)
        self.assertIn("omitted in this build", (a / "README.txt").read_text())

    def test_refuses_published_folders_and_foreign_directories(self):
        for rel in ("site/bundle", "studio", "release/posts/x", "playground/dist/b", ".git/b"):
            with self.assertRaises(ab.UsageError, msg=rel):
                ab.build(ROOT / rel)
        with self.assertRaises(ab.UsageError):
            ab.build(ROOT)
        foreign = self.tmp / "foreign"
        foreign.mkdir()
        (foreign / "keep.txt").write_text("x")
        with self.assertRaises(ab.UsageError):
            ab.build(foreign)
        with self.assertRaises(ab.UsageError):
            ab.build(foreign, replace=True)
        self.assertTrue((foreign / "keep.txt").is_file())

    def test_replace_an_earlier_bundle(self):
        out = self.tmp / "bundle"
        ab.build(out, with_images=False)
        with self.assertRaises(ab.UsageError):
            ab.build(out, with_images=False)
        ab.build(out, with_images=False, replace=True)
        self.assertEqual(ab.verify(out), [])

    def test_hash_mismatch_stops_the_build(self):
        root = self.tmp / "repo"
        for rel in ("source/canonical.json", "studio/data/review.json"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, root / rel)
        shutil.copytree(ROOT / "site/img/p", root / "site/img/p")
        (root / "site/img/p/diary1.jpg").write_bytes(b"not the image")
        with self.assertRaises(ab.BundleError):
            ab.collect(root)

    def test_missing_preserved_images_stop_a_build_with_images(self):
        # Review finding on #349: a checkout without the images built and verified an image-less bundle.
        root = self.tmp / "bare"
        for rel in ("source/canonical.json", "studio/data/review.json"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, root / rel)
        with self.assertRaises(ab.BundleError) as cm:
            ab.build(self.tmp / "with-images", root=root)
        self.assertIn("missing from the checkout", str(cm.exception))
        self.assertFalse((self.tmp / "with-images").exists())
        # one recorded spread missing is enough
        shutil.copytree(ROOT / "site/img/p", root / "site/img/p")
        shutil.copytree(ROOT / "site/img/i", root / "site/img/i")
        with self.assertRaises(ab.BundleError) as cm:
            ab.collect(root)
        self.assertIn("site/img/s/", str(cm.exception))
        # text and data only: the images are not requested
        ab.build(self.tmp / "text-only", root=root, with_images=False)
        self.assertEqual(ab.verify(self.tmp / "text-only"), [])

    def test_cli_exit_codes(self):
        out = self.tmp / "cli"
        self.assertEqual(ab.main(["build", "--out", str(out), "--no-images"]), 0)
        self.assertEqual(ab.main(["verify", str(out)]), 0)
        (out / "journal.txt").write_text("x")
        self.assertEqual(ab.main(["verify", str(out)]), 1)
        self.assertEqual(ab.main(["build", "--out", str(ROOT / "site" / "b")]), 64)
        self.assertEqual(ab.main(["nonsense"]), 64)


if __name__ == "__main__":
    unittest.main()
