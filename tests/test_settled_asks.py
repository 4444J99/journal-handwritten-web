"""Asks a later decision settled leave the waiting lists (journal-handwritten-web #450).

docs/asks/settled.json maps a ledger ask to the docs/decisions.md "Left open" item that settles it.
tools/asks.py shows it as superseded; tools/author_waiting.py takes its wording out of the waiting
item, reversibly. The ledgers here are synthetic, in the shape of the real #207 ledger.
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
import asks  # noqa: E402
import author_waiting as aw  # noqa: E402
import settled_asks  # noqa: E402

ISSUE = 900
BODY = """Ledger for this record.

| Ask | State |
|---|---|
| A made-up ask | Done: `docs/x.md`. |

**Needs the author's own hand** (the open decisions above; code can't make them): 1 reel length; 2 cover slide (shard or full page); 3 posting pace. Posting itself is also his.
"""
ONLY = "Ledger for this record.\n\n- The banner colour: needs the author.\n"
DECISIONS = """# Decisions (fixture)

## Left open

1. Reel: the reel length (#207).
2. Cover slide: settled 2026-12-01, one image per page (#253).
3. Tags: settled 2026-12-01, five derived from the record (#253). Still open: the form of each page.
4. Posting pace: undecided (#253).
"""
COVER = {"issue": ISSUE, "ask": "cover slide (shard or full page)", "left_open": 2}


def asks_snap(body=BODY, issue=ISSUE):
    return {"records": [{"issue": issue, "record": "2026-11-29-fixture", "record_date": "2026-11-29",
                         "title": "[2026-11-29-fixture] Fixture", "ledgers": [
                             {"id": 1, "created_at": "2026-12-01T00:00:00Z", "body": body}]}]}


def waiting_snap(*bodies):
    return {"issues": [{"number": ISSUE + k, "title": "[2026-11-29-fixture] Fixture", "comments": [
        {"id": k + 1, "url": f"https://example.invalid/{k}", "created_at": "2026-12-01T00:00:00Z", "body": b}]}
        for k, b in enumerate(bodies)]}


def quiet(fn, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fn(*args)
    return code, out.getvalue(), err.getvalue()


class Map(unittest.TestCase):
    def write(self, d, entries):
        p = Path(d) / "settled.json"
        p.write_text(json.dumps({"settled": entries}))
        return p

    def test_shape_is_checked(self):
        with tempfile.TemporaryDirectory() as d:
            for bad in ([{"issue": "207", "ask": "x", "left_open": 3}], [{"issue": 207, "ask": " ", "left_open": 3}],
                        [{"issue": 207, "ask": "x"}], [COVER, COVER]):
                with self.assertRaises(settled_asks.MapError):
                    settled_asks.load(self.write(d, bad))
            self.assertEqual(settled_asks.load(Path(d) / "missing.json"), [])

    def test_settled_items_include_partly_settled_ones(self):
        items = settled_asks.left_open(DECISIONS)
        self.assertEqual({n: it["settled"] for n, it in items.items()}, {1: False, 2: True, 3: True, 4: False})
        self.assertEqual(settled_asks.item_problems([dict(COVER, left_open=3)], DECISIONS), [])
        self.assertIn("not marked settled", settled_asks.item_problems([dict(COVER, left_open=4)], DECISIONS)[0])
        self.assertIn("no Left open item 9", settled_asks.item_problems([dict(COVER, left_open=9)], DECISIONS)[0])

    def test_entries_apply_only_to_issues_in_the_input(self):
        self.assertEqual(settled_asks.applying([COVER], {1, 2}), [])
        self.assertEqual(settled_asks.applying([COVER], {ISSUE}), [COVER])


class AsksPage(unittest.TestCase):
    def test_a_mapped_ask_is_superseded_and_others_are_unchanged(self):
        items = asks.apply_settled(asks.collect(asks_snap()), [COVER], DECISIONS)
        st = {it["ask"]: (it["status"], it["waiting"]) for it in items}
        self.assertEqual(st["cover slide (shard or full page)"], ("superseded", False))
        self.assertEqual(st["reel length"], ("waiting", True))
        cover = next(it for it in items if it["ask"].startswith("cover"))
        self.assertIn("Left open 2 (#253)", cover["state"])
        page = asks.build(asks_snap(), None, [COVER], DECISIONS)
        waiting = page.split("## Waiting on the author")[1].split("\n## ")[0]
        self.assertNotIn("cover slide", waiting)
        self.assertIn("reel length", waiting)
        self.assertIn("| cover slide (shard or full page) | Superseded: settled in `docs/decisions.md`, Left open 2 (#253) |", page)

    def test_cli_fails_on_a_stale_entry_or_an_unsettled_item(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            snap, dec, out = d / "ledgers.json", d / "decisions.md", d / "asks.md"
            snap.write_text(json.dumps(asks_snap()))
            dec.write_text(DECISIONS)
            common = ["--snapshot", str(snap), "--out", str(out), "--root", str(d), "--decisions", str(dec)]
            good = Map.write(self, d, [COVER])
            self.assertEqual(quiet(asks.main, ["build", "--settled", str(good)] + common)[0], 0)
            self.assertEqual(quiet(asks.main, ["check", "--settled", str(good)] + common)[0], 0)
            self.assertIn("Superseded: settled", out.read_text())
            stale = Map.write(self, d, [dict(COVER, ask="cover slide (a shard)")])
            code, _, err = quiet(asks.main, ["check", "--settled", str(stale)] + common)
            self.assertEqual(code, 1)
            self.assertIn("no ledger ask", err)
            open_item = Map.write(self, d, [dict(COVER, left_open=4)])
            code, _, err = quiet(asks.main, ["build", "--settled", str(open_item)] + common)
            self.assertEqual(code, 1)
            self.assertIn("not marked settled", err)
            other = Map.write(self, d, [dict(COVER, issue=1, left_open=4)])  # an issue the snapshot does not hold
            self.assertEqual(quiet(asks.main, ["check", "--settled", str(other)] + common)[0], 1)  # page differs only
            self.assertEqual(quiet(asks.main, ["build", "--settled", str(other)] + common)[0], 0)
            self.assertNotIn("Superseded: settled", out.read_text())

            # Snapshot containing an issue whose ledger yields zero parsed asks still catches stale entries.
            good = Map.write(self, d, [COVER])
            empty_snap = d / "empty-ledgers.json"
            empty_snap.write_text(json.dumps(asks_snap("Ledger for this record.\n\nNothing needs the author.\n")))
            empty_common = ["--snapshot", str(empty_snap), "--out", str(out), "--root", str(d), "--decisions", str(dec)]
            self.assertTrue(asks.settled_problems(asks.collect(json.loads(empty_snap.read_text())), [COVER], {ISSUE}))
            code, _, err = quiet(asks.main, ["check", "--settled", str(good)] + empty_common)
            self.assertEqual(code, 1)
            self.assertIn(f"no ledger ask of #{ISSUE}", err)
            code, _, err = quiet(asks.main, ["build", "--settled", str(good)] + empty_common)
            self.assertEqual(code, 1)
            self.assertIn(f"no ledger ask of #{ISSUE}", err)


class WaitingTab(unittest.TestCase):
    def test_cut_ask_takes_the_number_and_the_separator(self):
        n = "(x): 1 reel length; 2 cover slide (shard or full page); 3 posting pace."
        self.assertEqual(aw.cut_ask(n, "cover slide (shard or full page)"), "(x): 1 reel length; 3 posting pace.")
        self.assertEqual(aw.cut_ask("a; b; the last one", "the last one"), "a; b")
        self.assertEqual(aw.cut_ask("only this", "only this"), "")
        self.assertIsNone(aw.cut_ask("a; b", "c"))

    def test_the_wording_leaves_the_item_and_it_keeps_its_id(self):
        base = aw.build_base(waiting_snap(BODY))
        data = aw.with_settled(base, [COVER])
        it = data["items"][0]
        self.assertEqual(it["id"], base["items"][0]["id"])
        self.assertNotIn("cover slide", it["needed"])
        self.assertIn("1 reel length; 3 posting pace", it["needed"])
        self.assertEqual(it["settled"], [{"ask": COVER["ask"], "left_open": 2}])
        self.assertEqual(it["needed_ledger"], base["items"][0]["needed"])

    def test_an_item_that_is_only_the_ask_leaves_the_list_and_everything_is_reversible(self):
        base = aw.build_base(waiting_snap(BODY, ONLY, BODY.replace("cover slide", "back cover")))
        banner = next(it for it in base["items"] if it["needed"].startswith("The banner colour"))
        entry = {"issue": banner["issue"], "ask": banner["needed"], "left_open": 2}
        data = aw.with_settled(base, [COVER, entry])
        self.assertEqual(len(data["items"]), len(base["items"]) - 1)
        self.assertEqual(data["settled_items"][0]["item"], banner)
        self.assertEqual(aw.strip_settled(data), {**base, "sources": base["sources"]})
        both = aw.with_left_open(data, DECISIONS)
        self.assertEqual(aw.strip_settled(aw.strip_left_open(both)), base)

    def test_cli_build_check_and_failures(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            led, dec, out = d / "ledgers.json", d / "decisions.md", d / "waiting.json"
            led.write_text(json.dumps(waiting_snap(BODY)))
            dec.write_text(DECISIONS)
            good = Map.write(self, d, [COVER])
            args = ["build", "--ledgers", str(led), "--asks", str(d / "none.md"), "--decisions", str(dec), "--out", str(out)]
            self.assertEqual(quiet(aw.main, args + ["--settled", str(good)])[0], 0)
            self.assertNotIn("cover slide (shard", json.loads(out.read_text())["items"][0]["needed"])
            self.assertEqual(quiet(aw.main, args + ["--settled", str(good), "--check"])[0], 0)
            offline = ["build", "--decisions", str(dec), "--out", str(out), "--settled", str(good)]
            self.assertEqual(quiet(aw.main, offline + ["--check"])[0], 0)  # re-bakes to the same bytes
            empty = Map.write(self, d, [])
            self.assertEqual(quiet(aw.main, offline[:-1] + [str(empty), "--check"])[0], 1)  # stale against the map
            stale = Map.write(self, d, [dict(COVER, ask="cover slide (a shard)")])
            code, _, err = quiet(aw.main, args + ["--settled", str(stale)])
            self.assertEqual(code, 1)
            self.assertIn("no waiting item", err)
            unsettled = Map.write(self, d, [dict(COVER, left_open=1)])
            code, _, err = quiet(aw.main, args + ["--settled", str(unsettled)])
            self.assertEqual(code, 1)
            self.assertIn("not marked settled", err)

    def test_same_inputs_same_bytes(self):
        a = aw.dumps(aw.with_left_open(aw.with_settled(aw.build_base(waiting_snap(BODY)), [COVER]), DECISIONS))
        b = aw.dumps(aw.with_left_open(aw.with_settled(aw.build_base(waiting_snap(BODY)), [COVER]), DECISIONS))
        self.assertEqual(a, b)

    def test_mapped_markdown_matches_cleaned_waiting_text(self):
        for md_ask in ("**cover slide** (shard or full page)", "[cover slide](https://example.invalid/spec) (shard or full page)"):
            with self.subTest(ask=md_ask):
                body = BODY.replace("cover slide (shard or full page)", md_ask)
                entry = {"issue": ISSUE, "ask": md_ask, "left_open": 2}
                self.assertEqual(asks.settled_problems(asks.collect(asks_snap(body)), [entry]), [])
                base = aw.build_base(waiting_snap(body))
                self.assertEqual(aw.settled_problems(base, [entry], DECISIONS), [])
                data = aw.with_settled(base, [entry])
                self.assertNotIn("cover slide", data["items"][0]["needed"])
                self.assertIn("1 reel length; 3 posting pace", data["items"][0]["needed"])
                self.assertEqual(aw.strip_settled(data), {**base, "sources": base["sources"]})


class Committed(unittest.TestCase):
    def test_the_committed_map_holds_against_the_committed_inputs(self):
        self.assertEqual(quiet(settled_asks.main)[0], 0)
        entries = settled_asks.load(settled_asks.MAP)
        self.assertTrue(entries)
        waiting = json.loads((ROOT / "studio/data/waiting.json").read_text())
        for e in entries:
            self.assertFalse(any(it.get("issue") == e["issue"] and e["ask"] in it["needed"] for it in waiting["items"]), e)
        page = (ROOT / "docs/asks.md").read_text()
        head = page.split("## Waiting on the author")[1].split("\n## ")[0]
        for e in entries:
            self.assertNotIn(f"(ask: {e['ask']};", head)

    def test_the_form_of_each_page_is_still_waiting(self):
        waiting = (ROOT / "studio/data/waiting.json").read_text()
        self.assertIn("the form of each page", waiting)


if __name__ == "__main__":
    unittest.main()
