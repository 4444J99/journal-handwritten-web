"""Notebook map (journal-handwritten-web #285): every page in notebook order, from the repository's records."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import no_rulings  # noqa: E402
import facsimile_post as fp  # noqa: E402
import notebook_map as nm  # noqa: E402


def quiet(fn, *a, **k):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return fn(*a, **k)


def _w(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(doc, bytes):
        path.write_bytes(doc)
    else:
        path.write_text(json.dumps(doc), encoding="utf-8")


def page(pid, spread="right", k=None):
    return {"id": pid, "blockIds": [f"{pid}-0"],
            "reader": {"sp": {"k": k, "s": spread, "cb": None if spread == "whole spread" else [0, 0, 10, 10]}}}


def version(vid, piece, *pages):
    return {"id": vid, "pieceId": piece, "members": [{"pageId": p} for p in pages]}


def fixture(root: Path) -> Path:
    """Six pages: a1 released (posted), a2 flagged, a3 holding a public piece that runs onto a4,
    a4 a whole spread, a5 a scan identical to a2's, a6 holding a reserve piece and a flagged spread.
    a3 holds a copied passage (#409); every other line is a placeholder."""
    order = ["a1", "a2", "a3", "a4", "a5", "a6"]
    _w(root / "source" / "canonical.json", {
        "pages": [page("a1", k="f1.jpg"), page("a2"), page("a3"), page("a4", "whole spread"), page("a5"), page("a6")],
        "versions": [version("q1-a1", "q1", "a1"), version("q2-a2", "q2", "a2"), version("q3-a3", "q3", "a3", "a4"),
                     version("q0-a3", "q0", "a3"), version("q4-a5", "q4", "a5"), version("q5-a6", "q5", "a6")],
        "order": {"pages": order, "pieces": ["q0", "q1", "q2", "q3", "q4", "q5"]},
        "blocks": [{"id": f"{p}-0", "lineIds": [f"{p}-0-0"]} for p in order],
        "lines": [{"id": f"{p}-0-0", "originalText": "[[quoted passage: A Source; begins 'x']]" if p == "a3"
                   else "placeholder"} for p in order],
    })
    _w(root / "studio" / "data" / "review.json", {"flagged": [
        {"key": "vis-a2", "page": "a2", "spread": False},
        {"key": "vis-a6-spread", "page": "a6", "spread": True}]})
    _w(root / "site" / "data" / "ids.json", {"ids": {
        **{f"vf-{i + 1:04d}": {"kind": "page", "native": p} for i, p in enumerate(order)},
        "vf-0099": {"kind": "page", "native": "a1", "forward": "vf-0001"},
        "vf-s01": {"kind": "scan", "native": "f1.jpg"},
        "vf-1001": {"kind": "piece", "native": "q1"}}})
    _w(root / "site" / "data" / "pools.json", {"pools": {"q5": {"pool": "reserve"}, "q3": {"pool": "series"}}})
    _w(root / "site" / "data" / "cards.json", {"pages": {"a1": {}, "a3": {}}})
    _w(root / "release" / "facsimile" / "set-C.json", {"set": "C", "object": {"source": "C · notebook"}})
    _w(root / "release" / "facsimile" / "posted.json", {"posted": {"a1": "2026-12-01"}})
    _w(root / "release" / "public.json", {"pieces": ["q3"]})
    for p in order:
        _w(root / "site" / "img" / "p" / f"{p}.jpg", b"scan a2" if p in ("a2", "a5") else f"scan {p}".encode())
        _w(root / "site" / "img" / "m" / f"{p}.jpg", f"small {p}".encode())
    return root


def rows_by_page(root, posts=None):
    return {r["page"]: r for r in nm.notebook_rows(nm.Records(root), posts)}


class Repository(unittest.TestCase):
    def test_committed_map_is_current(self):
        self.assertEqual(quiet(nm.main, ["--check"]), 0, "run python3 tools/notebook_map.py --write")

    def test_deterministic(self):
        self.assertEqual(nm.build(ROOT), nm.build(ROOT))

    def test_every_page_once_in_notebook_order(self):
        rec = nm.Records(ROOT)
        rows = nm.notebook_rows(rec)
        self.assertEqual([r["page"] for r in rows], rec.order)
        self.assertEqual([r["n"] for r in rows], list(range(1, len(rec.order) + 1)))

    def test_record_gate_agrees_with_reader_facsimile_index(self):
        # the reader's index applies no ruling, so the two readings match when there is none, apart
        # from flagged pages the author has posted: the reader shows those with their scan
        with no_rulings.patch():
            rec = nm.Records(ROOT)
            rows = nm.notebook_rows(rec)
        up_flagged = set(rec.flagged) & {p for p, v in fp.posted_pages(ROOT).items() if not str(v).startswith("withdrawn")}
        self.assertTrue(up_flagged)
        self.assertEqual({r["page"] for r in rows if r["gate"] == "record pass"} | up_flagged,
                         {r["page"] for r in rows if r["package"] == "yes"})

    def test_standing_ruling_clears_the_record_gate_and_copied_pages(self):
        with no_rulings.patch():
            held = nm.notebook_rows(nm.Records(ROOT))
        rec = nm.Records(ROOT)
        rows = nm.notebook_rows(rec)
        passing = {r["page"] for r in rows if r["gate"] == "record pass"}
        package = {r["page"] for r in rows if r["package"] == "yes"}
        self.assertLessEqual(package, passing)
        # the ruling adds only flagged pages to the passing ones, and no page fails on people
        self.assertTrue(passing - package)
        self.assertLessEqual(passing - package, rec.flagged)
        self.assertEqual([r["page"] for r in rows if "people" in r["gate"]], [])
        was_held = [r["page"] for r in held if r["copied"] == "held"]
        self.assertTrue(was_held)
        self.assertEqual([r["page"] for r in rows if r["copied"] == "cleared"], was_held)
        self.assertEqual([r["page"] for r in rows if r["copied"] == "held"], [])

    def test_no_local_paths(self):
        for name, text in nm.build(ROOT).items():
            self.assertNotIn(str(ROOT), text, name)
            self.assertNotIn("/Volumes/", text, name)


class Fixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = fixture(Path(self._tmp.name))
        self.rows = rows_by_page(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def test_pieces_in_piece_order(self):
        self.assertEqual(self.rows["a3"]["pieces"], ["q0", "q3"])
        self.assertEqual(self.rows["a4"]["pieces"], ["q3"])

    def test_copied(self):
        self.assertEqual({p: r["copied"] for p, r in self.rows.items()},
                         {"a1": "", "a2": "", "a3": "held", "a4": "", "a5": "", "a6": ""})

    def test_flags(self):
        self.assertEqual(self.rows["a2"]["flagged"], ["page"])
        self.assertEqual(self.rows["a6"]["flagged"], ["spread"])
        self.assertEqual(self.rows["a1"]["flagged"], [])

    def test_record_gate(self):
        r = self.rows
        self.assertEqual(r["a1"]["gate"], "record pass")
        self.assertEqual(r["a2"]["gate"], "record fail: exposure, people")  # identical scan, flagged
        self.assertEqual(r["a4"]["gate"], "record fail: exposure")  # whole spread
        self.assertEqual(r["a5"]["gate"], "record fail: exposure")  # identical scan
        self.assertEqual(r["a6"]["gate"], "record fail: exposure, people")  # reserve piece, flagged spread
        self.assertEqual(r["a3"]["gate"], "record pass")

    def test_standing_ruling_in_the_tree_clears_the_holds(self):
        entry = {"date": "2026-12-01", "source": "fixture"}
        _w(self.root / "release" / "facsimile" / "rulings.json", {
            "schema": nm.gate.RULINGS_SCHEMA,
            "flagged_all": {**entry, "choice": "public"}, "quoted_all": {**entry, "choice": "post"}})
        rows = rows_by_page(self.root)
        self.assertEqual(rows["a3"]["copied"], "cleared")
        self.assertEqual(rows["a2"]["flagged"], ["page"])
        self.assertNotIn("people", rows["a2"]["gate"])

    def test_package_from_cards(self):
        self.assertEqual({p for p, r in self.rows.items() if r["package"] == "yes"}, {"a1", "a3"})

    def test_released_only_from_the_release_records(self):
        r = self.rows
        self.assertEqual(r["a1"]["released"], ["posted 2026-12-01"])
        self.assertEqual(r["a3"]["released"], ["public: q3"])
        self.assertEqual(r["a4"]["released"], ["public: q3"])
        for p in ("a2", "a5", "a6"):
            self.assertEqual(r[p]["released"], [], p)

    def test_public_piece_releases_only_its_top_version(self):
        # q3's stack is [an earlier draft on a5, the top on a3-a4]: post_poem
        # publishes reader.top, so a5 carries no release.
        path = self.root / "source" / "canonical.json"
        canon = json.loads(path.read_text(encoding="utf-8"))
        canon["versions"].append(version("q3-a5", "q3", "a5"))
        canon["pieces"] = [{"id": "q3", "versionIds": ["q3-a5", "q3-a3"], "reader": {"id": "q3", "top": 1}}]
        _w(path, canon)
        r = rows_by_page(self.root)
        self.assertEqual(r["a3"]["released"], ["public: q3"])
        self.assertEqual(r["a4"]["released"], ["public: q3"])
        self.assertEqual(r["a5"]["released"], [])

    def test_public_pages_are_counted_per_piece(self):
        # q3's draft sits on a5 with q4's published version: a5 is public for q4 only.
        path = self.root / "source" / "canonical.json"
        canon = json.loads(path.read_text(encoding="utf-8"))
        canon["versions"].append(version("q3-a5", "q3", "a5"))
        canon["pieces"] = [{"id": "q3", "versionIds": ["q3-a5", "q3-a3"], "reader": {"id": "q3", "top": 1}},
                           {"id": "q4", "versionIds": ["q4-a5"], "reader": {"id": "q4", "top": 0}}]
        _w(path, canon)
        _w(self.root / "release" / "public.json", {"pieces": ["q3", "q4"]})
        r = rows_by_page(self.root)
        self.assertEqual(r["a5"]["released"], ["public: q4"])
        self.assertEqual(r["a3"]["released"], ["public: q3"])

    def test_thumbnails_only_for_released_pages(self):
        self.assertEqual({p for p, r in self.rows.items() if r["thumb"]}, {"a1", "a3", "a4"})
        md = nm.build(self.root)["C.md"]
        self.assertIn('<img src="../../site/img/m/a1.jpg" width="60" alt="vf-0001">', md)
        for p in ("a2", "a5", "a6"):
            self.assertNotIn(f"img/m/{p}.jpg", md)
        (self.root / "site" / "img" / "m" / "a1.jpg").unlink()
        self.assertFalse(rows_by_page(self.root)["a1"]["thumb"])

    def test_release_list_changes_follow(self):
        # #293: a corrected day is shown; a withdrawn page reads `withdrawn D`, has no thumbnail, is not released
        _w(self.root / "release" / "facsimile" / "posted.json", {"posted": {"a1": "2026-12-01", "a3": "2026-12-02"}, "changes": [
            {"op": "date-corrected", "page": "a1", "was": "2026-12-01", "date": "2026-11-30", "recorded": "2026-12-03"},
            {"op": "withdrawn", "page": "a3", "date": "2026-12-04", "reason": None, "recorded": "2026-12-04"}]})
        r = rows_by_page(self.root)
        self.assertEqual(r["a1"]["released"], ["posted 2026-11-30"])
        self.assertEqual(r["a3"]["released"], ["public: q3"])
        self.assertEqual(r["a3"]["withdrawn"], "2026-12-04")
        self.assertIsNone(r["a1"]["withdrawn"])
        md = nm.build(self.root)["C.md"]
        self.assertIn("| posted 2026-11-30 |", md)
        self.assertIn("public: q3; withdrawn 2026-12-04 |", md)

    def test_unreleased_and_flagged_pages_carry_no_release_or_image(self):
        md = nm.build(self.root)["C.md"]
        rows = [ln for ln in md.splitlines() if ln.startswith("| ") and "`a" in ln]
        self.assertEqual(len(rows), 6)
        for ln in rows:
            cells = [c.strip() for c in ln.strip("|").split("|")]
            if cells[1] in ("`a2`", "`a5`", "`a6`"):
                self.assertEqual(cells[9:], ["", ""], ln)

    def test_index_counts(self):
        idx = nm.build(self.root)["README.md"]
        self.assertIn("| [C](C.md) | C · notebook | 6 | 6 | 2 | 1 | 2 | 2 | 3 |", idx)
        self.assertIn("../release-daily.md", idx)

    def test_deterministic_bytes(self):
        a = nm.build(self.root)
        b = nm.build(self.root)
        self.assertEqual(a, b)

    def test_permanent_id_ignores_forwards(self):
        self.assertEqual(self.rows["a1"]["id"], "vf-0001")
        self.assertEqual(self.rows["a1"]["scan"], "vf-s01 · right")
        self.assertEqual(self.rows["a2"]["scan"], "")  # no scan recorded

    def test_page_without_permanent_id_refused(self):
        ids = json.loads((self.root / "site" / "data" / "ids.json").read_text())
        del ids["ids"]["vf-0003"]
        _w(self.root / "site" / "data" / "ids.json", ids)
        with self.assertRaises(nm.MapError):
            nm.build(self.root)

    def test_two_notebooks_without_page_record_refused(self):
        _w(self.root / "release" / "facsimile" / "set-N.json", {"set": "N"})
        with self.assertRaises(nm.MapError):
            nm.Records(self.root)
        self.assertEqual(quiet(nm.main, ["--root", str(self.root)]), 2)

    def test_no_notebook_refused(self):
        (self.root / "release" / "facsimile" / "set-C.json").unlink()
        with self.assertRaises(nm.MapError):
            nm.Records(self.root)

    def test_optional_records_absent(self):
        for rel in ("site/data/pools.json", "site/data/cards.json", "release/facsimile/posted.json",
                    "release/public.json"):
            (self.root / rel).unlink()
        rows = rows_by_page(self.root)
        self.assertTrue(all(r["released"] == [] and r["package"] == "no" for r in rows.values()))


class Posts(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root = fixture(base / "repo")
        self.posts = base / "posts"
        self.out = base / "map"

    def tearDown(self):
        self._tmp.cleanup()

    def package(self, date, vf, results, posted=False):
        d = self.posts / date / vf
        d.mkdir(parents=True)
        lines = [f"{i + 1} {n:<9} {'PASS' if ok else 'FAIL'}  detail" for i, (n, ok) in enumerate(results)]
        if lines:
            (d / "gate.txt").write_text("\n".join(lines) + "\n")
        if posted:
            (d / "POSTED").write_text(date)
        return d

    def test_gate_and_package_from_newest_folder(self):
        names = ["exposure", "people", "metadata", "caption"]
        self.package("2026-12-01", "vf-0003", [(n, n != "metadata") for n in names])
        self.package("2026-12-02", "vf-0003", [(n, True) for n in names])
        self.package("2026-12-02", "vf-0002", [(n, n != "people") for n in names], posted=True)
        self.package("2026-12-03", "vf-0005", [])
        (self.posts / "_superseded" / "2026-12-04" / "2026-12-01" / "vf-0006").mkdir(parents=True)
        rows = rows_by_page(self.root, self.posts)
        self.assertEqual((rows["a3"]["gate"], rows["a3"]["package"]), ("pass", "2026-12-02"))
        self.assertEqual(rows["a2"]["gate"], "fail: people")
        self.assertEqual(rows["a2"]["released"], ["marked posted"])
        self.assertEqual(rows["a5"]["gate"], "unknown (no gate.txt)")
        self.assertEqual((rows["a6"]["gate"], rows["a6"]["package"]), ("unknown (no package)", "no"))
        self.assertEqual(rows["a1"]["released"], ["posted 2026-12-01"])

    def test_incomplete_gate_txt(self):
        d = self.package("2026-12-01", "vf-0003", [("exposure", True)])
        self.assertEqual(nm.package_gate(d), "unknown (gate.txt incomplete)")

    def test_cli_out_with_posts(self):
        self.package("2026-12-01", "vf-0001", [(n, True) for n in ("exposure", "people", "metadata", "caption")])
        rc = quiet(nm.main, ["--root", str(self.root), "--out", str(self.out), "--posts", str(self.posts)])
        self.assertEqual(rc, 0)
        md = (self.out / "C.md").read_text()
        self.assertIn("| 1 | `a1` | vf-0001 | vf-s01 · right | q1 |  |  | pass | 2026-12-01 | posted 2026-12-01 |", md)
        self.assertNotIn(str(self.posts), md)
        self.assertFalse((self.root / "docs" / "notebooks").exists())

    def test_posts_usage(self):
        r = str(self.root)
        self.posts.mkdir()
        self.assertEqual(quiet(nm.main, ["--root", r, "--posts", str(self.posts)]), 64)
        self.assertEqual(quiet(nm.main, ["--root", r, "--check", "--out", str(self.out), "--posts", str(self.posts)]), 64)
        self.assertEqual(quiet(nm.main, ["--root", r, "--out", str(self.root / "docs" / "notebooks"),
                                         "--posts", str(self.posts)]), 64)
        self.assertEqual(quiet(nm.main, ["--root", r, "--out", str(self.out), "--posts", str(self.out / "nope")]), 64)


class Cli(unittest.TestCase):
    def test_write_check_and_stale(self):
        with tempfile.TemporaryDirectory() as d:
            root = fixture(Path(d))
            out = root / "docs" / "notebooks"
            out.mkdir(parents=True)
            (out / "Z.md").write_text("stale")
            self.assertEqual(quiet(nm.main, ["--root", str(root), "--check"]), 1)
            self.assertEqual(quiet(nm.main, ["--root", str(root), "--write"]), 0)
            self.assertFalse((out / "Z.md").exists())
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["C.md", "README.md"])
            self.assertEqual(quiet(nm.main, ["--root", str(root), "--check"]), 0)
            _w(root / "release" / "facsimile" / "posted.json", {"posted": {"a1": "2026-12-01", "a3": "2026-12-02"}})
            self.assertEqual(quiet(nm.main, ["--root", str(root), "--check"]), 1)

    def test_check_problems(self):
        with tempfile.TemporaryDirectory() as d:
            root = fixture(Path(d))
            self.assertEqual(quiet(nm.main, ["--root", str(root), "--write"]), 0)
            self.assertEqual(nm.check(root), [])
            (root / "docs" / "notebooks" / "C.md").write_text("edited")
            (root / "docs" / "notebooks" / "Z.md").write_text("stale")
            problems = nm.check(root)
            self.assertEqual(len(problems), 2)
            self.assertIn("C.md is stale", problems[0])
            self.assertIn("Z.md is not generated", problems[1])
            _w(root / "release" / "facsimile" / "set-N.json", {"set": "N"})
            self.assertIn("cannot build", nm.check(root)[0])

    def test_usage(self):
        self.assertEqual(quiet(nm.main, ["--write", "--check"]), 64)
        self.assertEqual(quiet(nm.main, ["--help"]), 0)


if __name__ == "__main__":
    unittest.main()
