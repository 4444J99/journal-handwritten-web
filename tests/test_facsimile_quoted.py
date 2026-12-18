"""Pages holding copied passages are held until the author clears each (journal-handwritten-web #409).

The author decided (2026-10-26) that copied passages are his to review before release, and #253 left
the pages with copied passages for him to check. The queue, the hand-off batch and the notebook map
read the hold; only his decision quoted-<page> = "post" lifts it. His standing ruling
(release/facsimile/rulings.json) gives that decision for every page the Studio records no choice for,
so nothing is held on the real records. The tests of how holding behaves run with no ruling
(tests/no_rulings.py); the others state what the repository does with it.
"""
import contextlib
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

REAL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REAL_ROOT / "tools"))


def _fixture_root() -> Path:
    """The repository seen as before any page was posted by range: every top-level entry is the real
    one (linked), except release/facsimile/posted.json, whose range-only postings are dropped, so the
    pages these tests use (diary2, diary2a) are still waiting in the queue whatever the real record holds."""
    import atexit, json, tempfile
    tmp = Path(tempfile.mkdtemp(prefix="quoted-root-"))
    atexit.register(shutil.rmtree, tmp, True)
    for entry in REAL_ROOT.iterdir():
        if entry.name not in {"release", ".git"}:
            (tmp / entry.name).symlink_to(entry)
    rel = tmp / "release"
    rel.mkdir()
    for entry in (REAL_ROOT / "release").iterdir():
        if entry.name != "facsimile":
            (rel / entry.name).symlink_to(entry)
    fac = rel / "facsimile"
    fac.mkdir()
    for entry in (REAL_ROOT / "release" / "facsimile").iterdir():
        if entry.name != "posted.json":
            (fac / entry.name).symlink_to(entry)
    doc = json.loads((REAL_ROOT / "release" / "facsimile" / "posted.json").read_text())
    doc.pop("posted_ranges", None)
    (fac / "posted.json").write_text(json.dumps(doc, indent=2) + "\n")
    return tmp


ROOT = _fixture_root()
sys.path.insert(0, str(Path(__file__).resolve().parent))
import no_rulings  # noqa: E402
import facsimile_batch as fb  # noqa: E402
import facsimile_post as fp  # noqa: E402
import notebook_map  # noqa: E402
import prosody  # noqa: E402

DB = REAL_ROOT / "exports" / "studio-db-delta-2026-11-14"
QUOTED = "diary2"      # the first page in notebook order that holds a copied passage
PLAIN = "diary2a"      # the page after it, which holds none


def quiet(fn, *a, **kw):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        res = fn(*a, **kw)
    return res, out.getvalue(), err.getvalue()


def page_in_fixture(argv):
    """fp.main with the record read from the fixture root, where diary2 is still unposted."""
    with mock.patch.object(fp, "ROOT", ROOT), \
            mock.patch.object(fp, "POSTED_FILE", ROOT / "release" / "facsimile" / "posted.json"):
        return fp.main(argv)


def export_with(tmp: Path, decisions: dict) -> Path:
    """A copy of the delta export with extra Studio decisions ({key: choice})."""
    db = tmp / "db"
    shutil.copytree(DB, db)
    for key, choice in decisions.items():
        (db / "decisions" / f"{key}.json").write_text(json.dumps({"choice": choice, "at": "2026-12-01T00:00:00Z"}))
    return db


def copied_words(inp: fp.Inputs, page_id: str) -> list[str]:
    """What follows the source in each copied-passage marker on the page (the part never shown)."""
    out = []
    for ls in fp.page_blocks(inp, page_id):
        for ln in ls:
            for m in re.finditer(r"\[\[quoted passage:\s*([^\]]*?)\s*\]\]", fp.line_text(inp, ln)[0]):
                rest = m.group(1).split(";", 1)[1:] if ";" in m.group(1) else []
                out += [r.strip() for r in rest if len(r.strip()) >= 8]
    return out


class Detection(unittest.TestCase):
    def test_the_fixture_pages(self):
        inp = fp.Inputs(ROOT, DB)
        self.assertTrue(fp.quoted_on(inp, QUOTED))
        self.assertEqual(fp.quoted_on(inp, PLAIN), [])
        self.assertNotIn(QUOTED, inp.flagged)
        self.assertEqual(inp.order.index(QUOTED) + 1, inp.order.index(PLAIN))

    def test_sources_match_the_card(self):
        inp = fp.Inputs(ROOT, DB)
        self.assertEqual(fp.quoted_on(inp, QUOTED),
                         prosody.page_quoted_sources(inp.canon, inp.reviews, QUOTED))
        reason = fp.quoted_reason(fp.quoted_on(inp, QUOTED))
        self.assertTrue(reason.startswith("copied passage, held until the author clears it ("))
        for words in copied_words(inp, QUOTED):
            self.assertNotIn(words, reason)

    def test_only_post_clears(self):
        no_rulings.start(self)
        with tempfile.TemporaryDirectory() as d:
            for choice, held in (("post", False), ("withhold", True), ("public", True), ("", True)):
                db = export_with(Path(d) / (choice or "empty"), {f"quoted-{QUOTED}": choice})
                inp = fp.Inputs(ROOT, db)
                self.assertEqual(fp.quoted_hold(inp, QUOTED) is not None, held, choice)
        self.assertIsNotNone(fp.quoted_hold(fp.Inputs(ROOT, DB), QUOTED))      # no decision
        self.assertIsNotNone(fp.quoted_hold(fp.Inputs(ROOT, None), QUOTED))    # no export
        self.assertIsNone(fp.quoted_hold(fp.Inputs(ROOT, None), PLAIN))        # nothing to hold

    def test_every_real_quoted_page_is_held_without_a_decision(self):
        no_rulings.start(self)
        inp = fp.Inputs(ROOT, None)
        rows = fp.quoted_pages(inp)
        self.assertTrue(rows)
        self.assertTrue(all(r["held"] and r["decision"] is None for r in rows))
        self.assertEqual([r["page"] for r in rows], [p for p in inp.order if fp.quoted_on(inp, p)])
        self.assertEqual(rows[0]["page"], QUOTED)

    def test_the_standing_ruling_clears_every_real_quoted_page(self):
        inp = fp.Inputs(ROOT, None)
        rows = fp.quoted_pages(inp)
        self.assertEqual([r["page"] for r in rows], [p for p in inp.order if fp.quoted_on(inp, p)])
        self.assertEqual(rows[0]["page"], QUOTED)
        self.assertTrue(all(r["decision"] == "post" and r["held"] is False for r in rows))

    def test_a_recorded_choice_wins_over_the_ruling(self):
        with tempfile.TemporaryDirectory() as d:
            for choice, held in (("post", False), ("withhold", True), ("public", True), ("", False)):
                db = export_with(Path(d) / (choice or "empty"), {f"quoted-{QUOTED}": choice})
                inp = fp.Inputs(ROOT, db)
                self.assertEqual(fp.quoted_hold(inp, QUOTED) is not None, held, choice)
        self.assertIsNone(fp.quoted_hold(fp.Inputs(ROOT, DB), QUOTED))         # no decision
        self.assertIsNone(fp.quoted_hold(fp.Inputs(ROOT, None), QUOTED))       # no export

    def test_json_rows_carry_each_passages_line_coordinates(self):
        inp = fp.Inputs(ROOT, None)
        rows = fp.quoted_pages(inp)
        self.assertTrue(all(r["passages"] for r in rows))
        for row in rows:
            for passage in row["passages"]:
                self.assertRegex(passage["line"], rf"^{re.escape(row['page'])}-\d+-\d+$")
                self.assertIn("box", passage)
        self.assertEqual(rows[0]["passages"], [{
            "source": rows[0]["sources"][0], "line": "diary2-1-0", "box": None,
        }])

    def test_passages_keep_canonical_line_ids_after_an_empty_block(self):
        # diary39a's block 0 holds no line, so page_blocks() drops it; the id must stay diary39a-1-0.
        inp = fp.Inputs(ROOT, None)
        self.assertEqual(inp.pages["diary39a"]["blockIds"][0], "diary39a-block-0")
        self.assertEqual(inp.blocks["diary39a-block-0"].get("lineIds", []), [])
        lines = [p["line"] for p in fp.quoted_passages(inp, "diary39a")]
        self.assertEqual(lines[0], "diary39a-1-0")
        self.assertTrue(all(lid in inp.lines and inp.lines[lid]["pageId"] == "diary39a" for lid in lines))

    def test_passage_box_comes_from_canonical_geometry(self):
        inp = fp.Inputs(ROOT, None)
        ln = next(l for ls in fp.page_blocks(inp, "diary1") for l in ls
                  if (l.get("geometry") or {}).get("status") == "available")
        box = ln["geometry"]["studioBox"]
        inp.reviews[ln["id"]] = {"status": "corrected", "original": ln.get("originalText") or "",
                                 "text": "[[quoted passage: Fixture source; begins 'x'.]]"}
        got = [p for p in fp.quoted_passages(inp, "diary1") if p["line"] == ln["id"]]
        self.assertEqual(got, [{"source": "Fixture source", "line": ln["id"], "box": [float(v) for v in box]}])
        self.assertIsNone(fp.line_box({"geometry": {"studioBox": None, "status": "unavailable"}}))
        self.assertIsNone(fp.line_box({}))


class Queue(unittest.TestCase):
    def test_held_without_a_decision_and_the_next_page_takes_the_slot(self):
        no_rulings.start(self)
        with tempfile.TemporaryDirectory() as d:
            res, _, _ = quiet(fp.queue, fp.Inputs(ROOT, DB), "2026-12-02", 2, 2, Path(d))
            pages = [s["page"] for s in res["slots"]]
            self.assertNotIn(QUOTED, pages)
            self.assertEqual(pages[0], PLAIN)
            skip = [s for s in res["skipped"] if s["page"] == QUOTED]
            self.assertEqual(len(skip), 1)
            self.assertTrue(skip[0]["reason"].startswith("copied passage, held until the author clears it"))
            self.assertNotIn("dir", skip[0])            # held pages are not built
            self.assertFalse(any(Path(d).glob(f"*/{fp.Inputs(ROOT, DB).vf(QUOTED)}")))

    def test_the_standing_ruling_slates_the_page_and_rebuild_reports_no_hold(self):
        with tempfile.TemporaryDirectory() as d:
            posts = Path(d) / "posts"
            inp = fp.Inputs(ROOT, DB)
            res, _, _ = quiet(fp.queue, inp, "2026-12-02", 2, 2, posts)
            self.assertEqual([s["page"] for s in res["slots"]], [QUOTED, PLAIN])
            self.assertFalse([s for s in res["skipped"] if s["page"] == QUOTED])
            res, _, _ = quiet(fp.rebuild_queue, inp, posts)
            row = [r for r in res["rebuilt"] if r["page"] == QUOTED][0]
            self.assertIsNone(row["held"])

    def test_slated_once_the_author_clears_it(self):
        with tempfile.TemporaryDirectory() as d:
            db = export_with(Path(d), {f"quoted-{QUOTED}": "post"})
            res, _, _ = quiet(fp.queue, fp.Inputs(ROOT, db), "2026-12-02", 2, 2, Path(d) / "posts")
            self.assertEqual([s["page"] for s in res["slots"]], [QUOTED, PLAIN])
            self.assertFalse([s for s in res["skipped"] if s["page"] == QUOTED])

    def test_rebuild_queue_reports_the_hold(self):
        no_rulings.start(self)
        with tempfile.TemporaryDirectory() as d:
            posts = Path(d) / "posts"
            inp = fp.Inputs(ROOT, DB)
            quiet(fp.build, inp, QUOTED, "2026-12-02", posts / "2026-12-02" / inp.vf(QUOTED))
            res, _, _ = quiet(fp.rebuild_queue, inp, posts)
            row = [r for r in res["rebuilt"] if r["page"] == QUOTED][0]
            self.assertTrue(row["held"].startswith("copied passage"))


class Batch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.cleared = export_with(tmp / "cleared", {f"quoted-{QUOTED}": "post"})
        cls.posts = tmp / "posts"
        inp = fp.Inputs(ROOT, cls.cleared)
        # the page built by hand into the queue's place, as `page` would (gate and limits pass)
        res, _, _ = quiet(fp.build, inp, QUOTED, "2026-12-02", cls.posts / "2026-12-02" / inp.vf(QUOTED))
        assert fp.gate.passed(res["gate"]) and fp.gate.limits_passed(res["limits"]), res["gate"]
        quiet(fp.build, inp, PLAIN, "2026-12-02", cls.posts / "2026-12-02" / inp.vf(PLAIN))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_write_leaves_a_held_page_out(self):
        no_rulings.start(self)
        for db in (None, DB):
            out = Path(self.tmp.name) / f"held-{db is None}"
            res = fb.write(ROOT, self.posts, out, db=db)
            doc = json.loads((out / "manifest.json").read_text())
            self.assertEqual([p["page"] for p in doc["posts"]], [PLAIN])
            self.assertEqual(res["problems"] if db is not None else fb.check(out, db=DB), [])

    def test_write_takes_a_cleared_page_and_check_reads_the_decision(self):
        no_rulings.start(self)
        out = Path(self.tmp.name) / "cleared-batch"
        res = fb.write(ROOT, self.posts, out, db=self.cleared)
        doc = json.loads((out / "manifest.json").read_text())
        self.assertEqual([p["page"] for p in doc["posts"]], [QUOTED, PLAIN])
        self.assertEqual(res["problems"], [])
        self.assertEqual(fb.check(out, db=self.cleared), [])
        for db in (None, DB):        # no export, or one without his decision: the row fails
            problems = fb.check(out, db=db)
            self.assertEqual(len(problems), 1, problems)
            self.assertTrue(problems[0].startswith(f"post 1: {QUOTED}: copied passage, held"))
            self.assertEqual("--db" in problems[0], db is None)
        code, so, _ = quiet(fb.main, ["check", str(out)])
        self.assertEqual(code, 2)
        code, so, _ = quiet(fb.main, ["check", str(out), "--db", str(self.cleared)])
        self.assertEqual((code, so.strip()), (0, "OK"))

    def test_the_standing_ruling_takes_the_page_without_an_export(self):
        for db in (None, DB):
            out = Path(self.tmp.name) / f"ruled-{db is None}"
            res = fb.write(ROOT, self.posts, out, db=db)
            doc = json.loads((out / "manifest.json").read_text())
            self.assertEqual([p["page"] for p in doc["posts"]], [QUOTED, PLAIN])
            if db is not None:
                self.assertEqual(res["problems"], [])
            self.assertEqual(fb.check(out, db=db), [])

    def test_no_copied_words_in_a_problem(self):
        no_rulings.start(self)
        out = Path(self.tmp.name) / "words-batch"
        fb.write(ROOT, self.posts, out, db=self.cleared)
        text = "\n".join(fb.check(out, db=None))
        self.assertIn("copied passage, held", text)        # there is a problem to inspect
        for words in copied_words(fp.Inputs(ROOT, None), QUOTED):
            self.assertNotIn(words, text)


class Cli(unittest.TestCase):
    def test_quoted_lists_and_decides_nothing(self):
        no_rulings.start(self)
        before = (ROOT / "release" / "facsimile" / "posted.json").read_bytes()
        with tempfile.TemporaryDirectory() as d:
            db = export_with(Path(d), {f"quoted-{QUOTED}": "post"})
            js = Path(d) / "q.json"
            code, so, _ = quiet(fp.main, ["quoted", "--db", str(db), "--json", str(js)])
            self.assertEqual(code, 0)
            rows = json.loads(js.read_text())["pages"]
            first = rows[0]
            self.assertEqual((first["page"], first["decision"], first["held"]), (QUOTED, "post", False))
            self.assertTrue(all(r["held"] for r in rows[1:]))
            self.assertEqual(first["passages"][0]["line"], "diary2-1-0")
            self.assertIn(f"{len(rows)} page(s) hold a copied passage; {len(rows) - 1} held", so)
            self.assertIn("cleared (post)", so)
            inp = fp.Inputs(ROOT, None)
            for r in rows:
                for words in copied_words(inp, r["page"]):
                    self.assertNotIn(words, so)
        self.assertEqual((ROOT / "release" / "facsimile" / "posted.json").read_bytes(), before)

    def test_page_builds_a_held_page_with_a_note(self):
        no_rulings.start(self)
        with tempfile.TemporaryDirectory() as d:
            code, _, err = quiet(page_in_fixture, ["page", QUOTED, "--date", "2026-12-02", "--db", str(DB),
                                                   "--out", str(Path(d) / "pkg")])
            self.assertIn(code, (0, 2))
            self.assertIn("note: copied passage, held until the author clears it", err)


    def test_quoted_lists_every_page_cleared_under_the_standing_ruling(self):
        code, so, _ = quiet(fp.main, ["quoted"])
        self.assertEqual(code, 0)
        rows = fp.quoted_pages(fp.Inputs(ROOT, None))
        self.assertIn(f"{len(rows)} page(s) hold a copied passage; 0 held", so)
        self.assertEqual(so.count("cleared (standing ruling)"), len(rows))

    def test_page_builds_a_ruled_page_without_a_hold_note(self):
        with tempfile.TemporaryDirectory() as d:
            code, _, err = quiet(page_in_fixture, ["page", QUOTED, "--date", "2026-12-02", "--db", str(DB),
                                                   "--out", str(Path(d) / "pkg")])
            self.assertIn(code, (0, 2))
            self.assertTrue((Path(d) / "pkg" / "gate.txt").is_file())
            self.assertNotIn("copied passage, held", err)


class Map(unittest.TestCase):
    def test_copied_column(self):
        no_rulings.start(self)
        rec = notebook_map.Records(ROOT)
        rows = {r["page"]: r for r in notebook_map.notebook_rows(rec)}
        self.assertEqual(rows[QUOTED]["copied"], "held")
        self.assertEqual(rows[PLAIN]["copied"], "")
        inp = fp.Inputs(ROOT, None)
        self.assertEqual({p for p, r in rows.items() if r["copied"]}, {r["page"] for r in fp.quoted_pages(inp)})
        self.assertEqual(notebook_map.summary(list(rows.values()))["copied"], len(fp.quoted_pages(inp)))

    def test_copied_column_under_the_standing_ruling(self):
        rec = notebook_map.Records(ROOT)
        rows = {r["page"]: r for r in notebook_map.notebook_rows(rec)}
        self.assertEqual(rows[QUOTED]["copied"], "cleared")
        self.assertEqual(rows[PLAIN]["copied"], "")
        inp = fp.Inputs(ROOT, None)
        quoted = {r["page"] for r in fp.quoted_pages(inp)}
        self.assertEqual({p for p, r in rows.items() if r["copied"]}, quoted)
        self.assertEqual({r["copied"] for p, r in rows.items() if p in quoted}, {"cleared"})
        self.assertEqual(notebook_map.summary(list(rows.values()))["copied"], len(quoted))


if __name__ == "__main__":
    unittest.main()
