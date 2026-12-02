"""Progress toward 100 full poems, earlier versions kept behind the newest (journal-handwritten-web #63)."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import hundred_goal as hg  # noqa: E402


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = hg.main(argv)
    return code, out.getvalue(), err.getvalue()


def write(path, doc):
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def fixture(tmp, pieces):
    """pieces: [(id, kind, status, [(version id, [(page id, origin)])])]"""
    items, pages, versions, canon_pieces, seen = [], {}, [], [], set()
    for pid, kind, status, vs in pieces:
        items.append({"id": pid, "kind": kind, "status": status, "first": "",
                      "versions": [{"page": pg[0][0], "blocks": [0]} for _, pg in vs]})
        for vid, members in vs:
            for page, origin in members:
                pages[page] = origin
            versions.append({"id": vid, "pieceId": pid, "members": [{"pageId": p, "blockIds": [p + "-b"]} for p, _ in members]})
        canon_pieces.append({"id": pid, "versionIds": [v for v, _ in vs],
                             "reader": {"id": pid, "st": list(reversed(range(len(vs))))}})
    catalog = write(tmp / "review.json", {"items": items})
    canonical = write(tmp / "canonical.json", {"pages": [{"id": p, "origin": o} for p, o in pages.items()],
                                               "versions": versions, "pieces": canon_pieces})
    return ["--catalog", str(catalog), "--canonical", str(canonical)]


J, L = hg.JOURNAL_ORIGIN, "author-supplied-photo-awaiting-review"


class RealData(unittest.TestCase):
    def test_counts_match_the_recorded_catalog(self):
        r = hg.build()
        # #63: 54 complete, so 46 more needed; nothing has been revised or newly written yet
        self.assertEqual(r["full_poems"], 54)
        self.assertEqual(r["still_needed"], 46)
        self.assertEqual(r["groups"]["full-journal"]["count"], 54)
        self.assertEqual(r["groups"]["journal-fragments"]["count"], 38)
        self.assertEqual(r["complete_song_lyrics_not_counted"], 4)
        self.assertEqual(r["layer_problems"], [])

    def test_report_never_carries_poem_text(self):
        firsts = {i["id"]: i.get("first") for i in json.loads(hg.CATALOG.read_text())["items"]}
        text = json.dumps(hg.build())
        for first in firsts.values():
            if first and len(first) > 12:
                self.assertNotIn(first, text)

    def test_a_staged_new_version_moves_a_fragment_into_revision(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        import source_foundation as sf
        source = json.loads(hg.CANONICAL.read_text())
        catalog = json.loads(hg.CATALOG.read_text())
        fragment = next(i["id"] for i in catalog["items"] if i["kind"] == "poem" and i["status"] == "fragment")
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            photo = tmp / "synthetic.jpg"
            Image.new("RGB", (64, 48), (200, 200, 200)).save(photo, "JPEG")
            desc = {"pieceId": fragment, "versionId": fragment + "-goal-test-0", "pageId": "goal-test-page",
                    "blockId": "goal-test-block", "lineId": "goal-test-line", "fixture": True}
            staged, _ = sf.stage_photo(source, desc, photo)
            canon = write(tmp / "canonical.json", staged)
            code, out, _ = run(["--catalog", str(hg.CATALOG), "--canonical", str(canon), "--list", "revising-fragments"])
            self.assertEqual(code, 0)
            self.assertEqual(out.split(), [fragment])
            r = hg.build(hg.CATALOG, canon)
            self.assertEqual(r["groups"]["journal-fragments"]["count"], 37)
            self.assertEqual(r["full_poems"], 54)


    def test_a_staged_new_poem_counts_as_new_in_progress(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        import source_foundation as sf
        source = json.loads(hg.CANONICAL.read_text())
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            photo = tmp / "synthetic.jpg"
            Image.new("RGB", (64, 48), (200, 200, 200)).save(photo, "JPEG")
            desc = {"pieceId": "goal-test-new", "versionId": "goal-test-new-0", "pageId": "goal-test-new-page",
                    "blockId": "goal-test-new-block", "lineId": "goal-test-new-line", "fixture": True,
                    "newPiece": True, "kind": "poem"}
            staged, _ = sf.stage_photo(source, desc, photo)
            canon = write(tmp / "canonical.json", staged)
            catalog = write(tmp / "review.json", {"items": staged["studio"]["items"]})
            r = hg.build(catalog, canon)
            self.assertEqual(r["groups"]["new-in-progress"]["ids"], ["goal-test-new"])
            self.assertEqual(r["full_poems"], 54)
            self.assertEqual(r["layer_problems"], [])

class Groups(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.tmp = Path(self._d.name)

    def tearDown(self):
        self._d.cleanup()

    def test_every_group_and_the_goal_arithmetic(self):
        args = fixture(self.tmp, [
            ("a", "poem", "complete", [("a0", [("j1", J)])]),
            ("b", "poem", "complete", [("b0", [("n1", L)])]),
            ("c", "poem", "fragment", [("c0", [("j2", J)]), ("c1", [("n2", L)])]),
            ("d", "poem", "fragment", [("d0", [("j3", J)])]),
            ("e", "poem", "draft-only", [("e0", [("n3", L)])]),
            ("s", "song lyric", "complete", [("s0", [("j4", J)])]),
            ("x", "notes", "complete", [("x0", [("j5", J)])]),
        ])
        code, out, _ = run(args + ["--json", "-"])
        self.assertEqual(code, 0)
        r = json.loads(out)
        self.assertEqual({g: v["ids"] for g, v in r["groups"].items()}, {
            "full-journal": ["a"], "full-new": ["b"], "revising-fragments": ["c"],
            "journal-fragments": ["d"], "new-in-progress": ["e"]})
        self.assertEqual(r["full_poems"], 2)
        self.assertEqual(r["still_needed"], 98)
        self.assertEqual(r["complete_song_lyrics_not_counted"], 1)

    def test_still_needed_never_goes_below_zero(self):
        args = fixture(self.tmp, [(f"p{i}", "poem", "complete", [(f"v{i}", [(f"j{i}", J)])]) for i in range(105)])
        code, out, _ = run(args + ["--json", "-"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["still_needed"], 0)

    def test_a_later_version_below_the_journal_page_fails_the_layer_check(self):
        args = fixture(self.tmp, [("c", "poem", "fragment", [("c1", [("n2", L)]), ("c0", [("j2", J)])])])
        code, out, _ = run(args)
        self.assertEqual(code, hg.EXIT_LAYERS)
        self.assertIn("c: a later version sits below a journal version", out)

    def test_layer_check_uses_reader_stack_not_version_chronology(self):
        args = fixture(self.tmp, [("c", "poem", "fragment", [("c0", [("j2", J)]), ("c1", [("n2", L)])])])
        doc = json.loads(Path(args[3]).read_text())
        doc["pieces"][0]["reader"]["st"] = [0, 1]  # journal displayed above the revision
        write(Path(args[3]), doc)
        code, out, _ = run(args)
        self.assertEqual(code, hg.EXIT_LAYERS)
        self.assertIn("c: a later version sits below a journal version", out)

    def test_boolean_stack_indices_are_refused(self):
        args = fixture(self.tmp, [("c", "poem", "fragment", [("c0", [("j2", J)]), ("c1", [("n2", L)])])])
        doc = json.loads(Path(args[3]).read_text())
        doc["pieces"][0]["reader"]["st"] = [False, True]
        write(Path(args[3]), doc)
        with self.assertRaises(hg.Stop):
            hg.load_layers(Path(args[3]))

    def test_without_reader_stack_layers_are_chronological(self):
        args = fixture(self.tmp, [("c", "poem", "fragment", [("c0", [("j2", J)]), ("c1", [("n2", L)])])])
        doc = json.loads(Path(args[3]).read_text())
        del doc["pieces"][0]["reader"]["st"]
        write(Path(args[3]), doc)
        self.assertEqual(hg.load_layers(Path(args[3])), {"c": ["journal", "later"]})
        code, out, _ = run(args)
        self.assertNotIn("a later version sits below a journal version", out)

    def test_a_lost_journal_layer_fails_the_layer_check(self):
        args = fixture(self.tmp, [("c", "poem", "fragment", [("c1", [("n2", L)])]), ("k", "poem", "complete", [("k0", [("j2", J)])])])
        # the catalog still lists the journal page j2 for c, but its stack holds only the later version
        cat = json.loads(Path(args[1]).read_text())
        cat["items"][0]["versions"].insert(0, {"page": "j2", "blocks": [0]})
        write(Path(args[1]), cat)
        code, out, _ = run(args)
        self.assertEqual(code, hg.EXIT_LAYERS)
        self.assertIn("c: the journal version is no longer in the stack", out)

    def test_list_prints_ids_only(self):
        args = fixture(self.tmp, [("a", "poem", "complete", [("a0", [("j1", J)])])])
        code, out, _ = run(args + ["--list", "full-journal"])
        self.assertEqual((code, out), (0, "a\n"))

    def test_unreadable_input_stops(self):
        (self.tmp / "review.json").write_text("{", encoding="utf-8")
        code, _, err = run(["--catalog", str(self.tmp / "review.json")])
        self.assertEqual(code, hg.EXIT_STOP)
        self.assertIn("cannot read review.json", err)

    def test_bad_usage(self):
        self.assertEqual(run(["--list", "nope"])[0], hg.EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
