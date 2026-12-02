"""What each facsimile post went up with, and where the record has moved past it (journal-handwritten-web #412).

`posted --caption-file` and the POSTED sweep keep the as-posted caption's sha256 and card fields in
posted.json; `drift` builds each posted page's card again in a temporary folder and lists the fields
that differ. The fixtures here are a temporary root that links to this repository and carries its
own copy of release/facsimile/, so set-C.json and posted.json can change without touching the real ones.
"""
import argparse
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402
import posting_log  # noqa: E402


def snapshot(*paths):
    """sha256 of every file under the given paths, keyed by path."""
    out = {}
    for base in paths:
        base = Path(base)
        files = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
        for p in files:
            out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def fixture_root(tmp: Path) -> Path:
    """A root whose entries link to this repository's, except release/facsimile/, which is a copy
    with an empty posting record."""
    root = tmp / "root"
    root.mkdir()
    for entry in ROOT.iterdir():
        if entry.name not in ("release", ".git"):
            os.symlink(entry, root / entry.name)
    (root / "release").mkdir()
    for entry in (ROOT / "release").iterdir():
        if entry.name != "facsimile":
            os.symlink(entry, root / "release" / entry.name)
    fac = root / "release" / "facsimile"
    fac.mkdir()
    for f in (ROOT / "release" / "facsimile").iterdir():
        if f.is_file():
            (fac / f.name).write_bytes(f.read_bytes())
    (fac / "posted.json").write_text(json.dumps({"_doc": "test", "posted": {}, "packages": {}}, indent=2) + "\n")
    return root


class Drift(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        cls.root = fixture_root(cls.tmp)
        cls.out = cls.tmp / "posts"
        cls.inp = fp.Inputs(cls.root)
        cls.pkg = cls.out / "2026-11-30" / cls.inp.vf("diary1")
        fp.build(cls.inp, "diary1", "2026-11-30", cls.pkg)
        (cls.pkg / "POSTED").write_text("2026-11-30\n")
        cls.set_bytes = (cls.root / "release" / "facsimile" / "set-C.json").read_bytes()
        cls.posted_bytes = (cls.root / "release" / "facsimile" / "posted.json").read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        fac = self.root / "release" / "facsimile"
        (fac / "set-C.json").write_bytes(self.set_bytes)
        (fac / "posted.json").write_bytes(self.posted_bytes)

    def record(self):
        return json.loads((self.root / "release" / "facsimile" / "posted.json").read_text())

    def set_written(self, value):
        p = self.root / "release" / "facsimile" / "set-C.json"
        doc = json.loads(p.read_text())
        doc["time"]["written"] = value
        p.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")

    def sweep(self, captioned=None):
        return fp.record_posted(self.root, self.out, order=self.inp.order, captioned=captioned)

    def test_sweep_keeps_the_marked_package_caption(self):
        got = []
        self.assertEqual(self.sweep(got), {"diary1": "2026-11-30"})
        self.assertEqual(got, ["diary1"])
        entry = self.record()["packages"]["diary1"]
        caption = (self.pkg / "caption.txt").read_bytes()
        self.assertEqual(entry["dir"], f"2026-11-30/{self.inp.vf('diary1')}")
        self.assertEqual(entry["caption"]["sha256"], hashlib.sha256(caption).hexdigest())
        self.assertEqual(entry["caption"]["date"], "2026-11-30")
        fields = entry["caption"]["fields"]
        self.assertEqual(fields, fp.caption_fields(caption.decode()))
        self.assertEqual(fields["object.id"], self.inp.vf("diary1"))
        self.assertIn("time.written", fields)
        # metadata lines only: no opening line, no tags, no `domain` rows
        self.assertFalse(any(v.startswith("#") for v in fields.values()))
        self.assertFalse(any(k.endswith(".domain") for k in fields))
        self.assertEqual(posting_log.record_problems(self.record(), self.inp.order), [])

    def test_unchanged_record_shows_no_drift(self):
        self.sweep()
        rows = fp.drift(fp.Inputs(self.root), self.root)
        self.assertEqual([(r["page"], r["status"], r["changes"]) for r in rows], [("diary1", "unchanged", [])])

    def test_a_changed_set_value_shows_exactly_that_field(self):
        self.sweep()
        was = json.loads(self.set_bytes)["time"]["written"]
        self.set_written("2015 est.")
        rows = fp.drift(fp.Inputs(self.root), self.root)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "changed")
        self.assertEqual(rows[0]["changes"], [("time.written", was, "2015 est.")])
        lines = fp.drift_lines(rows)
        self.assertIn(f"  time.written: {was} -> 2015 est.", lines)

    def test_drift_writes_nothing(self):
        self.sweep()
        self.set_written("2015 est.")
        before = snapshot(self.out, self.root / "release" / "facsimile" / "posted.json")
        fp.drift(fp.Inputs(self.root), self.root)
        args = argparse.Namespace(db=None, strict=True, json=None)
        with redirect_stdout(io.StringIO()):
            fp.drift_command(args, self.root)
        self.assertEqual(snapshot(self.out, self.root / "release" / "facsimile" / "posted.json"), before)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["2026-11-30"])

    def test_strict_exit(self):
        self.sweep()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(fp.drift_command(argparse.Namespace(db=None, strict=True, json=None), self.root), 0)
        self.assertIn("unchanged", out.getvalue())
        self.set_written("2015 est.")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(fp.drift_command(argparse.Namespace(db=None, strict=False, json=None), self.root), 0)
            self.assertEqual(fp.drift_command(argparse.Namespace(db=None, strict=True, json=None), self.root), 1)

    def test_a_page_without_a_recorded_caption_says_so(self):
        fp.record_posted(self.root, self.tmp / "no-posts", "diary2", "2026-12-01", self.inp.order)
        rows = fp.drift(fp.Inputs(self.root), self.root)
        self.assertEqual([(r["page"], r["status"]) for r in rows], [("diary2", "no-caption")])
        self.assertIn("no as-posted caption recorded", fp.drift_lines(rows)[0])

    def test_authors_word_with_a_caption_file_and_the_first_caption_is_kept(self):
        fp.record_posted(self.root, self.tmp / "no-posts", "diary2", "2026-12-01", self.inp.order)
        self.assertNotIn("diary2", self.record()["packages"])
        cap = self.tmp / "as-posted.txt"
        cap.write_text("Opening.\n\ndomain  object\nid  vf-0002\n\ndomain  time\nwritten  2014/2015 est.\n\n#a #b\n")
        got = []
        added = fp.record_posted(self.root, self.tmp / "no-posts", "diary2", "2026-12-01", self.inp.order, cap, got)
        self.assertEqual((added, got), ({}, ["diary2"]))
        entry = self.record()["packages"]["diary2"]
        self.assertEqual(entry["caption"]["fields"], {"object.id": "vf-0002", "time.written": "2014/2015 est."})
        self.assertEqual(entry["caption"]["sha256"], hashlib.sha256(cap.read_bytes()).hexdigest())
        self.assertNotIn("dir", entry)
        self.assertEqual(posting_log.record_problems(self.record(), self.inp.order), [])
        # a second caption for the same page does not replace the first
        cap.write_text("Opening.\n\ndomain  time\nwritten  2015\n")
        got = []
        fp.record_posted(self.root, self.tmp / "no-posts", "diary2", "2026-12-01", self.inp.order, cap, got)
        self.assertEqual(got, [])
        self.assertEqual(self.record()["packages"]["diary2"], entry)

    def test_a_caption_without_card_lines_is_refused(self):
        cap = self.tmp / "empty.txt"
        cap.write_text("just a line\n")
        with self.assertRaises(ValueError):
            fp.record_posted(self.root, self.out, "diary2", "2026-12-01", self.inp.order, cap)
        self.assertEqual((self.root / "release" / "facsimile" / "posted.json").read_bytes(), self.posted_bytes)

    def test_caption_file_needs_a_page(self):
        with self.assertRaises(ValueError):
            fp.record_posted(self.root, self.out, order=self.inp.order, caption_file=self.tmp / "x.txt")

    def test_malformed_caption_record_is_a_problem(self):
        doc = {"posted": {"diary1": "2026-11-30"},
               "packages": {"diary1": {"caption": {"sha256": "x", "date": "2026-11-30", "fields": {}}}}}
        self.assertIn("record: as-posted caption for diary1 is malformed",
                      posting_log.record_problems(doc, self.inp.order))
        doc["packages"]["diary1"] = {}
        self.assertIn("record: package fingerprint for diary1 is malformed",
                      posting_log.record_problems(doc, self.inp.order))

    def test_caption_only_entry_keeps_rebuild_fallback_checks_active(self):
        fp.record_posted(self.root, self.tmp / "no-posts", "diary2", "2026-12-01", self.inp.order)
        cap = self.tmp / "as-posted-2.txt"
        cap.write_text("Opening.\n\ndomain  object\nid  vf-0002\n")
        fp.record_posted(self.root, self.tmp / "no-posts", "diary2", "2026-12-01", self.inp.order, cap)
        other = self.tmp / "other-posts"
        d2 = other / "2026-12-02" / self.inp.vf("diary2")
        fp.build(self.inp, "diary2", "2026-12-02", d2)
        findings = posting_log.check(self.root, other, 2, self.inp.order)
        self.assertFalse(any("is a new package" in f for f in findings))
        self.assertTrue(any("is dated 2026-12-02, after diary2 was posted on 2026-12-01" in f for f in findings), findings)
        (d2 / "POSTED").write_text("2026-12-01\n")
        fp.build(self.inp, "diary2", "2026-12-04", other / "2026-12-04" / self.inp.vf("diary2"))
        findings2 = posting_log.check(self.root, other, 2, self.inp.order)
        self.assertTrue(any("whose posted folder is marked POSTED" in f for f in findings2), findings2)

    def test_posted_after_build_date_preserves_build_date_in_drift(self):
        out = self.tmp / "later-post"
        pkg = out / "2026-11-28" / self.inp.vf("diary1")
        fp.build(self.inp, "diary1", "2026-11-28", pkg)
        (pkg / "POSTED").write_text("2026-12-01\n")
        got = []
        added = fp.record_posted(self.root, out, order=self.inp.order, captioned=got)
        self.assertEqual(added, {"diary1": "2026-12-01"})
        self.assertEqual(got, ["diary1"])
        entry = self.record()["packages"]["diary1"]
        self.assertEqual(entry["caption"]["date"], "2026-11-28")
        rows = fp.drift(fp.Inputs(self.root), self.root)
        self.assertEqual([(r["page"], r["status"], r["changes"]) for r in rows], [("diary1", "unchanged", [])])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(fp.drift_command(argparse.Namespace(db=None, strict=True, json=None), self.root), 0)
        # Even if an existing record stored the posting date in caption.date, the card fields' own date wins.
        doc = self.record()
        doc["packages"]["diary1"]["caption"]["date"] = "2026-12-01"
        (self.root / "release" / "facsimile" / "posted.json").write_text(json.dumps(doc))
        rows2 = fp.drift(fp.Inputs(self.root), self.root)
        self.assertEqual([(r["page"], r["status"], r["changes"]) for r in rows2], [("diary1", "unchanged", [])])

    def test_altered_or_rebuilt_package_caption_is_not_recorded(self):
        out = self.tmp / "tampered"
        pkg = out / "2026-11-30" / self.inp.vf("diary1")
        fp.build(self.inp, "diary1", "2026-11-30", pkg)
        (pkg / "caption.txt").write_text(
            (pkg / "caption.txt").read_text().replace("2026-11-30", "2099-01-01")
        )
        (pkg / "POSTED").write_text("2026-11-30\n")
        got = []
        err = io.StringIO()
        with redirect_stderr(err):
            fp.record_posted(self.root, out, order=self.inp.order, captioned=got)
        self.assertEqual(got, [])
        self.assertNotIn("caption", self.record()["packages"]["diary1"])
        self.assertIn("differs from manifest.json", err.getvalue())

        # A later sweep against an already-recorded fingerprint also refuses a rebuilt package's caption.
        out2 = self.tmp / "rebuilt-later"
        pkg2 = out2 / "2026-11-30" / self.inp.vf("diary1")
        fp.build(self.inp, "diary1", "2026-11-30", pkg2)
        (pkg2 / "POSTED").write_text("2026-11-30\n")
        doc = self.record()
        doc["packages"]["diary1"] = {"dir": f"2026-11-30/{self.inp.vf('diary1')}", "manifest": "0" * 64}
        (self.root / "release" / "facsimile" / "posted.json").write_text(json.dumps(doc))
        got2 = []
        err2 = io.StringIO()
        with redirect_stderr(err2):
            fp.record_posted(self.root, out2, order=self.inp.order, captioned=got2)
        self.assertEqual(got2, [])
        self.assertNotIn("caption", self.record()["packages"]["diary1"])
        self.assertIn("disagrees with recorded fingerprint", err2.getvalue())


class RealRecord(unittest.TestCase):
    """The repository's own posted.json: page 1's as-posted caption is not invented."""

    def test_page_one_has_no_as_posted_caption(self):
        before = snapshot(ROOT / "release" / "facsimile" / "posted.json")
        rows = fp.drift(fp.Inputs(ROOT), ROOT)
        one = [r for r in rows if r["page"] == "diary1"]
        self.assertEqual(len(one), 1)
        self.assertEqual(one[0]["status"], "no-caption")
        self.assertIn("no as-posted caption recorded", fp.drift_lines(one)[0])
        self.assertEqual(snapshot(ROOT / "release" / "facsimile" / "posted.json"), before)


if __name__ == "__main__":
    unittest.main()
