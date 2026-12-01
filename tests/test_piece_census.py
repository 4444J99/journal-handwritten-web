"""The piece census: how many complete poems the catalog holds (journal-handwritten-web #10)."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import piece_census as pc  # noqa: E402


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = pc.main(argv)
    return code, out.getvalue(), err.getvalue()


class RealCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = pc.load_items(pc.CATALOG)
        cls.c = pc.census(cls.items)

    def test_counts_match_the_recorded_catalog(self):
        # docs/plan.md "What exists": 126 pieces: 54 complete poems, 4 complete songs,
        # 42 drafts/fragments, 7 prose/letters, 19 note pieces
        g = {k: v["count"] for k, v in self.c["groups"].items()}
        self.assertEqual(g["complete-poems"], 54)
        self.assertEqual(g["complete-songs"], 4)
        self.assertEqual(g["drafts-fragments"], 42)
        self.assertEqual(g["prose-letters"], 7)
        self.assertEqual(g["note-pieces"], 19)
        self.assertEqual(g["unrecognised"], 0)
        self.assertEqual(self.c["pieces"], 126)

    def test_every_entry_in_exactly_one_group(self):
        ids = [i for v in self.c["groups"].values() for i in v["ids"]]
        self.assertEqual(sorted(ids), sorted(it["id"] for it in self.items))
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(self.c["entries"], len(self.items))

    def test_pieces_are_the_reader_pieces(self):
        j = json.loads((ROOT / "site/data/j.json").read_text())
        reader = {p["id"] for p in j["pieces"]}
        pieces = {i for g in pc.PIECE_GROUPS for i in self.c["groups"][g]["ids"]}
        self.assertEqual(pieces, reader)
        self.assertTrue(all(i.startswith("x-") for i in self.c["groups"]["non-piece-items"]["ids"]))

    def test_drafts_counted_once(self):
        several = [it for it in self.items if it["versions"] > 1
                   and pc.group_of(it["kind"], it["status"]) in pc.PIECE_GROUPS]
        self.assertEqual(self.c["pieces_with_several_versions"], len(several))
        self.assertGreater(len(several), 0)

    def test_no_poem_text_in_any_output(self):
        review = json.loads(pc.CATALOG.read_text())
        firsts = {it["first"] for it in review["items"] if isinstance(it.get("first"), str) and len(it["first"]) > 3}
        outputs = [run([])[1], run(["--json", "-"])[1]] + [run(["--list", g])[1] for g in pc.GROUPS]
        for text in outputs:
            for f in firsts:
                self.assertNotIn(f, text)


class Behaviour(unittest.TestCase):
    def catalog(self, items):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = Path(d.name) / "review.json"
        p.write_text(json.dumps({"items": items}))
        return p

    def test_grouping_rules(self):
        cases = {("poem", "complete"): "complete-poems", ("poem", "fragment"): "drafts-fragments",
                 ("song lyric", "complete"): "complete-songs", ("song lyric", "draft-only"): "drafts-fragments",
                 ("prose", "fragment"): "prose-letters", ("letter", "complete"): "prose-letters",
                 ("notes", "complete"): "note-pieces", ("other", ""): "non-piece-items",
                 ("drawing", "complete"): "unrecognised"}
        for (k, s), g in cases.items():
            self.assertEqual(pc.group_of(k, s), g, (k, s))

    def test_table_json_and_list(self):
        p = self.catalog([{"id": "p1", "kind": "poem", "status": "complete", "versions": [{}, {}]},
                          {"id": "p2", "kind": "poem", "status": "fragment", "versions": [{}]},
                          {"id": "x-a", "kind": "other", "status": "", "versions": [{}]}])
        code, out, _ = run(["--catalog", str(p)])
        self.assertEqual(code, 0)
        self.assertRegex(out, r"Complete poems\s+1\n")
        self.assertIn("3 entries, 2 pieces", out)
        self.assertNotIn("Unrecognised", out)
        code, out, _ = run(["--catalog", str(p), "--json", "-"])
        c = json.loads(out)
        self.assertEqual(c["pieces_with_several_versions"], 1)
        self.assertEqual(c["groups"]["drafts-fragments"]["ids"], ["p2"])
        self.assertEqual(run(["--catalog", str(p), "--list", "non-piece-items"])[1], "x-a\n")
        dest = Path(p.parent) / "out.json"
        self.assertEqual(run(["--catalog", str(p), "--json", str(dest)])[0], 0)
        self.assertEqual(json.loads(dest.read_text())["entries"], 3)

    def test_unrecognised_kind_is_shown(self):
        p = self.catalog([{"id": "q", "kind": "drawing", "status": "complete"}])
        self.assertIn("Unrecognised kind", run(["--catalog", str(p)])[1])

    def test_unreadable_catalog_stops(self):
        p = self.catalog([{"id": "a"}, {"id": "a"}])
        code, _, err = run(["--catalog", str(p)])
        self.assertEqual(code, 3)
        self.assertIn("twice", err)
        self.assertEqual(run(["--catalog", str(p.parent / "missing.json")])[0], 3)
        bad = p.parent / "bad.json"
        bad.write_text(json.dumps({"pages": []}))
        self.assertEqual(run(["--catalog", str(bad)])[0], 3)

    def test_usage(self):
        self.assertEqual(run(["--list", "nope"])[0], 64)
        self.assertEqual(run(["--json", "-", "--list", "note-pieces"])[0], 64)


if __name__ == "__main__":
    unittest.main()
