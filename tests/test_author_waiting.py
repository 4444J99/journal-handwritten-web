"""tools/author_waiting.py: the Studio's Waiting list baked from ledger comments (issue #396).

Fixtures (tests/fixtures/waiting/) are synthetic ledger comments in the shapes the real ledgers use:
a table with a state column, a bullet list with inline markers, a "Needs the author's own hand"
heading over a list, an older ledger, an addendum, a plain comment, and a docs/asks.md.
"""
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import author_waiting as aw  # noqa: E402

FIX = ROOT / "tests/fixtures/waiting"


def snap():
    return json.loads((FIX / "ledgers.json").read_text())


def built(asks=True):
    return aw.build(snap(), (FIX / "asks.md").read_text() if asks else None, "tests/fixtures/waiting/asks.md")


def by_need(data, start):
    hits = [it for it in data["items"] if it["needed"].startswith(start)]
    assert len(hits) == 1, (start, [it["needed"] for it in data["items"]])
    return hits[0]


def places(it):
    return [(w["kind"], w.get("view"), w.get("card") or w.get("sub") or w.get("path") or w.get("command") or w.get("issue")) for w in it["where"]]


class Parsing(unittest.TestCase):
    def setUp(self):
        self.d = built(asks=False)
        self.needs = [it["needed"] for it in self.d["items"]]

    def test_table_rows_with_a_marker_are_waiting_and_done_rows_are_not(self):
        it = by_need(self.d, "confirming each line in the Verify tab")
        self.assertEqual(it["ask"], "Confirm each transcribed line")
        self.assertEqual(it["issue"], 41)
        self.assertFalse(any("Weekly calendar" in it["ask"] for it in self.d["items"]))

    def test_a_pipe_inside_code_does_not_split_a_cell(self):
        it = by_need(self.d, "run `python3 tools/hundred_goal.py --json`")
        self.assertEqual(it["ask"], "Pipe `a|b` in code")

    def test_a_short_tail_after_the_marker_keeps_the_whole_sentence(self):
        it = by_need(self.d, "Recorded; needs the author and an audience")
        self.assertEqual(it["ask"], "Live readings")

    def test_bullets_split_at_the_marker(self):
        it = by_need(self.d, "Decide in Release → Copyright")
        self.assertEqual(it["ask"], "File the first batch")
        self.assertNotIn("Sorting", " ".join(it["ask"] for it in self.d["items"]))

    def test_nothing_waiting_is_dropped_but_nothing_for_a_tool_is_kept(self):
        self.assertFalse(any(n.startswith("nothing new") for n in self.needs))
        by_need(self.d, "nothing for a tool to decide")

    def test_negation_before_the_waiting_marker_is_dropped(self):
        for text in ("Nothing in this record needs the author's own hand.",
                     "No further work is waiting for the author."):
            self.assertEqual(aw.items_from_text("- " + text), [], text)

    def test_a_separate_negative_clause_keeps_the_request_after_the_marker(self):
        got = aw.items_from_text("- No further code changes are needed; waiting for the author: choose the date")
        self.assertEqual([i["needed"] for i in got], ["choose the date"])
        for text in ("No further code changes are needed, but the release is waiting for the author: choose the date.",
                     "Nothing else changes in the code, though the release waits on the author: choose the date."):
            got = aw.items_from_text("- " + text)
            self.assertEqual([i["needed"] for i in got], ["choose the date."], text)

    def test_a_negated_bullet_under_a_waiting_heading_is_not_waiting(self):
        heads = re.compile(r"needs the author", re.I)
        body = ("## Needs the author\n\n- Nothing in this record needs the author's own hand.\n"
                "- Choose the release date\n")
        self.assertEqual([i["needed"] for i in aw.items_from_text(body, heads)], ["Choose the release date"])
        table = ("## Needs the author\n\n| Ask | State |\n|---|---|\n"
                 "| Font | Nothing here needs the author |\n| Date | Choose the release date |\n")
        self.assertEqual([i["ask"] for i in aw.items_from_text(table, heads)], ["Date"])

    def test_only_a_ledger_heading_identifies_a_ledger(self):
        self.assertTrue(aw.is_ledger("## Ledger: worker run\n\n- item"))
        self.assertFalse(aw.is_ledger("Thanks, the ledger looks good."))

    def test_heading_list_items_are_waiting_with_nested_lines_joined(self):
        by_need(self.d, "Test the piece on a real iPhone.")
        it = by_need(self.d, "Answer the open questions: Locks: permanent or timed? Clue style.")
        self.assertEqual(it["ask"], "")
        # the list continues past a blank line; it ends at the next bold heading
        by_need(self.d, "Decide the visibility of each flagged page")
        self.assertFalse(any("not waiting" in n for n in self.needs))

    def test_only_the_newest_ledger_and_later_addenda_count(self):
        self.assertFalse(any("long since replaced" in n for n in self.needs))
        self.assertFalse(any("ignored" in n for n in self.needs), "a comment that is not a ledger is not read")
        it = by_need(self.d, "settle the lines that may echo other sources")
        self.assertTrue(it["source"]["url"].endswith("issuecomment-4"))
        self.assertEqual(it["source"]["date"], "2026-12-01")

    def test_issues_without_a_ledger_are_not_sources(self):
        self.assertEqual(self.d["sources"]["ledgers"], [7, 41, 52])
        self.assertFalse(any(it["issue"] == 60 for it in self.d["items"]))

    def test_record_and_title_come_from_the_issue_title(self):
        it = by_need(self.d, "confirming each line")
        self.assertEqual((it["record"], it["title"]), ("2026-10-31-relaunch-plan", "02 · Cadence and accounts"))
        it = by_need(self.d, "Test the piece on a real iPhone.")
        self.assertEqual((it["record"], it["title"]), ("", "Untitled record"))


class Places(unittest.TestCase):
    def setUp(self):
        self.d = built()

    def test_verify_line(self):
        self.assertEqual(places(by_need(self.d, "confirming each line"))[0], ("studio", "verify", None))

    def test_decision_card_by_title(self):
        self.assertEqual(places(by_need(self.d, "The question is open in Studio"))[0], ("studio", "decisions", "release-numbering"))

    def test_decision_sections(self):
        self.assertEqual(places(by_need(self.d, "settle the lines that may echo"))[0], ("studio", "decisions", "sec-echo"))
        self.assertEqual(places(by_need(self.d, "Decide the visibility of each flagged page"))[0], ("studio", "decisions", "sec-visibility"))

    def test_form_of_each_page_opens_the_form_section(self):
        # #410: the Decisions tab's "Form and mode of each page" section.
        for text in ("the form of each page. The file is empty.", "Record the form and mode in the Studio."):
            self.assertEqual(aw.where(text, 253)[0], {"kind": "studio", "view": "decisions", "card": "sec-form"}, text)

    def test_release_section_and_command(self):
        p = places(by_need(self.d, "Decide in Release → Copyright"))
        self.assertEqual(p[0], ("studio", "release", "copyright"))
        self.assertIn(("command", None, "python3 release/copyright/make_deposit.py ID"), p)

    def test_option_sheet_named_and_inherited_by_d_code(self):
        self.assertEqual(places(by_need(self.d, "D03 in"))[0], ("sheet", None, "docs/audience/decisions.md"))
        self.assertEqual(places(by_need(self.d, "D11."))[0], ("sheet", None, "docs/audience/decisions.md"))
        self.assertTrue(by_need(self.d, "D11.")["where"][0]["url"].endswith("/blob/main/docs/audience/decisions.md"))

    def test_every_item_ends_with_its_issue_or_asks(self):
        for it in self.d["items"]:
            last = it["where"][-1]
            if it["issue"] is None:
                self.assertEqual((last["kind"], last["path"]), ("sheet", "tests/fixtures/waiting/asks.md"))
            else:
                self.assertEqual(last, {"kind": "issue", "issue": it["issue"], "url": f"{aw.REPO_URL}/issues/{it['issue']}"})

    def test_a_sheet_that_does_not_exist_is_not_linked(self):
        self.assertEqual(aw.where("see `docs/no-such-sheet.md`", 5), [{"kind": "issue", "issue": 5, "url": f"{aw.REPO_URL}/issues/5"}])

    def test_participation_card_only_for_its_question(self):
        self.assertEqual(aw.where("Choose the participation type(s)", 1)[0]["kind"], "issue")
        self.assertEqual(aw.where("participation counts toward the 100 or not", 1)[0].get("card"), "participation")


class AsksFile(unittest.TestCase):
    def setUp(self):
        self.d = built()

    def test_rows_under_a_waiting_heading_count_and_done_rows_do_not(self):
        it = by_need(self.d, "Post it; packages via")
        self.assertEqual((it["issue"], it["ask"]), (90, "Release poem 1"))
        self.assertEqual(it["source"]["kind"], "asks")
        self.assertIn(("sheet", None, "docs/release-daily.md"), places(it))

    def test_an_ask_already_in_a_ledger_is_not_repeated(self):
        self.assertEqual(sum(1 for it in self.d["items"] if it["needed"].startswith("confirming each line")), 1)

    def test_an_item_with_no_issue_links_the_asks_file(self):
        it = by_need(self.d, "A loose item with no issue")
        self.assertIsNone(it["issue"])
        self.assertEqual(places(it)[0], ("studio", "decisions", "release-cadence"))
        self.assertEqual(self.d["sources"]["asks"], "tests/fixtures/waiting/asks.md")

    def test_without_asks_the_source_is_null(self):
        self.assertIsNone(built(asks=False)["sources"]["asks"])


class Output(unittest.TestCase):
    def test_same_input_same_bytes_and_order_independent(self):
        a = aw.dumps(built())
        s = snap()
        s["issues"].reverse()
        for iss in s["issues"]:
            iss["comments"].reverse()
        b = aw.dumps(aw.build(s, (FIX / "asks.md").read_text(), "tests/fixtures/waiting/asks.md"))
        self.assertEqual(a, b)
        self.assertTrue(a.endswith("}\n"))

    def test_ids_are_unique_and_stable(self):
        d = built()
        ids = [it["id"] for it in d["items"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(aw.item_id(41, "Ask", "Need."), aw.item_id(41, "ask", "need"))

    def test_nothing_is_ever_marked_done(self):
        for it in built()["items"]:
            self.assertEqual(sorted(it), ["ask", "id", "issue", "needed", "record", "source", "title", "where"])

    def test_cli_build_and_check(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "waiting.json"
            args = ["build", "--ledgers", str(FIX / "ledgers.json"), "--asks", str(FIX / "asks.md"), "--out", str(out)]
            with redirect_stdout(io.StringIO()):
                self.assertEqual(aw.main(args), 0)
                self.assertEqual(aw.main(args + ["--check"]), 0)
            out.write_text(out.read_text().replace("Release poem 1", "changed"))
            with redirect_stderr(io.StringIO()) as err:
                self.assertEqual(aw.main(args + ["--check"]), 1)
            self.assertIn("differs", err.getvalue())

    def test_committed_studio_file_is_current_with_decisions_md(self):
        """The gate: an edit to docs/decisions.md that was not baked into waiting.json fails here."""
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            rc = aw.main(["build", "--check"])
        self.assertEqual(rc, 0, err.getvalue() + " -- run: python3 tools/author_waiting.py build")

    def test_committed_studio_file_is_well_formed(self):
        d = json.loads((ROOT / "studio/data/waiting.json").read_text())
        self.assertEqual(d["schema"], aw.SCHEMA)
        self.assertEqual(aw.dumps(d), (ROOT / "studio/data/waiting.json").read_text(), "written by aw.dumps")
        for it in d["items"]:
            self.assertTrue(it["needed"])
            self.assertEqual(it["where"][-1]["kind"], "issue" if it["issue"] is not None else "sheet")
            for w in it["where"]:
                if w["kind"] == "sheet":
                    self.assertTrue((ROOT / w["path"]).exists(), w["path"])


class TextHelpers(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(aw.clean("**Done.** see [the doc](http://x) <br> and *this*"), "Done. see the doc and this")
        self.assertEqual(aw.clean("keep `code_with*stars*`"), "keep `code_with*stars*`")

    def test_split_row(self):
        self.assertEqual(aw.split_row("| a | `b|c` | d |"), ["a", "`b|c`", "d"])


if __name__ == "__main__":
    unittest.main()


DIGEST = FIX / "decisions.md"


def ledger_snap(*bodies):
    return {"issues": [{"number": 41, "title": "[2026-11-05-names] 03 · Names", "comments": [
        {"id": k, "url": f"https://github.com/o/r/issues/41#issuecomment-{k}", "created_at": f"2026-12-0{k}T00:00:00Z", "body": b}
        for k, b in enumerate(bodies, 1)]}]}


LEDGER = """Ledger (fixture)

| Asked | State |
|---|---|
| Name the identity | needs the author's own hand: handles and domain are still open (`docs/decisions.md`, Left open 5). |
| Choose a sharpness | needs the author's own hand: see open decision 4 of this record. |
"""
ADDENDUM = """Ledger addendum (fixture)

- Domain: needs the author's own hand: register it ("Left open" 5).
"""


class LeftOpen(unittest.TestCase):
    """docs/decisions.md, "Left open", as the third source (issue #422), with a fixture digest."""

    def setUp(self):
        self.text = DIGEST.read_text()
        self.d = aw.build(ledger_snap(LEDGER, ADDENDUM), None, "docs/asks.md", self.text, "tests/fixtures/waiting/decisions.md")
        self.by_n = {}
        for it in self.d["items"]:
            for lo in it.get("left_open", []):
                self.by_n.setdefault(lo["n"], []).append(it)

    def test_the_list_is_read_from_its_own_section_only(self):
        ns = [it["n"] for it in aw.left_open_items(self.text)]
        self.assertEqual(ns, [1, 2, 3, 4, 5, 6])
        self.assertFalse(any("another section" in it["needed"] for it in self.d["items"]))

    def test_every_open_item_is_present_once(self):
        self.assertEqual(sorted(self.by_n), [1, 3, 4, 5, 6])
        for n, hosts in self.by_n.items():
            self.assertEqual(len(hosts), 1, n)
        self.assertEqual(self.d["sources"]["decisions"], "tests/fixtures/waiting/decisions.md")

    def test_a_settled_item_is_not_waiting(self):
        self.assertNotIn(2, self.by_n)
        self.assertFalse(any("one image per page" in it["needed"] for it in self.d["items"]))
        self.assertTrue(next(i for i in aw.left_open_items(self.text) if i["n"] == 2)["settled"])

    def test_a_partly_settled_item_keeps_only_its_open_part(self):
        it = self.by_n[3][0]
        self.assertEqual(it["needed"], "Tags: the form of each page, which sets the fifth tag.")
        self.assertNotIn("five derived", json.dumps(it))
        self.assertEqual(it["ask"], "Left open 3")
        self.assertEqual(it["left_open"], [{"n": 3, "text": it["needed"], "issues": [253]}])
        self.assertEqual(it["issue"], 253)

    def test_an_item_a_ledger_cites_is_merged_into_the_first_citing_entry(self):
        host = self.by_n[5][0]
        self.assertEqual(host["source"]["kind"], "ledger")
        self.assertEqual(host["ask"], "Name the identity", "the ledger's own words are kept")
        self.assertTrue(host["needed"].startswith("handles and domain are still open"))
        self.assertEqual(host["left_open"], [{"n": 5, "text": "Name, handles and domain beyond the account (#41, #51).", "issues": [41, 51]}])
        self.assertFalse(any(it["source"]["kind"] == "decisions" and it["left_open"][0]["n"] == 5 for it in self.d["items"]), "not duplicated")
        # the open item's places are added and marked; the ledger's own record link is not repeated
        self.assertEqual([(w["kind"], w.get("issue"), w.get("from")) for w in host["where"]],
                         [("sheet", None, None), ("issue", 41, None), ("issue", 51, "left_open")])
        # the addendum cites item 5 too, and stays as it was
        later = next(it for it in self.d["items"] if it["needed"].startswith("register it"))
        self.assertNotIn("left_open", later)
        self.assertFalse(any(w.get("from") for w in later["where"]))

    def test_open_decision_n_of_a_record_is_not_a_citation(self):
        self.assertEqual(aw.cited_open_items("see open decision 4 of this record"), [])
        self.assertEqual(self.by_n[4][0]["source"]["kind"], "decisions")
        self.assertEqual(aw.cited_open_items('Left open #22; "Left open", item 7; `docs/decisions.md` item 18; open item 13; Left open 22'), [22, 7, 18, 13])

    def test_where_option_sheet_then_studio_places_then_cited_issues(self):
        places = lambda n: [(w["kind"], w.get("path") or w.get("issue")) for w in self.by_n[n][0]["where"]]
        self.assertEqual(places(1), [("sheet", "tools/media_options.py"), ("issue", 207)])
        self.assertEqual(places(4), [("sheet", "tools/sharpness_options.py"), ("issue", 207)])
        self.assertEqual(places(6), [("sheet", "docs/plan.md"), ("sheet", "tests/fixtures/waiting/decisions.md")])
        self.assertIsNone(self.by_n[6][0]["issue"])

    def test_left_open_23_points_at_the_witness_slide_options(self):
        # #451: the real digest's item 23 has no topic; it is matched on its text.
        items = {it["n"]: it for it in aw.left_open_items((aw.ROOT / "docs" / "decisions.md").read_text(encoding="utf-8"))}
        where = aw.open_item_where(items[23], "docs/decisions.md")
        self.assertEqual(where[0]["kind"], "sheet")
        self.assertEqual(where[0]["path"], "tools/witness_slide_options.py")
        self.assertEqual([w["path"] for w in aw.open_item_where(items[1], "docs/decisions.md") if w["kind"] == "sheet"],
                         ["tools/media_options.py"])

    def test_merging_is_reversible(self):
        base = aw.build(ledger_snap(LEDGER, ADDENDUM))
        self.assertEqual(aw.dumps(aw.strip_left_open(self.d)), aw.dumps(base))
        self.assertEqual(aw.dumps(aw.with_left_open(aw.strip_left_open(self.d), self.text, "tests/fixtures/waiting/decisions.md")), aw.dumps(self.d))

    def test_check_fails_on_a_file_stale_against_the_digest(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            out, digest, ledgers = t / "waiting.json", t / "decisions.md", t / "ledgers.json"
            digest.write_text(self.text)
            ledgers.write_text(json.dumps(ledger_snap(LEDGER, ADDENDUM)))
            common = ["--asks", str(t / "none.md"), "--decisions", str(digest), "--out", str(out)]
            with redirect_stdout(io.StringIO()):
                self.assertEqual(aw.main(["build", "--ledgers", str(ledgers)] + common), 0)
                self.assertEqual(aw.main(["build", "--check"] + common), 0)
                self.assertEqual(aw.main(["build", "--ledgers", str(ledgers), "--check"] + common), 0)
            # the author's digest changes: an item is settled and a new one is left open
            digest.write_text(self.text.replace("4. Sharpness: one", "4. Sharpness: settled 2026-12-02, one")
                              .replace("6. First posting", "7. A new open question (#99).\n6. First posting"))
            for args in (["build", "--check"], ["build", "--ledgers", str(ledgers), "--check"]):
                with redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(aw.main(args + common), 1, args)
                self.assertIn("differs", err.getvalue())
            # baking it in (no network, no ledgers) makes the file current again
            with redirect_stdout(io.StringIO()):
                self.assertEqual(aw.main(["build"] + common), 0)
                self.assertEqual(aw.main(["build", "--check"] + common), 0)
            d = json.loads(out.read_text())
            ns = sorted(lo["n"] for it in d["items"] for lo in it.get("left_open", []))
            self.assertEqual(ns, [1, 3, 5, 6, 7])

    def test_committed_file_carries_every_open_item_of_the_real_digest_once(self):
        d = json.loads((ROOT / "studio/data/waiting.json").read_text())
        want = [i["n"] for i in aw.left_open_items((ROOT / "docs/decisions.md").read_text()) if not i["settled"]]
        got = sorted(lo["n"] for it in d["items"] for lo in it.get("left_open", []))
        self.assertEqual(got, sorted(want))


class DecidedAsks(unittest.TestCase):
    """A decision outside "Left open" that leaves text for the author's hand, with its tool (#454)."""

    DIGEST = ("# Decisions\n\n## Stated\n\n"
              "- 2026-12-01 · Something else first. Profile name, bio and links he writes himself (#253). More.\n\n"
              "## Left open\n\n1. Reel: which movements (#207).\n")

    def setUp(self):
        self.d = aw.build(ledger_snap(LEDGER, ADDENDUM), None, "docs/asks.md", self.DIGEST, "docs/decisions.md")
        self.it = next(i for i in self.d["items"] if i["source"]["kind"] == "decided")

    def test_the_profile_ask_has_its_command_sheet_and_issue(self):
        self.assertEqual(self.it["ask"], "Profile Name, Bio and Links")
        self.assertEqual(self.it["needed"], "Profile name, bio and links he writes himself (#253).")
        self.assertEqual(self.it["issue"], 253)
        self.assertEqual(self.it["source"]["date"], "2026-12-01")
        self.assertEqual([(w["kind"], w.get("command") or w.get("path") or w.get("issue")) for w in self.it["where"]],
                         [("command", "python3 tools/profile_check.py"), ("sheet", "docs/profile.md"), ("issue", 253)])

    def test_absent_when_the_decision_is_not_recorded(self):
        d = aw.build(ledger_snap(LEDGER, ADDENDUM), None, "docs/asks.md", "## Left open\n\n1. Reel: x (#207).\n", "docs/decisions.md")
        self.assertFalse(any(i["source"]["kind"] == "decided" for i in d["items"]))

    def test_reversible_with_the_left_open_items(self):
        base = aw.build(ledger_snap(LEDGER, ADDENDUM))
        self.assertEqual(aw.dumps(aw.strip_left_open(self.d)), aw.dumps(base))
        self.assertEqual(aw.dumps(aw.with_left_open(aw.strip_left_open(self.d), self.DIGEST)), aw.dumps(self.d))

    def test_the_committed_file_lists_it(self):
        d = json.loads((aw.ROOT / "studio" / "data" / "waiting.json").read_text(encoding="utf-8"))
        it = [i for i in d["items"] if i["source"]["kind"] == "decided"]
        self.assertEqual([i["ask"] for i in it], ["Profile Name, Bio and Links"])
        self.assertIn({"kind": "command", "command": "python3 tools/profile_check.py"}, it[0]["where"])
