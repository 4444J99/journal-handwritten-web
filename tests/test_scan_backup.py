"""tools/scan_backup.py: scan inventory, backup verification and the custody record (JHW #424).

Builds a small synthetic repository in a temporary folder for the verify/record cases, and
checks the committed inventory of the real repository is current (the gate's --check).
"""
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import scan_backup as sb  # noqa: E402


def write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def make_repo(tmp: Path) -> Path:
    import hashlib
    root = tmp / "repo"
    files = {
        "site/img/p/diary1.jpg": b"page one original",
        "site/img/p/diary2.jpg": b"page two original",
        "site/img/s/diary2.jpg": b"spread two original",
        "site/img/i/diary1.jpg": b"page one mid",
        "site/img/i/diary2.jpg": b"page two mid",
        "studio/img/thumbs/diary1.jpg": b"page one thumb",
        "site/img/a/t0.jpg": b"atlas",
    }
    assets = []
    for rel, data in files.items():
        write(root / rel, data)
        role = "preserved-jpeg-master" if "/p/" in rel else "existing-display-derivative"
        page = None if "/a/" in rel else Path(rel).stem
        assets.append({"id": f"asset:{rel}", "path": rel, "bytes": len(data), "pageId": page, "role": role,
                       "sha256": "sha256:" + hashlib.sha256(data).hexdigest()})
    write(root / "source/canonical.json", json.dumps({"assets": assets}).encode())
    return root


def run(root, *argv):
    out = io.StringIO()
    rc = sb.main(list(argv), root=root, out=out)
    return rc, out.getvalue()


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = make_repo(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_inventory_lists_originals_and_derived_with_origin(self):
        rc, _ = run(self.root, "inventory")
        self.assertEqual(rc, 0)
        inv = json.loads((self.root / sb.INVENTORY).read_text())
        self.assertEqual([e["path"] for e in inv["originals"]],
                         ["site/img/p/diary1.jpg", "site/img/p/diary2.jpg", "site/img/s/diary2.jpg"])
        self.assertEqual(inv["originals"][0]["asset"], "asset:site/img/p/diary1.jpg")
        self.assertEqual(inv["originals"][0]["bytes"], len(b"page one original"))
        froms = {e["path"]: e["from"] for e in inv["derived"]}
        self.assertEqual(froms["site/img/i/diary2.jpg"], "site/img/p/diary2.jpg")
        self.assertEqual(froms["studio/img/thumbs/diary1.jpg"], "site/img/p/diary1.jpg")
        self.assertIsNone(froms["site/img/a/t0.jpg"])

    def test_check_detects_stale_inventory(self):
        run(self.root, "inventory")
        self.assertEqual(run(self.root, "inventory", "--check")[0], 0)
        write(self.root / "site/img/p/diary1.jpg", b"page one, rescanned")
        rc, out = run(self.root, "inventory", "--check")
        self.assertEqual(rc, 1)
        self.assertIn("stale", out)

    def test_check_reports_disagreement_with_canonical(self):
        write(self.root / "site/img/p/diary3.jpg", b"no asset for this one")
        rc, out = run(self.root, "inventory")
        self.assertEqual(rc, 1)
        self.assertIn("diary3.jpg: original scan has no asset", out)
        self.assertFalse((self.root / sb.INVENTORY).exists())

    def test_inventory_preserves_existing_file_when_canonical_validation_fails(self):
        self.assertEqual(run(self.root, "inventory")[0], 0)
        before = (self.root / sb.INVENTORY).read_bytes()
        copy = self.tmp / "copy"
        shutil.copytree(self.root / "site", copy / "site")
        (self.root / "site/img/s/diary2.jpg").unlink()
        (copy / "site/img/s/diary2.jpg").unlink()
        rc, out = run(self.root, "inventory")
        self.assertEqual(rc, 1)
        self.assertIn("was not updated", out)
        self.assertEqual((self.root / sb.INVENTORY).read_bytes(), before)
        self.assertEqual(run(self.root, "verify", str(copy))[0], 1)


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = make_repo(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp)
        run(self.root, "inventory")
        self.inv = json.loads((self.root / sb.INVENTORY).read_text())
        self.copy = self.tmp / "copy"
        shutil.copytree(self.root / "site", self.copy / "site")
        shutil.copytree(self.root / "studio", self.copy / "studio")

    def verify(self):
        return sb.verify(self.inv, self.copy)

    def test_clean_copy(self):
        rep = self.verify()
        self.assertTrue(rep["clean"])
        self.assertEqual(len(rep["present"]), 3)
        self.assertEqual(rep["derived_present"], 4)
        self.assertEqual(rep["extra"], [])
        rc, out = run(self.root, "verify", str(self.copy), "--label", "archive disk")
        self.assertEqual(rc, 0)
        self.assertIn("record --label 'archive disk'", out)

    def test_missing_original_fails(self):
        (self.copy / "site/img/s/diary2.jpg").unlink()
        rep = self.verify()
        self.assertFalse(rep["clean"])
        self.assertEqual(rep["missing"], ["site/img/s/diary2.jpg"])
        self.assertEqual(run(self.root, "verify", str(self.copy))[0], 1)

    def test_changed_byte_fails(self):
        p = self.copy / "site/img/p/diary1.jpg"
        data = bytearray(p.read_bytes())
        data[0] ^= 1
        p.write_bytes(bytes(data))
        rep = self.verify()
        self.assertFalse(rep["clean"])
        self.assertEqual(rep["changed"], [{"path": "site/img/p/diary1.jpg", "found_as": "site/img/p/diary1.jpg"}])
        self.assertEqual(rep["missing"], [])
        self.assertEqual(rep["extra"], [], "the changed file is reported as changed, not as extra")
        rc, out = run(self.root, "verify", str(self.copy))
        self.assertEqual(rc, 1)
        self.assertIn("changed  site/img/p/diary1.jpg", out)

    def test_renamed_identical_file_passes(self):
        (self.copy / "site/img/p/diary1.jpg").rename(self.copy / "IMG_0001 copy.jpg")
        rep = self.verify()
        self.assertTrue(rep["clean"])
        self.assertEqual(rep["renamed"], [{"path": "site/img/p/diary1.jpg", "found_as": "IMG_0001 copy.jpg"}])

    def test_flat_copy_with_other_layout_passes(self):
        flat = self.tmp / "flat"
        flat.mkdir()
        for e in self.inv["originals"]:
            shutil.copy(self.root / e["path"], flat / (e["kind"] + "-" + Path(e["path"]).name))
        rep = sb.verify(self.inv, flat)
        self.assertTrue(rep["clean"])
        self.assertEqual(len(rep["derived_missing"]), 4, "missing derived files never fail a copy")

    def test_same_name_in_other_tier_is_not_mistaken_for_original(self):
        (self.copy / "site/img/p/diary2.jpg").unlink()
        rep = self.verify()
        self.assertEqual(rep["missing"], ["site/img/p/diary2.jpg"])
        self.assertEqual(rep["changed"], [])

    def test_extra_files_reported(self):
        write(self.copy / "notes/other.txt", b"unrelated")
        rep = self.verify()
        self.assertTrue(rep["clean"])
        self.assertEqual(rep["extra"], ["notes/other.txt"])


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = make_repo(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_record_and_status(self):
        self.assertEqual(run(self.root, "record", "--label", "archive disk", "--date", "2026-11-30")[0], 0)
        self.assertEqual(run(self.root, "record", "--label", "cloud folder", "--date", "2026-11-29")[0], 0)
        self.assertEqual(run(self.root, "record", "--label", "archive disk", "--date", "2026-12-01")[0], 0)
        self.assertEqual(run(self.root, "record", "--label", "archive disk", "--date", "2026-12-01")[0], 0)
        data = json.loads((self.root / sb.BACKUPS).read_text())
        self.assertEqual(len(data["records"]), 3)
        for r in data["records"]:
            self.assertEqual(set(r), {"label", "date"})
        rc, out = run(self.root, "status")
        self.assertEqual(rc, 0)
        self.assertIn("2 distinct labelled copies verified clean", out)
        self.assertIn("2026-12-01  archive disk", out)
        self.assertIn("2026-11-29  cloud folder", out)

    def test_path_refused_as_label(self):
        for label in ("/" + "Volumes" + "/Disk/scans", "~/Backups", "D:\\scans", "backups/2026", "C:"):
            with self.subTest(label=label):
                self.assertEqual(run(self.root, "record", "--label", label, "--date", "2026-11-30")[0], 2)
        self.assertFalse((self.root / sb.BACKUPS).exists(), "nothing written after a refusal")

    def test_bad_date_refused(self):
        for date in ("2026-13-01", "yesterday", "2999-01-01"):
            with self.subTest(date=date):
                self.assertEqual(run(self.root, "record", "--label", "disk", "--date", date)[0], 2)


class RepositoryTests(unittest.TestCase):
    def test_committed_inventory_is_current(self):
        rc, out = run(ROOT, "inventory", "--check")
        self.assertEqual(rc, 0, out)

    def test_committed_backup_record_has_no_paths(self):
        data = sb.load_backups(ROOT)
        for r in data["records"]:
            self.assertEqual(set(r), {"label", "date"})
            sb.check_label(r["label"])


if __name__ == "__main__":
    unittest.main()
