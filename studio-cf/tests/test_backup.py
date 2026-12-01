"""Tests for backup.py: one dated backup file of every Studio document, and its exact restore.

The dataset is realistic: every per-document export already in the repository (reviews with
confirmations and corrections, sort decisions, release and version records) merged with synthetic
documents for the collections no export holds yet (notes, contributions and artifacts revisions,
batches, rconfig, publish, parts, composites). Run:
    python3 -m unittest discover -s studio-cf/tests -p 'test_backup.py'
"""
import contextlib
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDIO_CF = HERE.parent
REPO = STUDIO_CF.parent
sys.path.insert(0, str(STUDIO_CF))
import backup as bk  # noqa: E402
import export_db as ed  # noqa: E402
import import_export as ie  # noqa: E402
from _scratch import default_scratch  # noqa: E402

SCRATCH = default_scratch()
DATE = "2026-12-01"
PROD = bk.studio_identity()
PREVIEW = bk.studio_identity("preview")


def revision(family, rev_id, record_id, parents, body):
    return {"schemaVersion": 1, "family": family, "revisionId": rev_id, "recordId": record_id, "parents": parents, **body}


SYNTHETIC = {
    "notes": {
        "n.r1": revision("note", "n.r1", "n.1", [], {"at": "2026-11-20T14:00:00Z", "text": "synthetic note — first"}),
        "n.r2": revision("note", "n.r2", "n.1", ["n.r1"], {"at": "2026-11-21T09:30:00Z", "text": "synthetic note — revised, café \U0001f600"}),
    },
    "contributions": {
        "c.r1": revision("contribution", "c.r1", "c.1", [], {"at": "2026-11-22T10:00:00Z", "kind": "translation", "lang": "it"}),
    },
    "artifacts": {
        "a.r1": revision("artifact", "a.r1", "a.1", [], {"at": "2026-11-23T11:00:00Z", "asset": "0" * 64, "role": "preview"}),
    },
    "batches": {"b_2026-11": {"ids": ["p001", "p002"], "state": "draft", "at": "2026-11-24T00:00:00Z"}},
    "rconfig": {"main": {"perDay": 2, "order": "notebook"}},
    "publish": {"pub.1": {"piece": "p001", "at": "2026-11-25T00:00:00Z", "nested": {"a": [1, 2.5, None, True], "b": {}}}},
    "parts": {"h.part1": {"head": "r.part1"}, "r.part1": {"text": "it's \"quoted\"\nsecond\ttab \\ backslash"}},
    "composites": {"h.comp1": {"head": "r.comp1"}, "r.comp1": {"parts": ["h.part1"]}},
}


def repository_documents():
    """Every per-document export in exports/, later folders winning on a shared id (as a later export would)."""
    docs = {c: {} for c in ie.COLLECTIONS}
    for folder in sorted((REPO / "exports").iterdir()):
        if not folder.is_dir():
            continue
        found, rejects = _scan_collections_only(folder)
        assert not rejects, rejects
        for c in ie.COLLECTIONS:
            docs[c].update(found[c])
    return docs


def _scan_collections_only(folder):
    """Export folders that also keep forward/inverse SQL beside the collections."""
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        for entry in folder.iterdir():
            if entry.is_dir():
                shutil.copytree(entry, Path(tmp) / entry.name)
        return ie.scan(tmp)


def realistic():
    docs = repository_documents()
    assert len(docs["reviews"]) >= 38 and docs["decisions"] and docs["release"] and docs["versions"]
    for c, items in SYNTHETIC.items():
        docs[c].update(items)
    return docs


def write_export(root, docs):
    for c, items in docs.items():
        for doc_id, data in items.items():
            p = Path(root) / c / f"{doc_id}.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(ed.render(data).encode("utf-8"))


def tree(root):
    root = Path(root)
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = bk.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class BackupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        cls.docs = realistic()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=SCRATCH, prefix="backup-test-")
        self.tmp = Path(self._tmp.name)
        self.src = self.tmp / "export"
        write_export(self.src, self.docs)
        self.file = self.tmp / bk.file_name(DATE)
        code, out, err = run("export", "--dir", str(self.src), "--out-dir", str(self.tmp), "--date", DATE)
        self.assertEqual(code, 0, err)
        self.assertTrue(self.file.is_file(), out)

    def tearDown(self):
        self._tmp.cleanup()

    # --- export -----------------------------------------------------------------------------------------

    def test_one_dated_file_holds_every_collection(self):
        backup = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(backup["format"], "versforms-studio-backup")
        self.assertEqual(backup["date"], DATE)
        self.assertEqual(backup["identity"], PROD)
        self.assertEqual(list(backup["documents"]), list(ie.COLLECTIONS))
        for c in ie.COLLECTIONS:
            self.assertEqual(backup["documents"][c], self.docs[c], c)
            self.assertEqual(backup["counts"][c], len(self.docs[c]))
        # line verifications include both confirmations and corrections
        statuses = {d.get("status") for d in backup["documents"]["reviews"].values()}
        self.assertTrue({"ok", "corrected"} <= statuses or {"confirmed", "corrected"} <= statuses, statuses)

    def test_deterministic_same_input_same_bytes(self):
        again = self.tmp / "again.json"
        self.assertEqual(run("export", "--dir", str(self.src), "--out", str(again), "--date", DATE)[0], 0)
        self.assertEqual(again.read_bytes(), self.file.read_bytes())
        # the D1 download in any row order gives the same bytes
        rows = [{"collection": c, "id": i, "data": json.dumps(d, ensure_ascii=False)} for c in self.docs for i, d in self.docs[c].items()]
        random.Random(7).shuffle(rows)
        dump = self.tmp / "d1.json"
        dump.write_text(json.dumps([{"results": rows, "success": True}]), encoding="utf-8")
        from_d1 = self.tmp / "from-d1.json"
        code, _, err = run("export", "--from-json", str(dump), "--out", str(from_d1), "--date", DATE)
        self.assertEqual(code, 0, err)
        self.assertEqual(from_d1.read_bytes(), self.file.read_bytes())

    def test_document_key_order_is_kept(self):
        doc = next(iter(self.docs["reviews"].values()))
        backup = json.loads(self.file.read_text(encoding="utf-8"))
        first = next(iter(self.docs["reviews"]))
        self.assertEqual(list(backup["documents"]["reviews"][first]), list(doc))

    def test_export_never_overwrites(self):
        code, _, err = run("export", "--dir", str(self.src), "--out-dir", str(self.tmp), "--date", DATE)
        self.assertEqual(code, 1)
        self.assertIn("refusing to overwrite", err)

    def test_export_refuses_unreadable_documents(self):
        (self.src / "reviews" / "bad.json").write_text("{not json", encoding="utf-8")
        code, _, err = run("export", "--dir", str(self.src), "--out", str(self.tmp / "x.json"), "--date", DATE)
        self.assertEqual(code, 1)
        self.assertIn("no backup was written", err)
        self.assertFalse((self.tmp / "x.json").exists())

    def test_export_refuses_a_file_restore_could_not_read(self):
        limit = bk.MAX_BACKUP_BYTES
        bk.MAX_BACKUP_BYTES = len(self.file.read_bytes()) - 1
        try:
            code, _, err = run("export", "--dir", str(self.src), "--out", str(self.tmp / "big.json"), "--date", DATE)
        finally:
            bk.MAX_BACKUP_BYTES = limit
        self.assertEqual(code, 1)
        self.assertIn("no backup was written", err)
        self.assertFalse((self.tmp / "big.json").exists())

    def test_export_refuses_a_download_restore_would_refuse(self):
        rows = [{"collection": "notes", "id": "n.bad", "data": json.dumps({"text": "legacy"})}]
        dump = self.tmp / "bad-d1.json"
        dump.write_text(json.dumps([{"results": rows, "success": True}]), encoding="utf-8")
        code, _, err = run("export", "--from-json", str(dump), "--out", str(self.tmp / "bad.json"), "--date", DATE)
        self.assertEqual(code, 1)
        self.assertIn("notes/n.bad", err)
        self.assertIn("no backup was written", err)
        self.assertFalse((self.tmp / "bad.json").exists())

    # --- restore ----------------------------------------------------------------------------------------

    def test_round_trip_restores_exactly(self):
        restored = self.tmp / "restored"
        code, out, err = run("restore", str(self.file), "--out", str(restored))
        self.assertEqual(code, 0, err)
        self.assertIn("intact", out)
        original = {k: v for k, v in tree(self.src).items()}
        got = {k: v for k, v in tree(restored).items() if k != "README.md"}
        self.assertEqual(got, original)  # every document file, byte for byte
        # and the restored export backs up to the very same bytes
        again = self.tmp / "again.json"
        self.assertEqual(run("export", "--dir", str(restored), "--out", str(again), "--date", DATE)[0], 0)
        self.assertEqual(again.read_bytes(), self.file.read_bytes())

    def test_restore_sql_matches_the_direct_import(self):
        sql = self.tmp / "restore.sql"
        code, _, err = run("restore", str(self.file), "--sql-out", str(sql), "--now", "2026-12-01T00:00:00Z")
        self.assertEqual(code, 0, err)
        direct, rejects = ie.scan(self.src)
        self.assertEqual(rejects, [])
        direct_sql = ie.build_sql(direct, "2026-12-01T00:00:00Z")
        got = sql.read_text(encoding="ascii")
        self.assertTrue(got.startswith(direct_sql))
        tail = got[len(direct_sql):].splitlines()
        total = sum(len(v) for v in self.docs.values())
        self.assertEqual(len(tail), 2)  # one comment and the one added check
        self.assertIn(f"(SELECT count(*) FROM vf_docs) != {total}", tail[1])

    def test_restore_guard_is_small_for_any_number_of_documents(self):
        docs = {c: {} for c in ie.COLLECTIONS}
        for n in range(1000):
            docs["reviews"][("r" * 100) + f"{n:010d}"] = {"at": "t", "original": "x", "status": "ok"}
        sql = bk.restore_sql(docs, "2026-12-01T00:00:00Z")
        self.assertLess(max(len(stmt) for stmt in sql.split(";\n")), 100_000)

    def test_remote_command_names_the_checked_database(self):
        preview = self.tmp / "preview.json"
        preview.write_bytes(bk.serialize(bk.build(self.docs, PREVIEW, DATE)))
        code, out, err = run("restore", str(preview), "--env", "preview", "--sql-out", str(self.tmp / "p.sql"), "--remote")
        self.assertEqual(code, 0, err)
        self.assertIn(f"wrangler d1 execute {PREVIEW['database']} --remote --env preview", out)
        self.assertNotIn(PROD["database"], out)
        code, out, err = run("restore", str(self.file), "--sql-out", str(self.tmp / "q.sql"), "--remote")
        self.assertEqual(code, 0, err)
        self.assertIn(f"wrangler d1 execute {PROD['database']} --remote --cwd", out)

    def test_large_pretty_printed_document_still_restores(self):
        docs = {c: dict(v) for c, v in self.docs.items()}
        nested = []
        for _ in range(550):
            nested = [nested]
        docs["decisions"]["deep"] = {"at": "2026-11-30T00:00:00Z", "v": nested}
        self.assertGreater(len(ed.render(docs["decisions"]["deep"]).encode()), ie.MAX_FILE_BYTES)
        deep = self.tmp / "deep.json"
        deep.write_bytes(bk.serialize(bk.build(docs, PROD, DATE)))
        sql = self.tmp / "deep.sql"
        code, _, err = run("restore", str(deep), "--sql-out", str(sql), "--now", "2026-12-01T00:00:00Z")
        self.assertEqual(code, 0, err)
        self.assertIn("'deep'", sql.read_text(encoding="ascii"))

    def test_local_restore_takes_no_env(self):
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                bk.main(["restore", str(self.file), "--local", str(self.tmp / "d1"), "--env", "preview"])

    def test_restore_sql_refuses_a_target_holding_other_documents(self):
        """The whole restore SQL run as one transaction against SQLite (wrangler's local D1 is SQLite)."""
        import sqlite3
        sql = bk.restore_sql(bk.ordered(self.docs), "2026-12-01T00:00:00Z")

        def apply(con):
            try:
                con.executescript("BEGIN;\n" + sql + "COMMIT;\n")
                return True
            except sqlite3.IntegrityError:
                con.rollback()
                return False

        def count(con):
            return con.execute("SELECT count(*) FROM vf_docs").fetchone()[0]

        total = sum(len(v) for v in self.docs.values())
        empty = sqlite3.connect(":memory:", isolation_level=None)
        self.assertTrue(apply(empty))
        self.assertEqual(count(empty), total)
        self.assertTrue(apply(empty))  # again into its own state: exact and idempotent
        self.assertEqual(count(empty), total)

        other = sqlite3.connect(":memory:", isolation_level=None)
        other.executescript((STUDIO_CF / "schema.sql").read_text())
        other.execute("INSERT INTO vf_docs(collection,id,data,updated_at,rev) VALUES ('reviews','added-later','{}','',1)")
        self.assertFalse(apply(other))
        self.assertEqual(count(other), 1)  # refused and unchanged

    def test_cli_round_trip(self):
        restored = self.tmp / "cli-restored"
        proc = subprocess.run([sys.executable, str(STUDIO_CF / "backup.py"), "restore", str(self.file), "--out", str(restored)],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len([p for p in restored.rglob("*.json")]), sum(len(v) for v in self.docs.values()))

    def assertRefused(self, path, *phrases, env=None):
        out = self.tmp / "must-not-exist"
        argv = ["restore", str(path), "--out", str(out)] + (["--env", env] if env else [])
        code, stdout, err = run(*argv)
        self.assertEqual(code, 1, stdout)
        for phrase in phrases:
            self.assertIn(phrase, err)
        self.assertIn("Nothing was restored", err)
        self.assertFalse(out.exists())
        return err

    def test_rejects_a_file_from_a_different_identity(self):
        other = self.tmp / "other.json"
        other.write_bytes(bk.serialize(bk.build(self.docs, PREVIEW, DATE)))
        err = self.assertRefused(other, "belongs to a different identity", PREVIEW["databaseId"], PROD["databaseId"])
        self.assertNotIn("damaged", err)
        # the same file is accepted by the studio it came from
        self.assertEqual(run("restore", str(other), "--check", "--env", "preview")[0], 0)

    def test_rejects_identity_edited_to_pass(self):
        other = json.loads(bk.serialize(bk.build(self.docs, PREVIEW, DATE)))
        other["identity"] = PROD
        forged = self.tmp / "forged.json"
        forged.write_bytes(bk.serialize(other))
        self.assertRefused(forged, "is damaged", "do not match the checksum")

    def test_rejects_a_truncated_file(self):
        cut = self.tmp / "cut.json"
        data = self.file.read_bytes()
        cut.write_bytes(data[: len(data) // 2])
        self.assertRefused(cut, "is damaged", "cut short")

    def test_rejects_an_edited_document(self):
        backup = json.loads(self.file.read_text(encoding="utf-8"))
        first = next(iter(backup["documents"]["reviews"]))
        backup["documents"]["reviews"][first]["status"] = "corrected"
        backup["documents"]["reviews"][first]["text"] = "changed"
        edited = self.tmp / "edited.json"
        edited.write_bytes(bk.serialize(backup))
        self.assertRefused(edited, "is damaged", "do not match the checksum")

    def test_rejects_a_removed_document(self):
        backup = json.loads(self.file.read_text(encoding="utf-8"))
        backup["documents"]["notes"].pop("n.r2")
        edited = self.tmp / "removed.json"
        edited.write_bytes(bk.serialize(backup))
        self.assertRefused(edited, "is damaged")

    def test_rejects_flipped_bytes(self):
        data = bytearray(self.file.read_bytes())
        data[len(data) // 2] ^= 0x80
        flipped = self.tmp / "flipped.json"
        flipped.write_bytes(bytes(data))
        self.assertRefused(flipped, "is damaged")

    def test_rejects_a_document_the_studio_would_refuse(self):
        docs = {c: dict(v) for c, v in self.docs.items()}
        docs["notes"]["n.bad"] = {"schemaVersion": 1, "family": "note", "revisionId": "other"}
        bad = self.tmp / "bad.json"
        bad.write_bytes(bk.serialize(bk.build(docs, PROD, DATE)))
        self.assertRefused(bad, "is damaged", "notes/n.bad")

    def test_rejects_something_that_is_not_a_backup(self):
        notbackup = self.tmp / "notes-backup.json"
        notbackup.write_text(json.dumps({"format": "versforms-notes-backup", "version": 1}), encoding="utf-8")
        self.assertRefused(notbackup, "is not a Studio backup")

    def test_restore_never_writes_into_an_existing_directory(self):
        existing = self.tmp / "existing"
        existing.mkdir()
        code, _, err = run("restore", str(self.file), "--out", str(existing))
        self.assertEqual(code, 1)
        self.assertIn("already exists", err)
        self.assertEqual(list(existing.iterdir()), [])


def wrangler():
    return os.environ.get("WRANGLER_BIN") or (ie.DEFAULT_WRANGLER if os.path.exists(ie.DEFAULT_WRANGLER) else shutil.which("wrangler"))


@unittest.skipUnless(wrangler(), "wrangler not installed (npm install -g wrangler)")
class LocalDatabaseRoundTrip(unittest.TestCase):
    """Backup -> restore into a fresh local D1 -> backup again gives the same bytes."""

    def test_local_d1_round_trip(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH, prefix="backup-d1-") as tmp:
            tmp = Path(tmp)
            src = tmp / "export"
            write_export(src, realistic())
            first = tmp / "first.json"
            self.assertEqual(run("export", "--dir", str(src), "--out", str(first), "--date", DATE)[0], 0)
            persist = tmp / "d1"
            code, out, err = run("restore", str(first), "--local", str(persist), "--wrangler", wrangler(), "--now", "2026-12-01T00:00:00Z")
            self.assertEqual(code, 0, out + err)
            second = tmp / "second.json"
            code, out, err = run("export", "--local", str(persist), "--out", str(second), "--date", DATE)
            self.assertEqual(code, 0, out + err)
            self.assertEqual(second.read_bytes(), first.read_bytes())
            # restoring again into the same database is exact and idempotent
            code, out, err = run("restore", str(first), "--local", str(persist), "--wrangler", wrangler(), "--now", "2026-12-01T00:00:00Z")
            self.assertEqual(code, 0, out + err)
            # a database holding a document the backup lacks is refused and left unchanged
            extra = tmp / "extra"
            write_export(extra, {"reviews": {"added-later": {"at": "2026-12-01T12:00:00Z", "original": "x", "status": "ok"}}})
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ie.main([str(extra), "--local", str(persist), "--wrangler", wrangler(), "--now", "2026-12-01T00:00:00Z"]), 0)
            code, out, err = run("restore", str(first), "--local", str(persist), "--wrangler", wrangler(), "--now", "2026-12-01T00:00:00Z")
            self.assertEqual(code, 1, out)
            self.assertIn("refused the restore", err)
            third = tmp / "third.json"
            self.assertEqual(run("export", "--local", str(persist), "--out", str(third), "--date", DATE)[0], 0)
            self.assertIn('"added-later"', third.read_text(encoding="utf-8"))
            self.assertEqual(json.loads(third.read_text())["counts"]["reviews"], json.loads(first.read_text())["counts"]["reviews"] + 1)


if __name__ == "__main__":
    unittest.main()
