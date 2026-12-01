"""Tests for tools/reader_judgements.py (#421): readers' assignments of form and mode.

Covered: the vocabulary refusal, append-only (no entry rewritten), an author's value surviving
`apply`, nothing applied while the threshold is null, the committed file and its schema, and the
public guard finding nothing in a record (no names, handles, comment text or links are stored).
Page ids are taken from the committed source; no poem text appears here.
"""
import io
import json
import shutil
import subprocess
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

PAGES = ["pa", "pb", "pc"]


def committed_doc():
    return json.loads((ROOT / rj.REL).read_text(encoding="utf-8"))


def fresh():
    doc = committed_doc()
    doc["entries"] = []
    doc["threshold"] = None
    return doc


def add_many(doc, page, field, value, n, source="instagram"):
    for i in range(n):
        doc = rj.add(doc, page=page, field=field, value=value, date=f"2026-12-{i % 28 + 1:02d}", source=source, pages=PAGES)
    return doc


class Fixture:
    """A scratch checkout: tools, schema, a three-page canonical source, the two facsimile files."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "tools").mkdir()
        for name in ("reader_judgements.py", "card_fields.py"):
            shutil.copy(ROOT / "tools" / name, self.root / "tools" / name)
        (self.root / "schemas").mkdir()
        shutil.copy(ROOT / rj.SCHEMA_REL, self.root / rj.SCHEMA_REL)
        (self.root / "source").mkdir()
        (self.root / "source" / "canonical.json").write_text(json.dumps({"order": {"pages": PAGES}}), encoding="utf-8")
        (self.root / "release" / "facsimile").mkdir(parents=True)
        rj.write(self.root / rj.REL, fresh())
        rj.write(self.root / rj.JUDGEMENT_REL, {"schema": rj.JUDGEMENT_SCHEMA, "fields": ["form", "mode"], "pages": {}})

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True,
                       env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@users.noreply.github.com",
                            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@users.noreply.github.com",
                            "PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": self.tmp.name})

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "fixture")

    def run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = rj.main(["--root", str(self.root), *argv])
        return code, out.getvalue(), err.getvalue()

    def doc(self):
        return json.loads((self.root / rj.REL).read_text(encoding="utf-8"))

    def judgement(self):
        return json.loads((self.root / rj.JUDGEMENT_REL).read_text(encoding="utf-8"))

    def close(self):
        self.tmp.cleanup()


class CommittedFile(unittest.TestCase):
    def test_committed_record_is_empty_with_null_threshold_and_seeded_vocabulary(self):
        doc = committed_doc()
        self.assertEqual(rj.validate(doc, rj.page_ids(ROOT)), [])
        self.assertEqual(doc["entries"], [])
        self.assertIsNone(doc["threshold"])
        self.assertEqual(doc["vocabulary"], {"form": ["free verse", "blank verse", "iambic", "stress"],
                                             "mode": ["aphorism", "romantic", "expressionist", "modernist"]})

    def test_committed_record_matches_the_schema(self):
        schema = json.loads((ROOT / rj.SCHEMA_REL).read_text(encoding="utf-8"))
        self.assertEqual(card_fields.check(committed_doc(), schema, "doc"), [])
        self.assertEqual(rj.check(ROOT), [])

    def test_schema_refuses_any_other_entry_key(self):
        schema = json.loads((ROOT / rj.SCHEMA_REL).read_text(encoding="utf-8"))
        doc = add_many(fresh(), "pa", "form", "iambic", 1)
        for key in ("name", "handle", "comment", "text", "link", "url", "user"):
            bad = json.loads(json.dumps(doc))
            bad["entries"][0][key] = "x"
            self.assertTrue(card_fields.check(bad, schema, "doc"), key)
            self.assertTrue(rj.validate(bad, PAGES), key)


class Vocabulary(unittest.TestCase):
    def test_value_outside_the_vocabulary_is_refused(self):
        with self.assertRaises(rj.Refused):
            rj.add(fresh(), page="pa", field="form", value="sonnet", date="2026-12-01", source="site", pages=PAGES)
        with self.assertRaises(rj.Refused):  # a form term is not a mode term
            rj.add(fresh(), page="pa", field="mode", value="iambic", date="2026-12-01", source="site", pages=PAGES)

    def test_cli_refusal_exits_2_and_leaves_the_file(self):
        fx = Fixture()
        try:
            before = (fx.root / rj.REL).read_bytes()
            code, _, err = fx.run("add", "--page", "pa", "--field", "form", "--value", "sonnet",
                                  "--date", "2026-12-01", "--source", "instagram")
            self.assertEqual(code, 2)
            self.assertIn("vocabulary", err)
            self.assertEqual((fx.root / rj.REL).read_bytes(), before)
        finally:
            fx.close()

    def test_other_fields_are_refused(self):
        for kw in ({"page": "zz"}, {"field": "metre"}, {"date": "2026-02-30"}, {"source": "email"}):
            args = {"page": "pa", "field": "form", "value": "stress", "date": "2026-12-01", "source": "site"}
            args.update(kw)
            with self.assertRaises(rj.Refused, msg=kw):
                rj.add(fresh(), pages=PAGES, **args)

    def test_vocab_add_then_value_accepted(self):
        doc = rj.vocab_add(fresh(), field="form", value="sonnet")
        self.assertEqual(doc["vocabulary"]["form"][-1], "sonnet")
        doc = rj.add(doc, page="pa", field="form", value="sonnet", date="2026-12-01", source="site", pages=PAGES)
        self.assertEqual(rj.validate(doc, PAGES), [])
        with self.assertRaises(rj.Refused):
            rj.vocab_add(doc, field="form", value="Sonnet")


class AppendOnly(unittest.TestCase):
    def test_add_keeps_every_earlier_entry_unchanged(self):
        doc = add_many(fresh(), "pa", "form", "iambic", 2)
        snapshot = json.loads(json.dumps(doc["entries"]))
        doc2 = rj.add(doc, page="pb", field="mode", value="aphorism", date="2026-12-05", source="other", pages=PAGES)
        self.assertEqual(doc2["entries"][:2], snapshot)
        self.assertEqual(doc["entries"], snapshot)  # the input is not touched
        self.assertEqual([e["n"] for e in doc2["entries"]], [1, 2, 3])
        self.assertEqual(doc2["entries"][2]["prev"], rj.digest(snapshot[1]))
        self.assertEqual(rj.append_only_problems(doc, doc2), [])

    def test_rewritten_or_removed_entry_is_found(self):
        doc = add_many(fresh(), "pa", "form", "iambic", 3)
        bad = json.loads(json.dumps(doc))
        bad["entries"][0]["value"] = "stress"
        self.assertTrue(any("prev" in p for p in rj.validate(bad, PAGES)))
        self.assertTrue(rj.append_only_problems(doc, bad))
        gone = json.loads(json.dumps(doc))
        del gone["entries"][1]
        self.assertTrue(rj.validate(gone, PAGES))
        self.assertTrue(rj.append_only_problems(doc, gone))

    def test_check_compares_with_the_committed_version(self):
        fx = Fixture()
        try:
            for i in range(2):
                self.assertEqual(fx.run("add", "--page", "pa", "--field", "mode", "--value", "romantic",
                                        "--date", f"2026-12-0{i + 1}", "--source", "site")[0], 0)
            fx.git("init", "-q")
            fx.commit()
            self.assertEqual(rj.check(fx.root), [])
            # rewrite the last committed entry consistently (the chain alone cannot see it)
            doc = fx.doc()
            doc["entries"][-1]["value"] = "modernist"
            rj.write(fx.root / rj.REL, doc)
            self.assertEqual(rj.validate(doc, PAGES), [])
            self.assertTrue(any("rewritten" in p for p in rj.check(fx.root)))
            code, out, _ = fx.run("check")
            self.assertEqual(code, 1)
        finally:
            fx.close()


class Apply(unittest.TestCase):
    def test_nothing_applied_while_threshold_is_null(self):
        doc = add_many(fresh(), "pa", "form", "iambic", 50)
        self.assertEqual(rj.qualifying(doc), {})
        empty = {"schema": rj.JUDGEMENT_SCHEMA, "fields": ["form", "mode"], "pages": {}}
        self.assertEqual(rj.applied(doc, empty), (empty, []))
        fx = Fixture()
        try:
            rj.write(fx.root / rj.REL, doc)
            before = (fx.root / rj.JUDGEMENT_REL).read_bytes()
            code, out, _ = fx.run("apply")
            self.assertEqual(code, 0)
            self.assertIn("nothing is applied", out)
            self.assertEqual((fx.root / rj.JUDGEMENT_REL).read_bytes(), before)
        finally:
            fx.close()

    def test_null_threshold_removes_a_stray_readers_value(self):
        doc = add_many(fresh(), "pa", "form", "iambic", 3)
        j = {"schema": rj.JUDGEMENT_SCHEMA, "fields": ["form", "mode"],
             "pages": {"pa": {"form": {"value": "iambic", "by": "readers", "count": 3}}}}
        new, changes = rj.applied(doc, j)
        self.assertEqual(new["pages"], {})
        self.assertEqual(len(changes), 1)

    def test_threshold_applies_only_where_reached_and_not_tied(self):
        doc = fresh()
        doc = add_many(doc, "pa", "form", "iambic", 3)
        doc = add_many(doc, "pa", "mode", "aphorism", 2)
        doc = add_many(doc, "pb", "form", "stress", 3)
        doc = add_many(doc, "pb", "form", "free verse", 3)
        doc["threshold"] = 3
        self.assertEqual(rj.qualifying(doc), {"pa": {"form": {"value": "iambic", "by": "readers", "count": 3}}})

    def test_author_value_survives_apply(self):
        doc = add_many(fresh(), "pa", "form", "iambic", 5)
        doc = add_many(doc, "pa", "mode", "romantic", 5)
        doc["threshold"] = 3
        author = {"value": "free verse", "by": "author"}
        j = {"schema": rj.JUDGEMENT_SCHEMA, "fields": ["form", "mode"], "pages": {"pa": {"form": author}}}
        new, changes = rj.applied(doc, j)
        self.assertEqual(new["pages"]["pa"]["form"], author)
        self.assertEqual(new["pages"]["pa"]["mode"], {"value": "romantic", "by": "readers", "count": 5})
        self.assertEqual(changes, ["pa.mode: romantic by readers (5)"])
        self.assertEqual(j["pages"]["pa"], {"form": author})  # the input is not touched

    def test_apply_cli_writes_a_judgement_the_card_reads(self):
        fx = Fixture()
        try:
            doc = add_many(fresh(), "pb", "form", "blank verse", 3)
            doc["threshold"] = 3
            rj.write(fx.root / rj.REL, doc)
            rj.write(fx.root / rj.JUDGEMENT_REL, {"schema": rj.JUDGEMENT_SCHEMA, "fields": ["form", "mode"],
                                                  "pages": {"pb": {"mode": {"value": "aphorism", "by": "author"}}}})
            self.assertTrue(rj.check(fx.root))  # judgement.json is behind the record
            code, out, _ = fx.run("apply")
            self.assertEqual(code, 0, out)
            self.assertEqual(rj.check(fx.root), [])
            loaded = fp.load_judgement(fx.root / rj.JUDGEMENT_REL)
            self.assertEqual(loaded, {"pb": {"form": {"value": "blank verse", "by": "readers", "count": 3},
                                             "mode": {"value": "aphorism", "by": "author"}}})
            # the card record's judged field accepts it
            schema = json.loads((ROOT / card_fields.SCHEMA_PATH.relative_to(ROOT)).read_text(encoding="utf-8"))
            judged = {"value": loaded["pb"]["form"], "provenance": "release/facsimile/judgement.json"}
            self.assertEqual(card_fields._check(judged, {"$ref": "#/$defs/judged"}, schema, "j"), [])
        finally:
            fx.close()

    def test_judgement_loader_still_refuses_count_on_an_author_value(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "j.json"
            for bad in ({"value": "iambic", "by": "author", "count": 2},
                        {"value": "iambic", "by": "readers", "count": 0},
                        {"value": "iambic", "by": "readers", "count": "3"}):
                p.write_text(json.dumps({"schema": rj.JUDGEMENT_SCHEMA, "pages": {"pa": {"form": bad}}}))
                with self.assertRaises(fp.Refused, msg=bad):
                    fp.load_judgement(p)


class Tally(unittest.TestCase):
    def test_tally_counts_per_page_and_field(self):
        doc = add_many(fresh(), "pa", "form", "iambic", 2)
        doc = add_many(doc, "pa", "form", "stress", 1)
        doc = add_many(doc, "pb", "mode", "modernist", 1)
        self.assertEqual(rj.tally(doc), {"pa": {"form": {"iambic": 2, "stress": 1}}, "pb": {"mode": {"modernist": 1}}})
        self.assertEqual(rj.tally(doc, "pb"), {"pb": {"mode": {"modernist": 1}}})


class NoNames(unittest.TestCase):
    def test_public_guard_finds_nothing_in_a_record(self):
        doc = fresh()
        for f, values in doc["vocabulary"].items():
            for v in values:
                for src in rj.SOURCES:
                    doc = rj.add(doc, page="pa", field=f, value=v, date="2026-12-01", source=src, pages=PAGES)
        text = json.dumps(doc, indent=1)
        corpus = pg.Corpus(ROOT)
        credit = pg.recorded_credit(ROOT)
        findings = []
        for n, line in enumerate(text.splitlines(), 1):
            findings += pg.check_text_line(f"r:{n}", line, corpus=corpus, credit=credit, base_paths=set(),
                                           json_file=True, text_home=False)
        self.assertEqual(findings, [])
        # and nothing in an entry can carry who said it
        for e in doc["entries"]:
            self.assertEqual(set(e), rj.ENTRY_KEYS)
            self.assertFalse(set(e) & {"name", "handle", "user", "comment", "text", "link", "url"})


if __name__ == "__main__":
    unittest.main()
