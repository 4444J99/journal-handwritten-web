"""Tests for tools/reader_judgements.py (#421): readers' assignments of form and mode.

Every command test starts from a fresh record (rj.empty_doc()) and an empty judgement.json in a
temporary folder, so the tests do not depend on what the operator has recorded since; the committed
records are only read and checked against their contracts.
No commenter name, handle, comment text or link appears here or in any record the tool writes.
"""
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import card_fields  # noqa: E402
import facsimile_post as fp  # noqa: E402
import public_guard as pg  # noqa: E402
import reader_judgements as rj  # noqa: E402

PAGES = rj.page_ids(ROOT)
PAGE = "diary1"
OTHER = "diary62a"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.path = self.d / "reader-judgements.json"
        self.jpath = self.d / "judgement.json"
        rj.write(self.path, rj.empty_doc())
        rj.write(self.jpath, {"schema": rj.JUDGEMENT_SCHEMA, "fields": list(rj.FIELDS), "pages": {}})

    def tearDown(self):
        self.tmp.cleanup()

    def doc(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def add(self, page, field, value, date="2026-12-01", source="instagram"):
        return rj.add(self.path, page, field, value, date, source, PAGES)

    def set_threshold(self, n):
        rj.threshold_set(self.path, n, PAGES)


class CommittedRecord(unittest.TestCase):
    def test_committed_record_keeps_the_seeded_vocabulary_and_is_valid(self):
        doc = json.loads((ROOT / rj.REL).read_text(encoding="utf-8"))
        for field, terms in rj.SEED_VOCABULARY.items():
            self.assertEqual(doc["vocabulary"][field][:len(terms)], terms)
        self.assertEqual(rj.problems(doc, PAGES), [])
        # the operator's record only ever grows from the empty one
        self.assertEqual(rj.append_only_problems(rj.empty_doc(), doc), [])

    def test_committed_record_passes_its_schema_and_the_check(self):
        schema = json.loads(rj.SCHEMA_PATH.read_text(encoding="utf-8"))
        doc = json.loads((ROOT / rj.REL).read_text(encoding="utf-8"))
        self.assertEqual(card_fields.check(doc, schema, "file"), [])
        self.assertEqual(rj.check(ROOT, base_ref=None), [])
        self.assertEqual(rj.check(ROOT), [])

    def test_schema_and_tool_agree(self):
        schema = json.loads(rj.SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["schema"]["const"], rj.SCHEMA)
        item = schema["properties"]["entries"]["items"]
        self.assertEqual(set(item["required"]), set(rj.ENTRY_KEYS))
        self.assertEqual(set(item["properties"]), set(rj.ENTRY_KEYS))
        self.assertFalse(item["additionalProperties"])
        self.assertEqual(tuple(item["properties"]["field"]["enum"]), rj.FIELDS)
        self.assertEqual(tuple(item["properties"]["source"]["enum"]), rj.SOURCES)
        self.assertEqual(set(schema["properties"]), rj.TOP_KEYS)

    def test_committed_judgement_loads(self):
        self.assertIsInstance(fp.load_judgement(), dict)


class Vocabulary(Base):
    def test_a_value_outside_the_vocabulary_is_refused(self):
        for field, value in (("form", "sonnet"), ("mode", "surrealist"), ("form", "aphorism"), ("mode", "iambic")):
            with self.assertRaises(rj.Refused, msg=(field, value)):
                self.add(PAGE, field, value)
        self.assertEqual(self.doc()["entries"], [])

    def test_the_cli_refuses_with_exit_2(self):
        root = self.d / "repo"
        (root / rj.REL).parent.mkdir(parents=True)
        shutil.copy(self.path, root / rj.REL)
        err = io.StringIO()
        with redirect_stderr(err):
            code = rj.main(["--root", str(root), "add", "--page", PAGE, "--field", "form", "--value", "sonnet",
                            "--date", "2026-12-01", "--source", "site"])
        self.assertEqual(code, rj.EXIT_REFUSED)
        self.assertIn("vocabulary.form", err.getvalue())
        self.assertEqual(json.loads((root / rj.REL).read_text())["entries"], [])

    def test_every_seeded_term_is_accepted_and_spacing_and_case_are_normalised(self):
        for field, terms in rj.SEED_VOCABULARY.items():
            for t in terms:
                self.add(PAGE, field, t)
        e = self.add(PAGE, "form", "  Free   Verse ")
        self.assertEqual(e["value"], "free verse")
        self.assertEqual(len(self.doc()["entries"]), 9)

    def test_vocab_add_appends_a_term_that_add_then_accepts(self):
        with self.assertRaises(rj.Refused):
            self.add(PAGE, "form", "ballad")
        self.assertTrue(rj.vocab_add(self.path, "form", "ballad", PAGES))
        self.assertFalse(rj.vocab_add(self.path, "form", "ballad", PAGES))
        self.assertEqual(self.doc()["vocabulary"]["form"][-1], "ballad")
        self.assertEqual(self.doc()["vocabulary"]["form"][:4], rj.SEED_VOCABULARY["form"])
        self.add(PAGE, "form", "ballad")
        with self.assertRaises(rj.Refused):
            rj.vocab_add(self.path, "form", "Ballad!", PAGES)

    def test_other_bad_inputs_are_refused(self):
        for args in ((PAGE, "metre", "iambic"), ("no-such-page", "form", "iambic"),
                     (PAGE, "form", "iambic", "2026-02-30"), (PAGE, "form", "iambic", "2026-12-01", "email")):
            with self.assertRaises(rj.Refused, msg=args):
                self.add(*args)
        self.assertEqual(self.doc()["entries"], [])


class AppendOnly(Base):
    def test_add_appends_numbered_entries_and_never_rewrites_one(self):
        self.add(PAGE, "form", "iambic", "2026-12-01")
        first = self.doc()["entries"]
        self.add(OTHER, "mode", "romantic", "2026-12-02", "site")
        self.add(PAGE, "form", "iambic", "2026-12-03", "other")
        entries = self.doc()["entries"]
        self.assertEqual(entries[:1], first)
        self.assertEqual([e["n"] for e in entries], [1, 2, 3])
        self.assertEqual(entries[1], {"n": 2, "page": OTHER, "field": "mode", "value": "romantic",
                                      "date": "2026-12-02", "source": "site"})

    def test_a_rewritten_or_removed_entry_or_term_is_found(self):
        self.add(PAGE, "form", "iambic")
        self.add(PAGE, "form", "stress")
        before = self.doc()
        rewritten = json.loads(json.dumps(before))
        rewritten["entries"][0]["value"] = "stress"
        self.assertEqual(rj.append_only_problems(before, rewritten), ["entries[0] was rewritten (the record is append-only)"])
        removed = json.loads(json.dumps(before))
        removed["entries"].pop()
        self.assertTrue(any("removed" in p for p in rj.append_only_problems(before, removed)))
        term = json.loads(json.dumps(before))
        term["vocabulary"]["mode"].remove("romantic")
        self.assertTrue(any("vocabulary.mode" in p for p in rj.append_only_problems(before, term)))
        appended = json.loads(json.dumps(before))
        appended["entries"].append({"n": 3, "page": OTHER, "field": "mode", "value": "aphorism",
                                    "date": "2026-12-01", "source": "site"})
        self.assertEqual(rj.append_only_problems(before, appended), [])

    def test_check_refuses_a_change_that_rewrote_the_base_record(self):
        import subprocess
        repo = self.d / "repo"
        (repo / rj.REL).parent.mkdir(parents=True)
        git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)  # noqa: E731
        git("init", "-q", "-b", "main")
        git("config", "user.email", "test" + "@" + "example.invalid")
        git("config", "user.name", "test")
        self.add(PAGE, "form", "iambic")
        shutil.copy(self.path, repo / rj.REL)
        git("add", ".")
        git("commit", "-q", "-m", "base")
        self.assertEqual(rj.check(repo, base_ref="main"), [])
        doc = self.doc()
        doc["entries"][0]["value"] = "stress"
        rj.write(repo / rj.REL, doc)
        self.assertEqual(rj.check(repo, base_ref="main"),
                         [f"{rj.REL.as_posix()}: entries[0] was rewritten (the record is append-only)"])

    def git_repo(self):
        import subprocess
        repo = self.d / "repo"
        (repo / rj.REL).parent.mkdir(parents=True)
        git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)  # noqa: E731
        git("init", "-q", "-b", "trunk")
        git("config", "user.email", "test" + "@" + "example.invalid")
        git("config", "user.name", "test")
        return repo, git

    def test_check_names_a_base_that_is_not_a_commit(self):
        repo, git = self.git_repo()
        shutil.copy(self.path, repo / rj.REL)
        git("add", ".")
        git("commit", "-q", "-m", "base")
        self.assertEqual(rj.check(repo, base_ref="no-such-ref"),
                         [f"{rj.REL.as_posix()}: base 'no-such-ref' is not a commit; cannot check append-only"])
        self.assertEqual(rj.check(repo, base_ref=None), [])

    def test_check_falls_back_to_main_and_notes_a_checkout_without_either(self):
        repo, git = self.git_repo()
        self.add(PAGE, "form", "iambic")
        shutil.copy(self.path, repo / rj.REL)
        git("add", ".")
        git("commit", "-q", "-m", "base")
        notes = []
        self.assertEqual(rj.check(repo, report=notes.append), [])
        self.assertEqual(notes, ["append-only: no origin/main or main in this checkout (shallow clone); file checked alone"])
        git("branch", "main")
        doc = self.doc()
        doc["entries"] = []
        rj.write(repo / rj.REL, doc)
        notes = []
        self.assertEqual(rj.check(repo, report=notes.append),
                         [f"{rj.REL.as_posix()}: entries removed: 1 before, 0 now (the record is append-only)"])
        self.assertEqual(notes, ["append-only: compared with main"])

    def test_a_base_without_the_record_counts_as_the_empty_record(self):
        repo, git = self.git_repo()
        (repo / "README").write_text("x")
        git("add", ".")
        git("commit", "-q", "-m", "base")
        git("branch", "main")
        self.add(PAGE, "form", "iambic")
        shutil.copy(self.path, repo / rj.REL)
        self.assertEqual(rj.check(repo), [])

    def test_a_base_record_that_is_not_json_is_a_problem(self):
        repo, git = self.git_repo()
        (repo / rj.REL).write_text("{")
        git("add", ".")
        git("commit", "-q", "-m", "base")
        git("branch", "main")
        shutil.copy(self.path, repo / rj.REL)
        found = rj.check(repo)
        self.assertEqual(len(found), 1)
        self.assertIn("the base record at main is not JSON", found[0])

    def test_check_py_prints_the_base_note(self):
        import check as check_py
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(check_py.verify_reader_judgements(ROOT), [])
        self.assertTrue(out.getvalue().startswith("reader judgements: append-only: "), out.getvalue())

    def test_an_entry_with_anything_beyond_the_five_fields_is_refused(self):
        self.add(PAGE, "form", "iambic")
        for key in ("name", "handle", "comment", "link", "text"):
            doc = self.doc()
            doc["entries"][0][key] = "x"
            self.assertTrue(rj.problems(doc, PAGES), key)
            self.path.write_text(json.dumps(doc))
            with self.assertRaises(rj.Refused, msg=key):
                rj.load(self.path, PAGES)
            schema = json.loads(rj.SCHEMA_PATH.read_text(encoding="utf-8"))
            self.assertIn(f"file.entries[0]: unexpected {key}", card_fields.check(doc, schema, "file"))
            doc["entries"][0].pop(key)
            self.path.write_text(json.dumps(doc))

    def test_numbering_gaps_are_found(self):
        self.add(PAGE, "form", "iambic")
        doc = self.doc()
        doc["entries"][0]["n"] = 2
        self.assertIn("entries[0]: n must be 1 (entries are numbered from 1 without gaps)", rj.problems(doc, PAGES))


class Tally(Base):
    def test_tally_counts_each_value_per_page_and_field(self):
        for v in ("iambic", "iambic", "stress"):
            self.add(PAGE, "form", v)
        self.add(PAGE, "mode", "aphorism")
        self.add(OTHER, "form", "free verse")
        doc = rj.load(self.path, PAGES)
        self.assertEqual(rj.tally(doc), {
            PAGE: {"form": {"iambic": 2, "stress": 1}, "mode": {"aphorism": 1}},
            OTHER: {"form": {"free verse": 1}}})
        self.assertEqual(rj.tally(doc, OTHER), {OTHER: {"form": {"free verse": 1}}})

    def test_tally_cli_prints_counts(self):
        root = self.d / "repo"
        (root / rj.REL).parent.mkdir(parents=True)
        self.add(PAGE, "form", "iambic")
        self.add(PAGE, "form", "iambic")
        shutil.copy(self.path, root / rj.REL)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(rj.main(["--root", str(root), "tally", "--page", PAGE]), 0)
        self.assertEqual(out.getvalue(), f"{PAGE}  form  iambic: 2\n")


class Apply(Base):
    def judgement(self):
        return json.loads(self.jpath.read_text(encoding="utf-8"))

    def test_nothing_is_applied_while_the_threshold_is_null(self):
        before = self.jpath.read_bytes()
        for _ in range(9):
            self.add(PAGE, "form", "iambic")
        self.assertIsNone(self.doc()["threshold"])
        self.assertEqual(rj.apply(self.path, self.jpath, PAGES), ["threshold is null (Left open 10): nothing applied"])
        self.assertEqual(self.jpath.read_bytes(), before)
        self.assertEqual(fp.load_judgement(self.jpath), {})

    def test_past_the_threshold_readers_value_is_written_with_its_count(self):
        self.set_threshold(3)
        for _ in range(2):
            self.add(PAGE, "form", "iambic")
        self.assertEqual(rj.apply(self.path, self.jpath, PAGES), [])
        self.assertEqual(self.judgement()["pages"], {})
        self.add(PAGE, "form", "iambic")
        self.add(PAGE, "form", "stress")
        self.assertEqual(rj.apply(self.path, self.jpath, PAGES), [f"{PAGE} form: iambic (readers, 3)"])
        self.assertEqual(self.judgement()["pages"], {PAGE: {"form": {"value": "iambic", "by": "readers", "count": 3}}})
        self.assertEqual(self.judgement()["schema"], fp.JUDGEMENT_SCHEMA)
        self.assertEqual(fp.load_judgement(self.jpath),
                         {PAGE: {"form": {"value": "iambic", "by": "readers", "count": 3}}})
        # the count follows new assignments; a re-run with nothing new changes nothing
        self.add(PAGE, "form", "iambic")
        rj.apply(self.path, self.jpath, PAGES)
        self.assertEqual(self.judgement()["pages"][PAGE]["form"]["count"], 4)
        before = self.jpath.read_bytes()
        self.assertEqual(rj.apply(self.path, self.jpath, PAGES), [])
        self.assertEqual(self.jpath.read_bytes(), before)

    def test_pages_are_written_in_notebook_order(self):
        order = rj.page_order(ROOT)
        self.assertLess(order.index(PAGE), order.index(OTHER))
        self.set_threshold(1)
        self.add(OTHER, "mode", "romantic")
        self.add(PAGE, "form", "iambic")
        rj.apply(self.path, self.jpath, PAGES, list(reversed(order)))
        self.assertEqual(list(self.judgement()["pages"]), [OTHER, PAGE])
        rj.apply(self.path, self.jpath, PAGES, order)
        self.add(PAGE, "form", "iambic")
        rj.apply(self.path, self.jpath, PAGES, order)
        self.assertEqual(list(self.judgement()["pages"]), [PAGE, OTHER])

    def test_a_tie_at_the_top_is_not_applied(self):
        self.set_threshold(2)
        for v in ("iambic", "stress", "iambic", "stress"):
            self.add(PAGE, "form", v)
        rj.apply(self.path, self.jpath, PAGES)
        self.assertEqual(self.judgement()["pages"], {})

    def test_an_author_value_survives_apply(self):
        j = self.judgement()
        j["pages"] = {PAGE: {"form": {"value": "free verse", "by": "author"}}}
        self.jpath.write_text(json.dumps(j, indent=1) + "\n")
        self.set_threshold(1)
        for _ in range(5):
            self.add(PAGE, "form", "iambic")
        self.add(PAGE, "mode", "romantic")
        report = rj.apply(self.path, self.jpath, PAGES)
        self.assertIn(f"{PAGE} form: kept (set by the author)", report)
        self.assertEqual(self.judgement()["pages"][PAGE], {
            "form": {"value": "free verse", "by": "author"},
            "mode": {"value": "romantic", "by": "readers", "count": 1}})

    def test_the_card_carries_a_readers_judgement_with_its_count(self):
        from PIL import Image
        inp = fp.Inputs(ROOT)
        inp.judgement = {PAGE: {"form": {"value": "iambic", "by": "readers", "count": 3}}}
        scan = inp.scan_path(PAGE)
        with Image.open(scan) as im:
            img = im.convert("RGB")
        card = fp.build_card(inp, PAGE, "2026-12-01", scan.read_bytes(), img)
        self.assertEqual(card["record"]["judgement"]["form"]["value"], {"value": "iambic", "by": "readers", "count": 3})
        self.assertEqual(dict(card["prosody"])["form"], "iambic · readers")
        self.assertEqual(fp.tags_for(inp.set, card)[-1], "#inkonpaper")
        self.assertEqual([p for p in card_fields.validate(card["record"]) if ".judgement" in p], [])

    def test_load_judgement_accepts_count_for_readers_only(self):
        ok = {"schema": fp.JUDGEMENT_SCHEMA, "pages": {PAGE: {"form": {"value": "iambic", "by": "readers", "count": 3}}}}
        self.jpath.write_text(json.dumps(ok))
        self.assertEqual(fp.load_judgement(self.jpath)[PAGE]["form"]["count"], 3)
        for bad in ({"value": "iambic", "by": "author", "count": 3},
                    {"value": "iambic", "by": "readers", "count": 0},
                    {"value": "iambic", "by": "readers", "count": "3"},
                    {"value": "iambic", "by": "readers", "count": True}):
            self.jpath.write_text(json.dumps({"schema": fp.JUDGEMENT_SCHEMA, "pages": {PAGE: {"form": bad}}}))
            with self.assertRaises(fp.Refused, msg=bad):
                fp.load_judgement(self.jpath)


class NoNames(Base):
    def test_the_cli_has_no_option_for_a_name_handle_comment_or_link(self):
        for opt in ("--name", "--handle", "--comment", "--link", "--text", "--url"):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit, msg=opt):
                rj.main(["--root", str(self.d), "add", "--page", PAGE, "--field", "form", "--value", "iambic",
                         "--date", "2026-12-01", "--source", "site", opt, "x"])

    def test_a_written_record_passes_the_public_guard_line_rules(self):
        for i, (f, v) in enumerate((("form", "iambic"), ("mode", "romantic"), ("form", "free verse"))):
            self.add(PAGE if i % 2 else OTHER, f, v, f"2026-12-0{i + 1}", rj.SOURCES[i])
        for path in (self.path, self.jpath):
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(pg.PRIVATE_KEY_RE.search(text), path.name)
            self.assertEqual(pg.name_findings(text, pg.recorded_credit(ROOT)), [], path.name)
        keys = {k for e in self.doc()["entries"] for k in e}
        self.assertEqual(keys, set(rj.ENTRY_KEYS))


if __name__ == "__main__":
    unittest.main()
