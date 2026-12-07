"""Clean-directory archive restore drill (#695), using synthetic non-literary fixtures."""
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import archive_bundle as archive  # noqa: E402
import restore_drill as drill  # noqa: E402


class RestoreDrill(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        repo = self.tmp / "fixture-repository"
        p_bytes, i_bytes = b"synthetic full scan", b"synthetic web scan"
        for rel, body in (("site/img/p/page1.jpg", p_bytes), ("site/img/i/page1.jpg", i_bytes)):
            path = repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        canonical = {
            "pages": [{"id": "page1", "blockIds": ["block1"], "reader": {}, "uncertainty": []}],
            "blocks": [{"id": "block1", "type": "text", "lineIds": ["line1"], "studio": {}}],
            "lines": [{"id": "line1", "originalText": "synthetic placeholder"}],
            "pieces": [{"id": "piece1", "versionIds": ["version1"]}],
            "versions": [{"id": "version1", "reader": {}, "members": [{"pageId": "page1", "blockIds": ["block1"]}]}],
            "order": {"pages": ["page1"]}, "reviews": {"current": {}},
            "assets": [
                {"path": "site/img/p/page1.jpg", "sha256": "sha256:" + hashlib.sha256(p_bytes).hexdigest()},
                {"path": "site/img/i/page1.jpg", "sha256": "sha256:" + hashlib.sha256(i_bytes).hexdigest()},
            ],
        }
        review = {"items": [{"id": "piece1", "kind": "synthetic", "status": "fixture"}], "flagged": []}
        for rel, data in (("source/canonical.json", canonical), ("studio/data/review.json", review)):
            path = repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data), encoding="utf-8")
        self.bundle = self.tmp / "bundle"
        archive.build(self.bundle, root=repo)

    def rewrite_manifest(self):
        (self.bundle / "MANIFEST.sha256").write_text(archive.manifest_text(self.bundle), encoding="utf-8")

    def test_restores_fixture_and_reports_all_bytes_and_files(self):
        restored = self.tmp / "empty-restore"
        result = drill.restore(self.bundle, restored)
        self.assertEqual(result["files"], sum(1 for p in restored.rglob("*") if p.is_file()))
        self.assertEqual(result["bytes"], sum(p.stat().st_size for p in restored.rglob("*") if p.is_file()))
        self.assertEqual(drill.documented_steps((restored / "README.txt").read_text()), drill.STEPS)

    def test_corrupted_file_fails(self):
        (self.bundle / "journal.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(drill.RestoreError, "checksum mismatch"):
            drill.restore(self.bundle, self.tmp / "restore-corrupt")

    def test_missing_referenced_scan_fails_even_with_fresh_manifest(self):
        (self.bundle / "images/p/page1.jpg").unlink()
        self.rewrite_manifest()
        with self.assertRaisesRegex(drill.RestoreError, "referenced scan is missing"):
            drill.restore(self.bundle, self.tmp / "restore-missing")

    def test_stale_readme_step_fails_even_with_fresh_manifest(self):
        readme = (self.bundle / "README.txt").read_text()
        (self.bundle / "README.txt").write_text(readme.replace(drill.STEPS[1], "Use an obsolete check."))
        self.rewrite_manifest()
        with self.assertRaisesRegex(drill.RestoreError, "steps differ"):
            drill.restore(self.bundle, self.tmp / "restore-stale")

    def test_missing_or_non_directory_bundle_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nope"
            afile = Path(tmp) / "f.txt"
            afile.write_text("x")
            for bad in (missing, afile):
                self.assertEqual(drill.main(["--bundle", str(bad)]), 2)

    def test_bundle_mode_does_not_write_to_bundle(self):
        before = {p.relative_to(self.bundle): (p.stat().st_mtime_ns, p.read_bytes())
                  for p in self.bundle.rglob("*") if p.is_file()}
        self.assertEqual(drill.main(["--bundle", str(self.bundle)]), 0)
        after = {p.relative_to(self.bundle): (p.stat().st_mtime_ns, p.read_bytes())
                 for p in self.bundle.rglob("*") if p.is_file()}
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
