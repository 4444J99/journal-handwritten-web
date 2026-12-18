"""Corrections log (journal-handwritten-web #279): append-only, author-only, carried to every surface.

Every test that writes works in a temporary copy of the repository's data; the text of every
correction here is synthetic, so no poem text is written anywhere.
"""
import copy
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import corrections as cx  # noqa: E402
import prosody  # noqa: E402
import source_foundation as sf  # noqa: E402

try:
    import PIL  # noqa: F401
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False
HAVE_PRON = prosody.dictionary() is not None

PIECE, LINE, PAGE = "p001", "diary1-0-2", "diary1"  # p001's top version is diary1, every line reviewed
NEW = "Synthetic test reading one"
NEWER = "Synthetic test reading two"
AT1, AT2, AT3 = "2026-12-01T15:00:00Z", "2026-12-01T15:05:00Z", "2026-12-01T15:10:00Z"
COPY = ["source", "site/data", "site/edition", "site/img/p", "site/img/i", "studio/data", "release/facsimile"]
# A Studio export to build packages from: the preserved reviews and the release documents.
EXPORT = {"reviews": "exports/studio-db-2026-11-05/reviews", "release": "exports/studio-db-delta-2026-11-14/release",
          "decisions": "exports/studio-db-delta-2026-11-14/decisions"}


def quiet(fn, *a, **k):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return fn(*a, **k)


def cli(root, *args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = cx.main(["--root", str(root), *args])
    return rc, out.getvalue(), err.getvalue()


class Fixture:
    """A temporary copy of the data the tools read; one per test that writes."""
    base = None

    @classmethod
    def make_base(cls):
        if cls.base is None:
            cls._tmp = tempfile.TemporaryDirectory()
            base = Path(cls._tmp.name) / "base"
            for rel in COPY:
                if (ROOT / rel).exists():
                    shutil.copytree(ROOT / rel, base / rel)
            for coll, rel in EXPORT.items():
                shutil.copytree(ROOT / rel, base / "export" / coll)
            (base / "tools").mkdir()
            shutil.copy2(ROOT / "tools" / "corrections.py", base / "tools" / "corrections.py")  # check.py's step looks for it
            unlogged(base)
            cls.base = base
        return cls.base

    @classmethod
    def fresh(cls, tmp: Path) -> Path:
        root = Path(tmp) / "root"
        shutil.copytree(cls.make_base(), root)
        return root


def unlogged(root: Path) -> None:
    """Make `root` a consistent baseline with no corrections log: remove every review the log applied
    (its history events, and the current review where one came from the log), rebuild the surfaces
    that show those lines, then empty source/corrections/."""
    canon_path = root / "source" / "canonical.json"
    canon = json.loads(canon_path.read_text(encoding="utf-8"))
    prefix = cx.LOG_DIR.as_posix() + "/"
    history = canon["reviews"]["history"]
    dropped = {ev["lineId"] for ev in history if ev["provenance"]["path"].startswith(prefix)}
    if dropped:
        kept = [ev for ev in history if not ev["provenance"]["path"].startswith(prefix)]
        heads = {}
        for ev in kept:
            heads[ev["lineId"]] = ev["document"]
        current = {k: (heads[k] if k in dropped else v) for k, v in canon["reviews"]["current"].items()
                   if k not in dropped or k in heads}
        canon["reviews"]["history"], canon["reviews"]["current"] = kept, current
        sf.validate(canon)
        canon_path.write_bytes(sf.encoded(canon))
        pages = sorted({l["pageId"] for l in canon["lines"] if l["id"] in dropped})
        quiet(cx.rebuild_surfaces, root, canon, pages, [])
    shutil.rmtree(root / cx.LOG_DIR, ignore_errors=True)
    (root / cx.LOG_DIR).mkdir(parents=True)


def entry(n, line, was, now, at, prev=None, **kw):
    e = {"n": n, "date": at[:10], "at": at, "line": line, "was": was, "now": now,
         "source": {"kind": "notebook", "ref": None}, "by": "author", "prev": prev}
    e.update(kw)
    return e


def log_of(*entries, piece=PIECE):
    es, prev = [], None
    for e in entries:
        e = dict(e)
        e["prev"] = cx.entry_digest(prev) if prev is not None else None
        es.append(e)
        prev = e
    return {"format": cx.FORMAT, "version": cx.FORMAT_VERSION, "piece": piece, "entries": es}


class ShapeAndRules(unittest.TestCase):
    """Validation against the real source, in memory only."""

    @classmethod
    def setUpClass(cls):
        cls.src = cx.load_source(ROOT)
        cls.was = cls.src.shown(LINE)

    def problems(self, log, piece=PIECE):
        return cx.validate_log(log, piece, self.src)

    def test_repository_log_is_valid(self):
        self.assertEqual(cx.validate_all(ROOT), [])

    def test_valid_log(self):
        log = log_of(entry(1, LINE, self.was, NEW, AT1), entry(2, LINE, NEW, NEWER, AT2))
        self.assertEqual(self.problems(log), [])

    def test_append_only(self):
        log = log_of(entry(1, LINE, self.was, NEW, AT1), entry(2, LINE, NEW, NEWER, AT2))
        edited = copy.deepcopy(log)
        edited["entries"][0]["source"]["ref"] = "changed later"
        self.assertTrue(any("prev must be" in p for p in self.problems(edited)))
        removed = copy.deepcopy(log)
        del removed["entries"][0]
        self.assertTrue(any("n must be 1" in p for p in self.problems(removed)))
        reordered = copy.deepcopy(log)
        reordered["entries"].reverse()
        self.assertTrue(self.problems(reordered))
        earlier = log_of(entry(1, LINE, self.was, NEW, AT2), entry(2, LINE, NEW, NEWER, AT1))
        self.assertTrue(any("earlier than" in p for p in self.problems(earlier)))

    def test_only_the_author(self):
        log = log_of(entry(1, LINE, self.was, NEW, AT1, by="machine"))
        self.assertTrue(any("only the author's own corrections" in p for p in self.problems(log)))

    def test_closed_shape_and_values(self):
        bad = [
            entry(1, LINE, self.was, self.was, AT1),                                 # no change
            entry(1, LINE, self.was, "two\nlines", AT1),                             # one line only
            entry(1, LINE, self.was, "  ", AT1),                                     # empty
            entry(1, LINE, self.was, NEW, "2026-12-01 15:00"),                       # instant
            entry(1, LINE, self.was, NEW, AT1, date="12/01/2026"),                   # date
            entry(1, LINE, self.was, NEW, AT1, source={"kind": "ocr", "ref": None}),  # source kind
            entry(1, LINE, self.was, NEW, AT1, source={"kind": "message", "ref": "https://example.org/x"}),
            entry(1, LINE, self.was, NEW, AT1, source={"kind": "message", "ref": "/Users/someone/file.txt"}),
            entry(1, LINE, self.was, NEW, AT1, source={"kind": "message", "ref": "name@example.org"}),
            {**entry(1, LINE, self.was, NEW, AT1), "note": "extra"},                 # unknown key
        ]
        for e in bad:
            with self.subTest(e=e):
                self.assertTrue(self.problems(log_of(e)), e)
        ok = entry(1, LINE, self.was, NEW, AT1, source={"kind": "message", "ref": "issue 279"})
        self.assertEqual(self.problems(log_of(ok)), [])

    def test_lines_that_cannot_be_corrected(self):
        quotation = next(l["id"] for l in self.src.canon["lines"]
                         if self.src.blocks[l["blockId"]]["type"] == "quotation")
        log = log_of(entry(1, quotation, self.src.shown(quotation), NEW, AT1))
        self.assertTrue(any("quotation" in p for p in self.problems(log)))
        other = next(p for p, ids in self.src.pieces.items() if LINE not in ids)
        self.assertTrue(any("not in any version" in p for p in self.problems(log_of(entry(1, LINE, self.was, NEW, AT1),
                                                                                     piece=other), other)))
        self.assertTrue(any("no such line" in p for p in self.problems(log_of(entry(1, "nope-0-0", "a", "b", AT1)))))
        canon = copy.deepcopy(self.src.canon)
        next(l for l in canon["lines"] if l["id"] == LINE)["originalText"] = None
        self.assertEqual(cx.Source(canon).why_not_correctable(LINE), "the line has no transcription yet")
        self.assertTrue(any("no piece" in p for p in cx.validate_log(log_of(piece="nope"), "nope", self.src)))

    def test_layout_is_stable(self):
        log = log_of(entry(1, LINE, self.was, NEW, AT1), entry(2, LINE, NEW, NEWER, AT2))
        raw = cx.dump(log)
        self.assertEqual(json.loads(raw), log)
        self.assertEqual(cx.dump(json.loads(raw)), raw)
        self.assertEqual(raw.count(b"\n"), 6)  # header, open of list, two entries, close of list, close of file

    def test_unresolved_line_value_is_not_echoed(self):
        log = log_of(entry(1, "Synthetic words where an id belongs", "a", "b", AT1))
        problems = self.problems(log)
        self.assertTrue(problems)
        self.assertFalse(any("Synthetic words" in p for p in problems))

    def test_tool_never_proposes_a_reading(self):
        text = (ROOT / "tools" / "corrections.py").read_text(encoding="utf-8")
        for mod in ("rapidfuzz", "difflib", "match_witnesses", "notes_sources"):  # no matching or OCR input
            self.assertNotIn(mod, text)
        rc, _, _ = cli(ROOT, "add", "--piece", PIECE, "--line", LINE, "--source", "notebook")
        self.assertEqual(rc, 64)  # the author's reading is required; nothing fills it in
        self.assertNotIn('"by": "machine"', text)


@unittest.skipUnless(HAVE_PIL and HAVE_PRON, "needs Pillow and pronouncing (python3 tools/bootstrap_env.py)")
class ApplyAndReport(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Fixture.fresh(self._tmp.name)
        self.src = cx.load_source(self.root)
        self.was = self.src.shown(LINE)

    def add(self, now, at, **kw):
        return cx.add(self.root, PIECE, LINE, now, "notebook", date=at[:10], at=at, **kw)

    def test_add_fills_was_and_guards_it(self):
        e = self.add(NEW, AT1)
        self.assertEqual((e["n"], e["was"], e["now"], e["by"], e["prev"]), (1, self.was, NEW, "author", None))
        with self.assertRaises(cx.Refused):
            self.add(NEWER, AT2, was=self.was)  # the pending entry already moved it on
        e2 = self.add(NEWER, AT2, was=NEW)
        self.assertEqual((e2["n"], e2["was"]), (2, NEW))
        self.assertEqual(e2["prev"], cx.entry_digest(e))
        with self.assertRaises(cx.Refused):
            cx.add(self.root, "p002", LINE, NEW, "notebook", at=AT3)  # not p002's line

    def test_cli_add_prints_no_text(self):
        f = Path(self._tmp.name) / "reading.txt"
        f.write_text(NEW + "\n", encoding="utf-8")
        rc, out, err = cli(self.root, "add", "--piece", PIECE, "--line", LINE, "--now-file", str(f),
                           "--source", "message", "--ref", "issue 279", "--date", "2026-12-01", "--at", AT1)
        self.assertEqual(rc, 0, err)
        self.assertNotIn(NEW, out)
        self.assertNotIn(self.was, out)
        log = json.loads(cx.log_path(self.root, PIECE).read_text(encoding="utf-8"))
        self.assertEqual(log["entries"][0]["now"], NEW)  # the trailing newline of the file is dropped
        self.assertEqual(log["entries"][0]["source"], {"kind": "message", "ref": "issue 279"})

    def test_apply_carries_the_reading_to_every_surface(self):
        before_edition = (self.root / "site/edition/p001.html").read_text(encoding="utf-8")
        before_prosody = prosody.path_for(self.root, PAGE).read_bytes()
        self.add(NEW, AT1)
        rep = quiet(cx.report, self.root)
        self.assertEqual(cx.out_of_date(rep), [PIECE])
        self.assertIn("source", {r["surface"] for r in rep["pieces"][PIECE]["stale"]})
        self.assertTrue(cx.check(self.root))

        res = quiet(cx.apply, self.root)
        self.assertEqual(res["applied"], [{"piece": PIECE, "n": 1, "line": LINE, "status": "corrected"}])
        for name in ("source/canonical.json", "site/data/j.json", "studio/data/review.json",
                     "source/prosody/diary1.json", "site/edition/p001.html", "site/data/search.json"):
            self.assertIn(name, res["changed"])

        canon = json.loads((self.root / "source/canonical.json").read_text(encoding="utf-8"))
        sf.validate(canon)
        doc = canon["reviews"]["current"][LINE]
        self.assertEqual(doc, {"at": AT1, "original": self.src.lines[LINE]["originalText"], "status": "corrected",
                               "text": NEW})
        ev = canon["reviews"]["history"][-1]
        self.assertEqual(ev["provenance"]["path"], "source/corrections/p001.json")
        j = json.loads((self.root / "site/data/j.json").read_text(encoding="utf-8"))
        self.assertEqual(j["acceptedReadings"][LINE], NEW)
        self.assertEqual(cx.reader_texts(j)[LINE], NEW)
        edition = (self.root / "site/edition/p001.html").read_text(encoding="utf-8")
        self.assertNotEqual(edition, before_edition)
        self.assertIn(f'<div class="line" id="{LINE}">{NEW}</div>', edition)
        self.assertNotEqual(prosody.path_for(self.root, PAGE).read_bytes(), before_prosody)
        search = json.loads((self.root / "site/data/search.json").read_text(encoding="utf-8"))
        self.assertTrue(any(e.get("k") == "line" and "synthetic test reading one" in e["t"].lower()
                            for e in search["entries"]))
        cards = json.loads((self.root / "site/data/cards.json").read_text(encoding="utf-8"))["pages"]
        if PAGE in cards:
            import build_edition as be
            self.assertEqual(cards[PAGE]["card"], json.loads(quiet(be.build_all, self.root)[2])["pages"][PAGE]["card"])

        rep = quiet(cx.report, self.root)
        self.assertEqual(cx.out_of_date(rep), [], rep)
        self.assertEqual(cx.check(self.root), [])
        again = quiet(cx.apply, self.root)
        self.assertEqual((again["applied"], again["changed"]), ([], []))  # idempotent

    def test_deterministic_bytes(self):
        other = Fixture.fresh(Path(self._tmp.name) / "second")
        outs = []
        for root in (self.root, other):
            cx.add(root, PIECE, LINE, NEW, "notebook", date="2026-12-01", at=AT1)
            res = quiet(cx.apply, root)
            outs.append({n: (root / n).read_bytes() for n in res["changed"]} | {
                "log": cx.log_path(root, PIECE).read_bytes()})
        self.assertEqual(outs[0], outs[1])

    def test_return_to_the_transcribed_line_is_a_confirmation(self):
        self.add(NEW, AT1)
        quiet(cx.apply, self.root)
        self.add(self.src.lines[LINE]["originalText"], AT2)
        res = quiet(cx.apply, self.root)
        self.assertEqual(res["applied"][0]["status"], "confirmed")
        canon = json.loads((self.root / "source/canonical.json").read_text(encoding="utf-8"))
        self.assertEqual(canon["reviews"]["current"][LINE]["status"], "confirmed")
        j = json.loads((self.root / "site/data/j.json").read_text(encoding="utf-8"))
        self.assertNotIn(LINE, j.get("acceptedReadings", {}))
        self.assertEqual(cx.out_of_date(quiet(cx.report, self.root)), [])

    def test_two_entries_applied_together_keep_both_in_history(self):
        self.add(NEW, AT1)
        self.add(NEWER, AT2)
        self.assertEqual(quiet(cx.report, self.root)["pieces"][PIECE]["superseded"], [])  # both will apply
        res = quiet(cx.apply, self.root)
        self.assertEqual([e["n"] for e in res["applied"]], [1, 2])
        canon = json.loads((self.root / "source/canonical.json").read_text(encoding="utf-8"))
        texts = [ev["document"].get("text") for ev in canon["reviews"]["history"] if ev["lineId"] == LINE]
        self.assertEqual(texts[-2:], [NEW, NEWER])
        self.assertEqual(canon["reviews"]["current"][LINE]["text"], NEWER)

    def studio_review(self, text, at):
        """A later Studio review of the line, made outside the log."""
        canon_path = self.root / "source/canonical.json"
        canon = json.loads(canon_path.read_text(encoding="utf-8"))
        doc = {"at": at, "original": self.src.lines[LINE]["originalText"], "status": "corrected", "text": text}
        canon["reviews"]["current"][LINE] = doc
        canon["reviews"]["history"].append({"lineId": LINE, "document": doc, "documentDigest": sf.digest(doc),
                                            "provenance": {"path": "reviews/" + LINE + ".json",
                                                           "sha256": "sha256:" + "0" * 64}})
        canon_path.write_bytes(sf.encoded(canon))

    def test_reading_changed_outside_the_log_is_not_overwritten(self):
        self.add(NEW, AT1)
        quiet(cx.apply, self.root)
        self.studio_review(NEWER, "2026-12-01T15:06:00Z")
        rep = quiet(cx.report, self.root)
        self.assertTrue(any(r["surface"] == "source" and "outside the log" in r["detail"]
                            for r in rep["pieces"][PIECE]["stale"]))
        before = (self.root / "source/canonical.json").read_bytes()
        res = quiet(cx.apply, self.root)
        self.assertEqual(res["applied"], [])
        self.assertEqual([x["line"] for x in res["left"]], [LINE])
        self.assertEqual((self.root / "source/canonical.json").read_bytes(), before)  # the Studio reading stands
        self.assertTrue(cx.check(self.root))
        e = self.add("Synthetic test reading three", AT3)  # the author logs what is shown now, then moves on
        self.assertEqual(e["was"], NEWER)
        res = quiet(cx.apply, self.root)
        self.assertEqual([x["n"] for x in res["applied"]], [2])
        self.assertEqual(cx.out_of_date(quiet(cx.report, self.root)), [])

    def test_adopting_a_studio_reading_into_the_log(self):
        self.add(NEW, AT1)
        quiet(cx.apply, self.root)
        self.studio_review(NEWER, "2026-12-01T15:06:00Z")
        canon = json.loads((self.root / "source/canonical.json").read_text(encoding="utf-8"))
        quiet(cx.rebuild_surfaces, self.root, canon, [PAGE], [])  # the Studio reading, rebuilt everywhere
        before = {n: (self.root / n).read_bytes() for n in ("site/data/j.json", "site/edition/p001.html")}
        e = cx.add(self.root, PIECE, LINE, NEWER, "studio", date="2026-12-01", at=AT3)
        self.assertEqual((e["was"], e["now"]), (NEW, NEWER))  # from the log's last reading to the one shown
        res = quiet(cx.apply, self.root)
        self.assertEqual([x["n"] for x in res["applied"]], [2])
        self.assertEqual(res["left"], [])
        self.assertEqual({n: (self.root / n).read_bytes() for n in before}, before)  # no text changed
        self.assertEqual(cx.load_source(self.root).shown(LINE), NEWER)
        self.assertEqual(cx.out_of_date(quiet(cx.report, self.root)), [])
        self.assertEqual(cx.check(self.root), [])

    def test_adopting_after_several_outside_reviews(self):
        self.add(NEW, AT1)                                     # A -> B, waiting
        self.studio_review("Synthetic outside C", "2026-12-01T15:01:00Z")
        self.add("Synthetic logged D", "2026-12-01T15:02:00Z")  # C -> D, waiting
        self.studio_review("Synthetic outside E", "2026-12-01T15:03:00Z")
        e = self.add("Synthetic outside E", "2026-12-01T15:04:00Z")  # adopt E
        self.assertEqual((e["was"], e["now"]), ("Synthetic logged D", "Synthetic outside E"))
        res = quiet(cx.apply, self.root)
        self.assertEqual(res["left"], [])
        self.assertEqual(cx.load_source(self.root).shown(LINE), "Synthetic outside E")
        rep = quiet(cx.report, self.root)
        self.assertEqual(cx.out_of_date(rep), [])

    def test_waiting_entry_superseded_by_a_change_outside_the_log(self):
        self.add(NEW, AT1)  # not applied yet
        self.studio_review(NEWER, "2026-12-01T15:06:00Z")
        rep = quiet(cx.report, self.root)
        self.assertTrue(any(r["surface"] == "source" and "do not start from" in r["detail"]
                            for r in rep["pieces"][PIECE]["stale"]))
        e = self.add("Synthetic test reading three", AT3)
        self.assertEqual(e["was"], NEWER)
        res = quiet(cx.apply, self.root)
        self.assertEqual([x["n"] for x in res["applied"]], [2])
        rep = quiet(cx.report, self.root)
        self.assertEqual(cx.out_of_date(rep), [])
        self.assertEqual(rep["pieces"][PIECE]["superseded"], [1])

    def test_entries_that_do_not_fit_are_left(self):
        log = log_of(entry(1, LINE, self.was, NEW, AT1), entry(2, LINE, "Something else", NEWER, AT2))
        cx.log_path(self.root, PIECE).write_bytes(cx.dump(log))
        self.assertEqual(cx.validate_all(self.root), [])
        res = quiet(cx.apply, self.root)
        self.assertEqual(res["applied"], [])
        self.assertEqual([x["line"] for x in res["left"]], [LINE])
        self.assertEqual(cx.out_of_date(quiet(cx.report, self.root)), [PIECE])

    def test_report_names_each_stale_surface(self):
        old = {n: (self.root / n).read_bytes() for n in ("site/data/j.json", "site/edition/p001.html",
                                                         "site/data/search.json", "source/prosody/diary1.json")}
        self.add(NEW, AT1)
        quiet(cx.apply, self.root)
        for name, raw in old.items():
            (self.root / name).write_bytes(raw)
        (self.root / "studio/data/review.json").unlink()  # a missing output is out of date too
        (self.root / "site/data/j.json").unlink()
        rep = quiet(cx.report, self.root)
        surfaces = {r["surface"] for r in rep["pieces"][PIECE]["stale"]}
        self.assertTrue({"reader", "edition", "search", "card"} <= surfaces, surfaces)
        self.assertTrue(any(r.get("file") == "studio/data/review.json" for r in rep["pieces"][PIECE]["stale"]))
        self.assertTrue(any(r.get("file") == "site/data/j.json" and r["detail"] == "missing"
                            for r in rep["pieces"][PIECE]["stale"]))
        rc, out, _ = cli(self.root, "report")
        self.assertEqual(rc, 1)
        self.assertNotIn(NEW, out)
        self.assertNotIn(self.was, out)
        quiet(cx.apply, self.root)  # repairs them
        self.assertEqual(cx.out_of_date(quiet(cx.report, self.root)), [])

    def test_applied_entries_cannot_be_removed(self):
        self.add(NEW, AT1)
        quiet(cx.apply, self.root)
        self.assertEqual(cx.validate_all(self.root), [])
        path = cx.log_path(self.root, PIECE)
        path.write_bytes(cx.dump(cx.new_log(PIECE)))  # emptied
        self.assertTrue(any("no longer in the log" in p for p in cx.validate_all(self.root)))
        self.assertTrue(cx.check(self.root))
        path.unlink()  # deleted
        self.assertTrue(any("missing" in p for p in cx.validate_all(self.root)))
        self.assertTrue(cx.check(self.root))

    def test_baseline_without_the_log_is_consistent(self):
        """The fixture's reset holds even once the repository has applied corrections of its own."""
        clean = {n: (self.root / n).read_bytes() for n in ("source/canonical.json", "site/data/j.json",
                                                         "site/edition/p001.html", "site/data/search.json")}
        self.add(NEW, AT1)
        quiet(cx.apply, self.root)
        unlogged(self.root)
        self.assertEqual(cx.validate_all(self.root), [])
        self.assertEqual(cx.check(self.root), [])
        self.assertEqual(cx.load_source(self.root).shown(LINE), self.was)
        self.assertEqual({n: (self.root / n).read_bytes() for n in clean}, clean)

    def test_check_py_step(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import check
        self.assertEqual(check.verify_corrections(self.root), [])
        self.add(NEW, AT1)
        self.assertTrue(check.verify_corrections(self.root))
        quiet(cx.apply, self.root)
        self.assertEqual(check.verify_corrections(self.root), [])
        log = cx.log_path(self.root, PIECE)
        log.write_text(log.read_text(encoding="utf-8").replace(NEW, "Edited afterwards"), encoding="utf-8")
        self.assertTrue(check.verify_corrections(self.root))

    def test_packages_caption_alt_and_card(self):
        import facsimile_post as fp
        db = self.root / "export"
        posts = self.root / "release" / "posts"
        # written for an empty posting log: the copy carries the repository's real one (#253)
        (self.root / "release" / "facsimile" / "posted.json").write_text('{"posted": {}}\n', encoding="utf-8")
        inp = fp.Inputs(self.root, db)
        open_dir = posts / "2026-12-02" / inp.vf(PAGE)
        quiet(fp.build, inp, PAGE, "2026-12-02", open_dir)
        posted_dir = posts / "2026-11-30" / inp.vf(PAGE)
        quiet(fp.build, inp, PAGE, "2026-11-30", posted_dir)
        (posted_dir / "POSTED").write_text("2026-11-30\n", encoding="utf-8")
        posted_before = {p.name: p.read_bytes() for p in posted_dir.iterdir()}
        card_before = json.loads((open_dir / "card.json").read_text(encoding="utf-8"))

        self.add(NEW, AT1)
        quiet(cx.apply, self.root)  # without --db: packages left as they are
        rep = quiet(cx.report, self.root, db, posts)
        rows = [r for r in rep["pieces"][PIECE]["stale"] if r["surface"] == "package"]
        self.assertEqual(sorted(r["file"] for r in rows), sorted([str(open_dir), str(posted_dir)]))
        self.assertTrue(any("never rebuilt" in r["detail"] for r in rows if r["file"] == str(posted_dir)))
        self.assertTrue(any(r["surface"] == "studio-export" for r in rep["pieces"][PIECE]["stale"]))

        res = quiet(cx.apply, self.root, db, posts)
        self.assertEqual([p["dir"] for p in res["packages"]["rebuilt"]], [str(open_dir)])
        self.assertEqual([p["dir"] for p in res["packages"]["posted"]], [str(posted_dir)])
        self.assertEqual({p.name: p.read_bytes() for p in posted_dir.iterdir()}, posted_before)
        card_after = json.loads((open_dir / "card.json").read_text(encoding="utf-8"))
        self.assertNotEqual(card_after["text"]["words"], card_before["text"]["words"])
        want = fp.page_texts(cx.package_inputs(self.root, db, json.loads(
            (self.root / "source/canonical.json").read_text(encoding="utf-8")), [LINE]), PAGE, "2026-12-02")
        for n in ("caption.txt", "alt.txt", "card.json"):
            self.assertEqual((open_dir / n).read_text(encoding="utf-8"), want[n])
        broken = posts / "2026-12-03" / inp.vf(PAGE)  # an interrupted build: files but no manifest
        broken.mkdir(parents=True)
        (broken / "caption.txt").write_text("partial\n", encoding="utf-8")
        self.assertEqual(quiet(cx.report, self.root, db, posts)["unreadable_packages"], [str(broken)])
        self.assertEqual(quiet(cx.apply, self.root, db, posts)["packages"]["unreadable"], [{"dir": str(broken)}])
        shutil.rmtree(broken)
        (open_dir / "gate.txt").unlink()  # an incomplete package is rebuilt even when its texts match
        self.assertTrue(any(r["file"] == str(open_dir) and "gate.txt" in r["detail"]
                            for r in quiet(cx.report, self.root, db, posts)["pieces"][PIECE]["stale"]))
        self.assertEqual([p["dir"] for p in quiet(cx.apply, self.root, db, posts)["packages"]["rebuilt"]], [str(open_dir)])
        self.assertTrue((open_dir / "gate.txt").is_file())
        rows = [r for r in quiet(cx.report, self.root, db, posts)["pieces"][PIECE]["stale"] if r["surface"] == "package"]
        self.assertEqual([r["file"] for r in rows], [str(posted_dir)])
        self.assertFalse(re.search(re.escape(NEW), (open_dir / "caption.txt").read_text(encoding="utf-8")))

    def test_a_range_only_posting_protects_its_package(self):
        db = self.root / "export"
        posts = self.root / "release" / "posts"
        (self.root / "release" / "facsimile" / "posted.json").write_text(
            json.dumps({"posted": {}, "posted_ranges": {PAGE: {"start": "2026-11-30", "end": "2026-12-02"}}}) + "\n",
            encoding="utf-8")
        import facsimile_post as fp
        inp = fp.Inputs(self.root, db)
        d = posts / "2026-12-01" / inp.vf(PAGE)
        quiet(fp.build, inp, PAGE, "2026-12-01", d)  # no POSTED marker: only the range says it went up
        before = {p.name: p.read_bytes() for p in d.iterdir()}
        self.add(NEW, AT1)
        res = quiet(cx.apply, self.root, db, posts)
        self.assertEqual(res["packages"]["rebuilt"], [])
        self.assertEqual([p["dir"] for p in res["packages"]["posted"]], [str(d)])
        self.assertEqual({p.name: p.read_bytes() for p in d.iterdir()}, before)


class ReportExitStatus(unittest.TestCase):
    """`report` fails when a package could not be read (Codex 4758863931 on #296): an
    interrupted build must not summarize as a clean, current result."""

    def run_report(self, rep):
        from unittest import mock
        out = io.StringIO()
        with mock.patch.object(cx, "report", return_value=rep), redirect_stdout(out):
            code = cx.main(["report"])
        return code, out.getvalue()

    def test_unreadable_package_fails_the_report(self):
        code, out = self.run_report({"pieces": {}, "problems": [], "unreadable_packages": ["posts/x/vf-0001"]})
        self.assertEqual(code, 1)
        self.assertIn("PACKAGE  posts/x/vf-0001", out)

    def test_clean_report_passes(self):
        code, out = self.run_report({"pieces": {}, "problems": [], "unreadable_packages": []})
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
