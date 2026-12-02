"""edition_readiness: every Edition gate per piece, from fixture Studio exports (no poem text committed).

Fixture exports are written into a temporary folder at test time. Review documents need the line as it
reads in site/data/j.json (`original`), so they are made from j.json in memory and never stored in git.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import edition_readiness as er  # noqa: E402
import post_poem as pp  # noqa: E402


def write_doc(base, export, coll, doc_id, doc):
    folder = Path(base) / export / coll
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{doc_id}.json").write_text(json.dumps(doc), encoding="utf-8")


class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = pp.Source(ROOT)
        cls.ids = set(cls.src.pieces)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def line(self, lid):
        pg, b, li = lid.rsplit("-", 2)
        return self.src.jpages[pg]["B"][int(b)]["L"][int(li)]

    def confirm(self, export, pid, n=None, status="confirmed"):
        ids = self.src.item_line_ids(pid)
        for lid in ids[: len(ids) if n is None else n]:
            doc = {"status": status, "original": self.line(lid)}
            if status == "corrected":
                doc["text"] = "x"
            write_doc(self.base, export, "reviews", lid, doc)

    def rows(self, **kw):
        db, origin = er.load_layered(self.base, self.ids)
        return {r["piece"]: r for r in er.build_rows(self.src, db, kw.get("pieces"))}, origin


class Exports(Fixture):
    def test_export_order_by_date_and_collection_folders_only(self):
        write_doc(self.base, "studio-db-2026-11-20", "release", "p001", {"pool": "series"})
        write_doc(self.base, "studio-db-2026-11-05", "reviews", "diary1-0-0", {"status": "confirmed"})
        write_doc(self.base, "undated", "decisions", "x", {"choice": "y"})
        (self.base / "notes-only-2026-12-30" / "other").mkdir(parents=True)
        names = [p.name for p in er.export_dirs(self.base)]
        self.assertEqual(names, ["undated", "studio-db-2026-11-05", "studio-db-2026-11-20"])

    def test_each_collection_from_the_newest_export_holding_it(self):
        self.confirm("studio-db-2026-11-05", "p001")
        write_doc(self.base, "studio-db-2026-11-05", "release", "p001", {"pool": "reserve"})
        write_doc(self.base, "studio-db-2026-11-15", "release", "p001", {"pool": "series"})
        rows, origin = self.rows(pieces=["p001"])
        self.assertEqual(origin["release"], "studio-db-2026-11-15")
        self.assertEqual(origin["reviews"], "studio-db-2026-11-05")
        self.assertIsNone(origin["batches"])
        self.assertEqual(rows["p001"]["pool"], "series")
        self.assertEqual(rows["p001"]["verified"], rows["p001"]["total"])

    def readme(self, export, counts, full):
        folder = self.base / export
        folder.mkdir(parents=True, exist_ok=True)
        rows = "\n".join(f"| {c} | {counts.get(c, 0)} |" for c in pp.COLLECTIONS)
        mark = er.FULL_EXPORT_MARK + "\n" if full else ""
        (folder / "README.md").write_text(
            f"# Review studio database export\n\n| Collection | Documents |\n|---|---|\n{rows}\n\n{mark}", encoding="utf-8")

    def test_partial_export_zero_rows_do_not_hide_older_collections(self):
        # the committed delta snapshot's README lists `| reviews | 0 |` but carries no full-export mark
        self.confirm("studio-db-2026-11-05", "p001")
        write_doc(self.base, "studio-db-delta-2026-11-14", "release", "p001", {"pool": "series"})
        self.readme("studio-db-delta-2026-11-14", {"release": 1}, full=False)
        rows, origin = self.rows(pieces=["p001"])
        self.assertEqual(origin["reviews"], "studio-db-2026-11-05")
        self.assertEqual(rows["p001"]["verified"], rows["p001"]["total"])

    def test_full_export_zero_rows_are_empty_collections(self):
        write_doc(self.base, "studio-db-2026-11-05", "decisions", "gruw-policy", {"choice": "skip"})
        self.confirm("studio-db-2026-11-05", "p001")
        write_doc(self.base, "studio-db-2026-11-20", "release", "p001", {"pool": "series"})
        self.readme("studio-db-2026-11-20", {"release": 1}, full=True)
        rows, origin = self.rows(pieces=["p001"])
        self.assertEqual(origin["decisions"], "studio-db-2026-11-20")
        self.assertEqual(origin["reviews"], "studio-db-2026-11-20")
        r = rows["p001"]
        self.assertFalse(r["batch_ok"])  # the policy skip is gone in the newer full export
        self.assertEqual(r["verified"], 0)

    def test_exporter_writes_the_full_export_mark(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("export_db", ROOT / "studio-cf" / "export_db.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.FULL_EXPORT_MARK, er.FULL_EXPORT_MARK)
        docs = {c: {} for c in mod.COLLECTIONS}
        docs["release"] = {"p001": {"pool": "series"}}
        out = self.base / "studio-db-2026-11-30"
        mod.write_export(docs, out, "2026-11-30")
        self.assertTrue(er.declared_empty(out, "reviews"))
        self.assertFalse(er.declared_empty(out, "release"))

    def test_committed_exports_keep_older_reviews(self):
        db, origin = er.load_layered(ROOT / "exports", self.ids)
        self.assertEqual(origin["reviews"], "studio-db-2026-11-05")
        self.assertEqual(len(db["reviews"]), 38)

    def test_db_reads_one_export_only(self):
        self.confirm("studio-db-2026-11-05", "p001")
        write_doc(self.base, "studio-db-2026-11-15", "release", "p001", {"pool": "series"})
        db, origin = er.load_single(self.base / "studio-db-2026-11-15", self.ids)
        self.assertEqual(db["reviews"], {})
        self.assertEqual(origin["reviews"], None)
        self.assertEqual(origin["release"], "studio-db-2026-11-15")

    def test_no_export_is_a_stop(self):
        with self.assertRaises(pp.Stop):
            er.load_layered(self.base, self.ids)

    def test_misnamed_release_document_is_a_stop(self):
        write_doc(self.base, "studio-db-2026-11-15", "release", "P001", {"pool": "series"})
        with self.assertRaises(pp.Stop):
            er.load_layered(self.base, self.ids)


class Gates(Fixture):
    def test_every_piece_once(self):
        write_doc(self.base, "e-2026-11-15", "release", "p001", {"pool": "series"})
        rows, _ = self.rows()
        self.assertEqual(sorted(rows), sorted(self.ids))
        self.assertEqual(len(rows), len(self.src.j["pieces"]))

    def test_all_gates_clear(self):
        e = "e-2026-11-15"
        write_doc(self.base, e, "release", "p001", {"pool": "series"})
        self.confirm(e, "p001")
        write_doc(self.base, e, "batches", "b1", {"items": ["p001"], "status": "filed"})
        r = self.rows(pieces=["p001"])[0]["p001"]
        self.assertTrue(r["pool_ok"] and r["batch_ok"])
        self.assertEqual((r["verified"], r["stale"], r["blockers"]), (r["total"], 0, 0))
        self.assertEqual(r["next"], "run python3 tools/post_poem.py p001 --db EXPORT_DIR --dry-run")

    def test_corrected_counts_as_verified(self):
        e = "e-2026-11-15"
        write_doc(self.base, e, "release", "p001", {"pool": "series"})
        self.confirm(e, "p001", status="corrected")
        r = self.rows(pieces=["p001"])[0]["p001"]
        self.assertEqual(r["verified"], r["total"])

    def test_partial_verification_counts_and_action(self):
        e = "e-2026-11-15"
        write_doc(self.base, e, "release", "p001", {"pool": "series"})
        self.confirm(e, "p001", n=5)
        r = self.rows(pieces=["p001"])[0]["p001"]
        self.assertEqual(r["verified"], 5)
        self.assertEqual(r["next"], f"author: verify {r['total'] - 5} line(s) in the Studio Verify tab")

    def test_stale_review_is_counted_and_comes_first(self):
        e = "e-2026-11-15"
        write_doc(self.base, e, "release", "p001", {"pool": "series"})
        self.confirm(e, "p001")
        lid = self.src.item_line_ids("p001")[0]
        write_doc(self.base, e, "reviews", lid, {"status": "confirmed", "original": "not the line"})
        r = self.rows(pieces=["p001"])[0]["p001"]
        self.assertEqual(r["stale"], 1)
        self.assertIn("review again 1 line(s)", r["next"])

    def ready_p001(self, e="e-2026-11-15"):
        write_doc(self.base, e, "release", "p001", {"pool": "series"})
        write_doc(self.base, e, "decisions", "gruw-policy", {"choice": "skip"})
        self.confirm(e, "p001")

    def test_stale_review_on_unpublished_version_is_not_counted(self):
        # p001's top is diary1; a stale review on diary62a (not published) is not a stop ...
        e = "e-2026-11-15"
        self.ready_p001(e)
        write_doc(self.base, e, "reviews", "diary62a-0-0", {"status": "confirmed", "original": "not the line"})
        self.assertEqual(self.rows(pieces=["p001"])[0]["p001"]["stale"], 0)
        # ... unless release/public.json lists p001 under all_versions: then the whole stack publishes
        saved = self.src.all_versions
        self.src.all_versions = ["p001"]
        try:
            r = self.rows(pieces=["p001"])[0]["p001"]
        finally:
            self.src.all_versions = saved
        self.assertEqual(r["stale"], 1)
        self.assertIn("review again 1 line(s)", r["next"])

    @contextlib.contextmanager
    def cut_up_version(self, pid, vi, source_piece):
        import cut_up
        versions = self.src.pieces[pid]["V"]
        original = versions[vi]
        v = dict(original, method="cut-up")
        n = len(cut_up.flatten_lines(v, self.src.jpages))
        source_line = self.src.item_line_ids(source_piece)[0]
        v["src"] = [{"piece": source_piece, "line": source_line}] + [None] * (n - 1)
        versions[vi] = v
        try:
            yield
        finally:
            versions[vi] = original

    def test_withheld_cut_up_source_is_a_blocker(self):
        e = "e-2026-11-15"
        self.ready_p001(e)
        write_doc(self.base, e, "release", "p003", {"pool": "reserve"})
        top = self.src.pieces["p001"]["top"]
        with self.cut_up_version("p001", top, "p003"):
            r = self.rows(pieces=["p001"])[0]["p001"]
        self.assertFalse(r["cut_ok"])
        self.assertIn("p003", r["cut_detail"])
        self.assertEqual(er.blockers(r), 1)
        self.assertTrue(r["next"].startswith("resolve the cut-up source gate: "))
        # a Series source passes
        write_doc(self.base, e, "release", "p003", {"pool": "series"})
        with self.cut_up_version("p001", top, "p003"):
            r = self.rows(pieces=["p001"])[0]["p001"]
        self.assertTrue(r["cut_ok"])
        self.assertEqual(er.blockers(r), 0)

    def test_one_selection_stop_is_one_blocker(self):
        # two final decisions naming different versions: select_versions stops once
        e = "e-2026-11-15"
        self.ready_p001(e)
        write_doc(self.base, e, "decisions", "a-final", {"choice": "diary1-0"})
        write_doc(self.base, e, "decisions", "b-final", {"choice": "diary62a-0"})
        r = self.rows(pieces=["p001"])[0]["p001"]
        self.assertIn("more than one version", r["scan_error"])
        self.assertTrue(r["cut_ok"])
        self.assertEqual(er.blockers(r), 1)
        self.assertTrue(r["next"].startswith("resolve the shared-scan check: "))

    def test_unsorted_reserve_and_unknown_pools(self):
        e = "e-2026-11-15"
        write_doc(self.base, e, "release", "p003", {"pool": "reserve"})
        write_doc(self.base, e, "release", "p004", {"pool": "Series"})
        rows, _ = self.rows()
        self.assertEqual(rows["p005"]["pool"], "unsorted")
        self.assertEqual(rows["p005"]["next"], "author: sort into Series in the Studio Release tab")
        self.assertEqual(rows["p003"]["pool"], "reserve")
        self.assertTrue(rows["p003"]["next"].startswith("none: withheld in Reserve"))
        self.assertEqual(rows["p004"]["pool"], "unknown")
        self.assertIn("not one the studio writes", rows["p004"]["next"])

    def test_batch_states(self):
        e = "e-2026-11-15"
        write_doc(self.base, e, "release", "p001", {"pool": "series"})
        self.confirm(e, "p001")
        write_doc(self.base, e, "batches", "b1", {"items": ["p001"], "status": "draft"})
        r = self.rows(pieces=["p001"])[0]["p001"]
        self.assertFalse(r["batch_ok"])
        self.assertIn("'draft'", r["batch"])
        self.assertIn("copyright batch", r["next"])
        write_doc(self.base, e, "batches", "b2", {"items": ["p001"], "status": "registered"})
        self.assertTrue(self.rows(pieces=["p001"])[0]["p001"]["batch_ok"])

    def test_policy_skip_passes_batch_gate(self):
        e = "e-2026-11-15"
        write_doc(self.base, e, "release", "p001", {"pool": "series"})
        write_doc(self.base, e, "decisions", "gruw-policy", {"choice": "skip"})
        r = self.rows(pieces=["p001"])[0]["p001"]
        self.assertTrue(r["batch_ok"])
        self.assertEqual(er.batch_label(r), "yes: policy skip")

    def test_shared_scan_findings(self):
        # p126 sits on diary62a with p001; p002 shares diary2 with the non-poem item x-diary2
        e = "e-2026-11-15"
        write_doc(self.base, e, "release", "p126", {"pool": "series"})
        write_doc(self.base, e, "release", "p002", {"pool": "series"})
        for pid in ("p126", "p002"):
            self.confirm(e, pid)
        write_doc(self.base, e, "batches", "b1", {"items": ["p126", "p002"], "status": "filed"})
        rows, _ = self.rows(pieces=["p126", "p002"])
        self.assertEqual(rows["p126"]["scan_stop"], ["p001"])
        self.assertIn("p001", rows["p126"]["next"])
        self.assertEqual(rows["p002"]["scan_accept"], ["x-diary2"])
        self.assertEqual(rows["p002"]["next"], "author: accept the shared scan (post_poem.py --accept-shared-scan x-diary2)")
        # once p001 is Series, p126 needs only the author's acceptance
        write_doc(self.base, e, "release", "p001", {"pool": "series"})
        r = self.rows(pieces=["p126"])[0]["p126"]
        self.assertEqual((r["scan_stop"], r["scan_accept"]), ([], ["p001"]))

    def test_sorted_nearest_first(self):
        e = "e-2026-11-15"
        for pid in ("p001", "p003", "p004"):
            write_doc(self.base, e, "release", pid, {"pool": "series"})
        write_doc(self.base, e, "release", "p005", {"pool": "archive"})
        write_doc(self.base, e, "decisions", "gruw-policy", {"choice": "skip"})
        self.confirm(e, "p001")
        self.confirm(e, "p004", n=5)  # 15 of 20 left; p003 has 16
        db, _ = er.load_layered(self.base, self.ids)
        order = [r["piece"] for r in er.build_rows(self.src, db)]
        self.assertEqual(order[0], "p001")
        self.assertLess(order.index("p004"), order.index("p003"))  # fewer lines left
        self.assertLess(order.index("p003"), order.index("p006"))  # Series before unsorted
        self.assertEqual(order[-1], "p005")  # withheld last


class Output(Fixture):
    def setUp(self):
        super().setUp()
        e = "e-2026-11-15"
        write_doc(self.base, e, "release", "p001", {"pool": "series"})
        self.confirm(e, "p001")

    def all_lines(self):
        return {ln for pg in self.src.j["pages"] for b in pg["B"] for ln in b["L"] if len(ln.strip()) >= 12}

    def run_main(self, *args):
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            try:
                code = er.main(["--exports", str(self.base), *args])
            except SystemExit as x:
                code = x.code
        return code, buf.getvalue(), err.getvalue()

    def test_text_and_html_written_no_poem_text(self):
        out = self.base / "report"
        code, text, _ = self.run_main("--out", str(out))
        self.assertEqual(code, 0)
        page = (out / "index.html").read_text(encoding="utf-8")
        self.assertEqual((out / "readiness.txt").read_text(encoding="utf-8"), text)
        self.assertIn('name="robots" content="noindex, nofollow"', page)
        self.assertNotIn("http", page.replace('content="width=device-width', ""))
        self.assertEqual(page.count("<tr id="), 126)
        self.assertEqual(text.count("\n"), 126 + 10)  # title, 6 collections, totals, blank, column header
        for ln in self.all_lines():
            self.assertNotIn(ln, text)
            self.assertNotIn(ln, page)

    def test_out_inside_repository_refused(self):
        code, _, err = self.run_main("--out", str(ROOT / "site" / "x"))
        self.assertEqual(code, er.EXIT_USAGE)
        self.assertIn("--out must be outside", err)
        self.assertFalse((ROOT / "site" / "x").exists())
        self.assertTrue(er.out_allowed(ROOT / "edition-readiness" / "today", ROOT))

    def test_unknown_piece_is_usage_error(self):
        code, _, _ = self.run_main("--pieces", "p999")
        self.assertEqual(code, er.EXIT_USAGE)

    def test_read_only(self):
        before = {p: p.read_bytes() for p in self.base.rglob("*.json")}
        self.run_main()
        self.assertEqual({p: p.read_bytes() for p in self.base.rglob("*.json")}, before)

    def test_load_failure_exit(self):
        code, _, err = self.run_main("--db", str(self.base / "missing"))
        self.assertEqual(code, er.EXIT_STOP)
        self.assertIn("cannot load inputs", err)


if __name__ == "__main__":
    unittest.main()
