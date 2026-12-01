"""Cut-up version model + public-build provenance gate (journal-handwritten-web #55).

Synthetic fixtures only, reusing the private-repository and studio-export
builders from tests/test_post_poem.py: invented three-line pieces and
8-pixel jpgs. No real poem text.
Run from anywhere:  python3 -m unittest discover -s tests -v

The pool definition is #65's: every non-Series pool — reserve, archive,
unsorted (no release document), unknown (a non-exact pool value) — is
withheld. The plan forbids the Release warning and the build-time stop
drifting into two definitions of Reserve; both use pool_of()'s
exact-value rule and refuse all four.
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
TOOLS = TESTS.parent / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TESTS))
import build_public  # noqa: E402
import cut_up  # noqa: E402
import post_poem  # noqa: E402
from unittest import mock  # noqa: E402
from test_post_poem import Base, make_private, ready_db  # noqa: E402


def _sentinel_out(root):
    out = root / "out"
    out.mkdir(parents=True, exist_ok=True)
    (out / "previous-output").write_bytes(b"keep the last successful build")
    return out


# Pages for flatten_lines / validate_version: one block of three lines each.
PAGES = {pg: {"B": [{"L": ["a", "b", "c"]}]} for pg in ("pg2", "pg3", "diary54")}


def _cut_version(src, method="cut-up"):
    return {"id": "p001-1", "s": "j", "d": None,
            "P": [["pg2", [0]]], "method": method, "src": src}


class CutUpModelTests(unittest.TestCase):
    def test_method_defaults_to_original_and_unknown_raises(self):
        self.assertEqual(cut_up.version_method({"id": "v"}), "original")
        for m in ("original", "cut-up", "erasure"):
            self.assertEqual(cut_up.version_method({"id": "v", "method": m}), m)
        with self.assertRaises(ValueError):
            cut_up.version_method({"id": "v", "method": "remix"})

    def test_flatten_lines_in_p_order(self):
        v = {"P": [["pg2", [0]], ["pg3", [0]]]}
        self.assertEqual(cut_up.flatten_lines(v),
                         [("pg2", 0), ("pg3", 0)])
        self.assertEqual(cut_up.flatten_lines(v, PAGES),
                         [("pg2", 0, 0), ("pg2", 0, 1), ("pg2", 0, 2),
                          ("pg3", 0, 0), ("pg3", 0, 1), ("pg3", 0, 2)])

    def test_validate_rejects_src_on_original_bad_entries_and_wrong_length(self):
        with self.assertRaises(ValueError):
            cut_up.validate_version(_cut_version([None] * 3, method="original"))
        with self.assertRaises(ValueError):
            cut_up.validate_version({**_cut_version([None] * 3), "src": "nope"})
        for bad in ({"piece": "p006"}, {"piece": "p006", "line": 0, "extra": 1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cut_up.validate_version(_cut_version([bad, None, None]))
        with self.assertRaises(ValueError):
            cut_up.validate_version(_cut_version([None] * 2), PAGES)
        self.assertEqual(cut_up.validate_version(_cut_version([None] * 3), PAGES), "cut-up")

    def test_reserve_sources_flags_every_non_series_pool(self):
        pools = {"p006": "reserve", "p004": "archive", "p007": "unsorted",
                 "p008": "unknown", "p003": "series"}
        v = {"id": "p001-1", "P": [["pg2", [0]], ["pg3", [0]]], "method": "cut-up",
             "src": [{"piece": "p006", "line": "diary54-0-0"},
                     {"piece": "p004", "line": "pg1-2-0"},
                     {"piece": "p007", "line": "pg5-0-0"},
                     {"piece": "p008", "line": "pg5-1-0"},
                     {"piece": "p003", "line": "pg3-0-0"},
                     None]}
        bad = cut_up.reserve_sources(v, lambda pid: pools[pid], PAGES)
        self.assertEqual([b["pool"] for b in bad],
                         ["reserve", "archive", "unsorted", "unknown"])
        self.assertEqual([b["src"]["piece"] for b in bad],
                         ["p006", "p004", "p007", "p008"])

    def test_reserve_sources_passes_series_and_own_lines(self):
        v = _cut_version([{"piece": "p003", "line": "pg3-0-0"}, None, None])
        self.assertEqual(cut_up.reserve_sources(v, lambda pid: "series", PAGES), [])
        self.assertEqual(cut_up.reserve_sources({"id": "v"}, lambda pid: "reserve"), [])

    def test_cut_up_record_requires_parallel_src(self):
        with self.assertRaises(ValueError):
            cut_up.cut_up_record("p001", ["a"], [None, None])
        rec = cut_up.cut_up_record("p001", ["pg2-0-0"], [None], at="2026-11-25T00:00:00Z",
                                   method="erasure", source_version="p001-0")
        self.assertEqual(rec["method"], "erasure")
        self.assertEqual(rec["sourceVersion"], "p001-0")
        self.assertNotIn("sourceVersion",
                         cut_up.cut_up_record("p001", ["pg2-0-0"], [None]))


# Shared vectors: the same seeds and expected orders are pinned in
# tests/test_cut_up.mjs, so the studio's Shuffle and this module can never
# drift into two generators.
SHUFFLE_VECTORS = [
    (17, [2, 5, 7, 9, 3, 0, 8, 4, 1, 6]),
    (4294967295, [3, 0, 9, 4, 2, 7, 6, 5, 1, 8]),
]
SRC_LINES = ["pg2-0-0", "pg2-0-1", "pg2-0-2"]


class CutUpOrderTests(unittest.TestCase):
    """#54: the record says whether the order came from chance or the hand."""

    def test_shuffle_matches_the_shared_vectors(self):
        for seed, expected in SHUFFLE_VECTORS:
            self.assertEqual(cut_up.shuffle_order(range(10), seed), expected)
        self.assertEqual(cut_up.shuffle_order(["a", "b", "c"], 0), ["b", "c", "a"])

    def test_shuffle_rejects_bad_seeds(self):
        for seed in (-1, 2 ** 32, 1.5, True, "17", None):
            with self.assertRaises(ValueError):
                cut_up.shuffle_order([1, 2], seed)

    def test_mode_for_each_kind_of_order(self):
        self.assertEqual(cut_up.order_mode([]), "as-written")
        self.assertEqual(cut_up.order_mode([{"op": "shuffle", "seed": 1}]), "chance")
        self.assertEqual(cut_up.order_mode([{"op": "move", "from": 0, "to": 1}]), "hand")
        self.assertEqual(cut_up.order_mode([{"op": "shuffle", "seed": 1},
                                            {"op": "move", "from": 0, "to": 1}]), "mixed")

    def test_replay_moves_and_rejects_bad_steps(self):
        self.assertEqual(cut_up.replay_order(SRC_LINES, [{"op": "move", "from": 2, "to": 0}]),
                         ["pg2-0-2", "pg2-0-0", "pg2-0-1"])
        for bad in ({"op": "move", "from": 3, "to": 0}, {"op": "move", "from": 0},
                    {"op": "move", "from": True, "to": 0}, {"op": "shuffle"},
                    {"op": "shuffle", "seed": 1, "extra": 2}, {"op": "remix"}, "shuffle"):
            with self.assertRaises(ValueError):
                cut_up.replay_order(SRC_LINES, [bad])

    def test_record_carries_a_replayable_order_with_struck_lines_dropped(self):
        steps = [{"op": "shuffle", "seed": 0}, {"op": "move", "from": 0, "to": 2}]
        full = cut_up.replay_order(SRC_LINES, steps)
        kept = [x for x in full if x != "pg2-0-1"]  # one line struck
        rec = cut_up.cut_up_record("p001", kept, [None] * len(kept),
                                   order={"source": SRC_LINES, "steps": steps})
        self.assertEqual(rec["order"], {"mode": "mixed", "source": SRC_LINES, "steps": steps})
        self.assertEqual(cut_up.check_order(rec), "mixed")
        self.assertIsNot(rec["order"]["steps"][0], steps[0])

    def test_record_refuses_an_order_that_does_not_replay(self):
        with self.assertRaises(ValueError):
            cut_up.cut_up_record("p001", ["pg2-0-1", "pg2-0-0"], [None, None],
                                 order={"source": SRC_LINES, "steps": []})

    def test_check_order_on_saved_records(self):
        self.assertIsNone(cut_up.check_order({"lines": SRC_LINES}))
        good = {"lines": SRC_LINES, "order": {"mode": "as-written", "source": SRC_LINES, "steps": []}}
        self.assertEqual(cut_up.check_order(good), "as-written")
        for order in ({"mode": "chance", "source": SRC_LINES, "steps": []},
                      {"mode": "luck", "source": SRC_LINES, "steps": []},
                      {"mode": "as-written", "source": SRC_LINES},
                      "chance"):
            with self.assertRaises(ValueError):
                cut_up.check_order({"lines": SRC_LINES, "order": order})


class CrossPieceSourceTests(unittest.TestCase):
    """A Cut-tab save that draws lines in from another piece."""

    OWNERS = {"pg2-0-0": "p001", "pg2-0-1": "p001", "pg3-0-0": "p003"}

    def test_own_lines_get_none_and_drawn_lines_name_their_source(self):
        src = cut_up.sources_for(["pg2-0-0", "pg3-0-0", "pg2-0-1"], "p001", self.OWNERS.get)
        self.assertEqual(src, [None, {"piece": "p003", "line": "pg3-0-0"}, None])

    def test_unknown_line_refuses(self):
        with self.assertRaisesRegex(ValueError, "no known piece"):
            cut_up.sources_for(["zz-0-0"], "p001", self.OWNERS.get)

    def test_erasure_refuses_drawn_lines_but_accepts_own(self):
        with self.assertRaisesRegex(ValueError, "erasure keeps only"):
            cut_up.sources_for(["pg2-0-0", "pg3-0-0"], "p001", self.OWNERS.get, "erasure")
        self.assertEqual(cut_up.sources_for(["pg2-0-1"], "p001", self.OWNERS.get, "erasure"), [None])

    def test_draw_and_remove_steps_replay_and_check(self):
        src_lines = ["pg2-0-0", "pg2-0-1", "pg2-0-2"]
        steps = [{"op": "draw", "line": "pg3-0-0"}, {"op": "move", "from": 3, "to": 0},
                 {"op": "draw", "line": "pg3-0-1"}, {"op": "remove", "at": 4}]
        self.assertEqual(cut_up.replay_order(src_lines, steps),
                         ["pg3-0-0", "pg2-0-0", "pg2-0-1", "pg2-0-2"])
        self.assertEqual(cut_up.order_mode(steps), "hand")
        self.assertEqual(cut_up.order_mode([{"op": "draw", "line": "x"}]), "as-written")
        kept = ["pg3-0-0", "pg2-0-0", "pg2-0-2"]
        rec = cut_up.cut_up_record("p001", kept, cut_up.sources_for(kept, "p001", lambda i: self.OWNERS.get(i, "p001")),
                                   order=cut_up.order_record(src_lines, steps, kept))
        self.assertEqual(cut_up.check_order(rec), "hand")
        for bad in ({"op": "draw", "line": "pg2-0-0"}, {"op": "draw", "line": ""}, {"op": "draw"},
                    {"op": "remove", "at": 3}, {"op": "remove", "at": -1}):
            with self.assertRaises(ValueError):
                cut_up.replay_order(src_lines, [bad])

    def test_drawn_record_validates_and_feeds_the_reserve_check(self):
        lines = ["pg2-0-0", "pg3-0-0"]
        src = cut_up.sources_for(lines, "p001", self.OWNERS.get)
        rec = cut_up.cut_up_record("p001", lines, src)
        self.assertEqual(rec["src"][1], {"piece": "p003", "line": "pg3-0-0"})
        version = {"id": "v", "method": "cut-up", "src": rec["src"]}
        self.assertEqual(cut_up.reserve_sources(version, lambda pid: "series"), [])
        self.assertEqual([b["pool"] for b in cut_up.reserve_sources(version, lambda pid: "reserve")],
                         ["reserve"])


class NotesVersionMapTopTests(unittest.TestCase):
    """F13: the derived map carries each piece's `top` index (not always the last V entry)."""

    def test_checked_in_map_top_matches_j_json_for_every_piece(self):
        repo = TESTS.parent
        j = json.loads((repo / "site" / "data" / "j.json").read_text())
        m = json.loads((repo / "studio" / "data" / "notes-versions.json").read_text())
        mapped = {p["id"]: p for p in m["pieces"]}
        self.assertEqual(set(mapped), {p["id"] for p in j["pieces"]})
        differs = 0
        for p in j["pieces"]:
            self.assertEqual(mapped[p["id"]]["top"], p["top"], p["id"])
            differs += p["top"] != len(p["V"]) - 1
        self.assertEqual(differs, 7)  # the pieces where V[-1] is not the top

    def test_build_emits_top_and_stays_in_sync_with_the_checked_in_file(self):
        import notes_sources
        built = notes_sources.build()
        self.assertTrue(all(isinstance(p.get("top"), int) for p in built["pieces"]))
        self.assertEqual(json.dumps(built, ensure_ascii=False, indent=2) + "\n",
                         (TESTS.parent / "studio" / "data" / "notes-versions.json").read_text())


class CutUpGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cutup-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "private"
        self.db = self.tmp / "db"
        self.out = self.tmp / "out"

    def prepare(self, **dbkw):
        """p001 Series; p002 a Series co-resident on pg2 (accepted at build)."""
        make_private(self.root)
        ready_db(self.db, pids=("p001",), _root=self.root, **dbkw)

    def make_cut_up(self, src):
        """Rewrite p001's top version (V1, on pg2) as a cut-up with src."""
        jpath = self.root / "site" / "data" / "j.json"
        j = json.loads(jpath.read_text())
        pc = next(p for p in j["pieces"] if p["id"] == "p001")
        top = pc["V"][pc["top"]]
        top["method"] = "cut-up"
        top["src"] = src
        jpath.write_text(json.dumps(j))

    def build(self, **kw):
        kw.setdefault("site", self.root / "site")
        kw.setdefault("select", {"p001": [1]})
        kw.setdefault("rename_fonts", False)
        kw.setdefault("pool_db", self.db)
        kw.setdefault("accept_shared_scan", ["p002"])
        return build_public.build(self.out, ["p001"], **kw)

    def test_reserve_source_refuses_and_leaves_output_untouched(self):
        self.prepare(release={"p002": {"pool": "series"},
                              "p006": {"pool": "reserve"}})
        self.make_cut_up([{"piece": "p006", "line": "diary54-0-0"}, None, None])
        out = _sentinel_out(self.tmp)
        with self.assertRaises(SystemExit) as cm:
            self.build()
        self.assertRegex(str(cm.exception.code),
                         r"p001: cut-up version p001-1 reuses a withheld line: "
                         r"p006 line diary54-0-0 \(pool is reserve\).*output unchanged")
        self.assertEqual((out / "previous-output").read_bytes(),
                         b"keep the last successful build")
        self.assertEqual([p.name for p in out.iterdir()], ["previous-output"])

    def test_series_source_builds_and_publishes_method_and_src(self):
        self.prepare(release={"p002": {"pool": "series"},
                              "p003": {"pool": "series"}})
        self.make_cut_up([{"piece": "p003", "line": "pg3-0-0"}, None, None])
        res = self.build()
        self.assertEqual(res["pools"], {"p001": "series"})
        data = json.loads((self.out / "data" / "j.json").read_text())
        pc = next(p for p in data["pieces"] if p["id"] == "p001")
        top = pc["V"][pc["top"]]
        self.assertEqual(top["method"], "cut-up")
        self.assertEqual(top["src"], [{"piece": "p003", "line": "pg3-0-0"}, None, None])

    def test_build_without_pool_data_refuses_a_version_that_names_sources(self):
        # fail closed: no pool_db and no cut_up_pool_of cannot show the source is not withheld
        self.prepare(release={"p002": {"pool": "series"}, "p003": {"pool": "series"}})
        self.make_cut_up([{"piece": "p003", "line": "pg3-0-0"}, None, None])
        out = _sentinel_out(self.tmp)
        with self.assertRaises(SystemExit) as cm:
            self.build(pool_db=None, accept_shared_scan=None)
        self.assertRegex(str(cm.exception.code), r"no pool data is available.*output unchanged")
        self.assertEqual([p.name for p in out.iterdir()], ["previous-output"])

    def test_build_gate_runs_from_cut_up_pool_of_without_pool_db(self):
        self.prepare(release={"p002": {"pool": "series"}, "p003": {"pool": "series"}})
        self.make_cut_up([{"piece": "p003", "line": "pg3-0-0"}, None, None])
        with self.assertRaises(SystemExit) as cm:
            self.build(pool_db=None, accept_shared_scan=None,
                       cut_up_pool_of=lambda q: "reserve")
        self.assertRegex(str(cm.exception.code), r"reuses a withheld line: p003 line pg3-0-0 \(pool is reserve\)")
        res = self.build(pool_db=None, accept_shared_scan=None,
                         cut_up_pool_of=lambda q: "series")
        self.assertTrue((self.out / "data" / "j.json").is_file())
        self.assertEqual(res["pools"], None)


class CutUpPublishPathTests(Base):
    """post_poem.py is the real publish path (and the scheduler's): it builds without pool_db."""

    def make_cut_up(self, src):
        jpath = self.root / "site" / "data" / "j.json"
        j = json.loads(jpath.read_text())
        pc = next(p for p in j["pieces"] if p["id"] == "p001")
        top = pc["V"][pc["top"]]
        top["method"] = "cut-up"
        top["src"] = src
        jpath.write_text(json.dumps(j))

    def test_publish_path_refuses_a_reserve_sourced_cut_up(self):
        self.prepare(release={"p006": {"pool": "reserve"}})
        self.make_cut_up([{"piece": "p006", "line": "diary54-0-0"}, None, None])
        code = self.go("p001", "--accept-embedded-font")
        self.assertEqual(code, post_poem.EXIT_STOP, self.out)
        self.assertIn("REFUSED", self.out)
        self.assertRegex(self.out, r"cut-up sources are not withheld")
        self.assertRegex(self.out, r"p006 line diary54-0-0 \(pool is reserve\)")
        self.assertFalse((self.work / "build").exists())

    def test_publish_path_refuses_an_unsorted_source_fail_closed(self):
        self.prepare()  # p006 has no release document: pool 'unsorted'
        self.make_cut_up([{"piece": "p006", "line": "diary54-0-0"}, None, None])
        self.assertEqual(self.go("p001", "--accept-embedded-font"), post_poem.EXIT_STOP, self.out)
        self.assertRegex(self.out, r"p006 line diary54-0-0 \(pool is unsorted\)")

    def test_build_call_is_gated_even_if_the_post_poem_stop_is_bypassed(self):
        # defence in depth: build_public.build must itself get the pool rule from post_poem
        self.prepare(release={"p006": {"pool": "reserve"}})
        self.make_cut_up([{"piece": "p006", "line": "diary54-0-0"}, None, None])
        with mock.patch.object(post_poem, "gate_cut_up", lambda *a, **k: (True, "")):
            code = self.go("p001", "--accept-embedded-font")
        self.assertEqual(code, post_poem.EXIT_STOP, self.out)
        self.assertIn("the build was refused", self.out)
        self.assertIn("reuses a withheld line", self.out)

    def test_publish_path_accepts_a_series_sourced_cut_up(self):
        self.prepare(release={"p003": {"pool": "series"}})
        self.make_cut_up([{"piece": "p003", "line": "pg3-0-0"}, None, None])
        self.assertEqual(self.go("p001", "--accept-embedded-font"), 0, self.out)
