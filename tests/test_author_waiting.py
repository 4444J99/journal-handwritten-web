"""tools/author_waiting.py: the Studio's Waiting list baked from ledger comments (issue #396).

Fixtures (tests/fixtures/waiting/) are synthetic ledger comments in the shapes the real ledgers use:
a table with a state column, a bullet list with inline markers, a "Needs the author's own hand"
heading over a list, an older ledger, an addendum, a plain comment, and a docs/asks.md.
"""
import io
import json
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
