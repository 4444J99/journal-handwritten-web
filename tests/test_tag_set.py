"""The tag set per piece, from its metadata (journal-handwritten-web #287). One test per rule."""
import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_gate as gate  # noqa: E402
import facsimile_post as fp  # noqa: E402
import prosody  # noqa: E402
import tag_set  # noqa: E402

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"


def vocab(**over):
    doc = json.loads(tag_set.VOCAB_FILE.read_text(encoding="utf-8"))
    doc.update(over)
    return doc


def toy(maps, mx=5, mn=3, forbidden=("#versforms",)):
    """A vocabulary with the given {facet: map} (the other facets map nothing)."""
    return {"schema": tag_set.SCHEMA, "max": mx, "min": mn, "forbidden": list(forbidden),
            "facets": [{"facet": f, "source": "test", "map": dict(maps.get(f, {}))} for f in tag_set.FACETS]}


def quiet(fn, *a):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        res = fn(*a)
    return res, out.getvalue(), err.getvalue()


class Rules(unittest.TestCase):
    """derive(): each rule on its own."""

    def test_fixed_facet_order(self):
        v = toy({f: {f: "#" + f} for f in tag_set.FACETS}, mx=5)
        values = {f: [f] for f in reversed(tag_set.FACETS)}   # dict order does not matter
        self.assertEqual(tag_set.derive(values, v), ["#form", "#meter", "#discipline", "#genre", "#medium"])
        self.assertEqual(tag_set.FACETS, ("form", "meter", "discipline", "genre", "medium", "notebook"))

    def test_value_order_within_a_facet(self):
        v = toy({"discipline": {"a": "#a", "b": "#b"}})
        self.assertEqual(tag_set.derive({"discipline": ["b", "a"]}, v), ["#b", "#a"])

    def test_unmapped_value_gives_no_tag(self):
        v = toy({"meter": {"regular trimeter": "#trimeter"}})
        self.assertEqual(tag_set.derive({"meter": ["irregular", "undetermined", None, 3]}, v), [])
        self.assertEqual(tag_set.derive({}, v), [])

    def test_deduplicated(self):
        v = toy({"discipline": {"song lyric": "#songs"}, "genre": {"song lyric": "#songs", "letter": "#songs"}})
        self.assertEqual(tag_set.derive({"discipline": ["song lyric"], "genre": ["song lyric", "letter"]}, v),
                         ["#songs"])

    def test_capped_at_max_in_facet_order(self):
        v = toy({f: {f: "#" + f} for f in tag_set.FACETS}, mx=2)
        self.assertEqual(tag_set.derive({f: [f] for f in tag_set.FACETS}, v), ["#form", "#meter"])
        self.assertLessEqual(vocab()["max"], gate.TAGS_MAX)

    def test_forbidden_tag_never_used(self):
        v = toy({"notebook": {"C": "#VersForms"}, "medium": {"ink": "#handwriting"}})
        self.assertEqual(tag_set.derive({"notebook": ["C"], "medium": ["ink"]}, v), ["#handwriting"])

    def test_deterministic(self):
        inp = fp.Inputs(ROOT)
        v = tag_set.load_vocab()
        a = [tag_set.piece_tags(inp, it["id"], v) for it in inp.items]
        b = [tag_set.piece_tags(fp.Inputs(ROOT), it["id"], tag_set.load_vocab()) for it in inp.items]
        self.assertEqual(a, b)


class Vocabulary(unittest.TestCase):
    def test_repository_vocabulary_is_valid(self):
        self.assertEqual(tag_set.problems(vocab()), [])
        doc = tag_set.load_vocab()
        self.assertIn("#versforms", doc["forbidden"])
        for f in doc["facets"]:
            for tag in f["map"].values():
                self.assertRegex(tag, r"^#[a-z0-9]+$")

    def test_each_problem(self):
        good = vocab()
        cases = {
            "schema is not": dict(good, schema="x"),
            "max is not": dict(good, max=6),
            "min is not": dict(good, min=6),
            "forbidden is not a list": dict(good, forbidden="#versforms"),
            "forbidden must name #versforms": dict(good, forbidden=[]),
            "facets is not a list": dict(good, facets={}),
            "facets are not form": dict(good, facets=list(reversed(good["facets"]))),
            "source is missing": dict(good, facets=[dict(good["facets"][0], source="")] + good["facets"][1:]),
            "map is not an object": dict(good, facets=[dict(good["facets"][0], map=[])] + good["facets"][1:]),
            "not a tag of #": dict(good, facets=[dict(good["facets"][0], map={"x": "Couplets"})] + good["facets"][1:]),
            "maps to the forbidden tag": dict(good, facets=[dict(good["facets"][0], map={"x": "#versforms"})]
                                              + good["facets"][1:]),
        }
        for want, doc in cases.items():
            found = tag_set.problems(doc)
            self.assertTrue(any(want in p for p in found), (want, found))
        self.assertEqual(tag_set.problems([]), ["the vocabulary is not a JSON object"])
        self.assertTrue(tag_set.problems(dict(good, max=True)))
        self.assertTrue(tag_set.problems(dict(good, min=-1)))
        self.assertTrue(tag_set.problems(dict(good, facets=[1] + good["facets"][1:])))

    def test_load_refuses_invalid_and_unreadable(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tags.json"
            with self.assertRaisesRegex(tag_set.Invalid, "cannot read"):
                tag_set.load_vocab(p)
            p.write_text(json.dumps(vocab(max=9)))
            with self.assertRaisesRegex(tag_set.Invalid, "max is not"):
                tag_set.load_vocab(p)
            self.assertTrue(issubclass(tag_set.Invalid, ValueError))   # the package commands exit 64


class FromMetadata(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = fp.Inputs(ROOT)
        cls.v = tag_set.load_vocab()

    def test_piece_values_come_from_its_records(self):
        vals = tag_set.piece_values(self.inp, "p001")
        item = next(it for it in self.inp.items if it["id"] == "p001")
        pages = [p for p in self.inp.order if p in {v["page"] for v in item["versions"]}]
        self.assertEqual(pages[0], "diary1")
        forms, meters = [], []
        for p in pages:
            doc = prosody.for_page(ROOT, self.inp.canon, self.inp.reviews, p)
            m = doc["metre"]
            for xs, x in ((forms, doc["lines_per_stanza"]["kind"]),
                          (meters, " ".join(y for y in (m["guess"], m.get("length")) if y))):
                if x not in xs:
                    xs.append(x)
        self.assertEqual(vals["form"], forms)
        self.assertEqual(vals["meter"], meters)
        kind = next(it["kind"] for it in self.inp.items if it["id"] == "p001")
        self.assertEqual(vals["discipline"], [kind])
        self.assertEqual(vals["genre"], [kind])
        self.assertEqual(vals["medium"], [self.inp.set["object"]["medium"]])
        self.assertEqual(vals["notebook"], [self.inp.set["object"]["source"]])
        self.assertEqual(tag_set.piece_tags(self.inp, "p001", self.v), ["#poetry", "#handwriting", "#manuscript"])

    def test_form_and_meter_from_the_measurements(self):
        found = {}
        for pid in self.inp.order:
            vals = tag_set.page_values(self.inp, pid)
            for facet in ("form", "meter"):
                for value in vals[facet]:
                    found.setdefault((facet, value), pid)
        meters = {f["facet"]: f["map"] for f in self.v["facets"]}["meter"]
        # a metre the vocabulary maps gives its tag (one it does not map, e.g. monometer, gives none)
        regular = [(f, v) for f, v in found if f == "meter" and v in meters]
        self.assertTrue(regular)
        for facet, value in regular:
            self.assertIn("#" + value.split()[1], tag_set.page_tags(self.inp, found[(facet, value)], self.v))
        quatrain = found.get(("form", "uniform quatrain"))
        self.assertIsNotNone(quatrain)
        self.assertEqual(tag_set.page_tags(self.inp, quatrain, self.v)[0], "#quatrains")

    def test_piece_on_several_pages_reads_each_page(self):
        multi = next(it for it in self.inp.items if len({v["page"] for v in it["versions"]}) > 1)
        pages = [p for p in self.inp.order if p in {v["page"] for v in multi["versions"]}]
        vals = tag_set.piece_values(self.inp, multi["id"])
        want = []
        for p in pages:
            for x in tag_set.page_measures(self.inp, p)["form"]:
                if x not in want:
                    want.append(x)
        self.assertEqual(vals["form"], want)

    def test_page_tags_are_the_pieces_on_the_page(self):
        vals = tag_set.page_values(self.inp, "diary2")
        kinds = []
        for it in sorted(self.inp.items_on("diary2"), key=lambda it: it["id"]):
            if it.get("kind") not in kinds:
                kinds.append(it.get("kind"))
        self.assertEqual(vals["discipline"], kinds)

    def test_missing_or_stale_prosody_gives_no_form_or_meter(self):
        def refuse(*a):
            raise prosody.Refused("stale")
        with mock.patch.object(prosody, "for_page", refuse):
            self.assertEqual(tag_set.page_measures(self.inp, "diary1"), {"form": [], "meter": []})

    def test_unknown_piece_and_page(self):
        with self.assertRaises(KeyError):
            tag_set.piece_values(self.inp, "p999")
        with self.assertRaises(KeyError):
            tag_set.page_values(self.inp, "diary999")

    def test_every_page_within_the_limit_and_never_versforms(self):
        for pid in self.inp.order:
            tags = tag_set.page_tags(self.inp, pid, self.v)
            self.assertLessEqual(len(tags), gate.TAGS_MAX, pid)
            self.assertEqual(len(tags), len(set(tags)), pid)
            self.assertNotIn("#versforms", [t.lower() for t in tags], pid)


class Report(unittest.TestCase):
    def test_lists_pieces_with_too_few_tags(self):
        inp = fp.Inputs(ROOT)
        v = tag_set.load_vocab()
        r = tag_set.report(inp, v)
        self.assertEqual(r["pieces"], len(inp.items))
        listed = {s["piece"] for s in r["short"]}
        for it in inp.items:
            n = len(tag_set.piece_tags(inp, it["id"], v))
            self.assertEqual(it["id"] in listed, n < v["min"], it["id"])
        for s in r["short"]:
            self.assertEqual(s["count"], len(s["tags"]))
            self.assertTrue(s["empty"])
        text = tag_set.report_text(r)
        self.assertTrue(text.endswith(f"{len(r['short'])} of {r['pieces']} pieces have fewer than {v['min']} tags\n"))
        self.assertEqual(tag_set.report_text({"short": [], "pieces": 0, "min": 3}),
                         "0 of 0 pieces have fewer than 3 tags\n")

    def test_none_listed_when_min_is_zero(self):
        self.assertEqual(tag_set.report(fp.Inputs(ROOT), vocab(min=0))["short"], [])


class Package(unittest.TestCase):
    def test_package_carries_the_launch_tags_not_the_vocabulary(self):
        # since #253 the post carries the five tags derived from the record (facsimile_post.tags_for);
        # this vocabulary is a per-piece report and no longer an input of the package
        inp = fp.Inputs(ROOT, DB)
        with tempfile.TemporaryDirectory() as d:
            fp.build(inp, "diary2", "2026-12-01", Path(d))
            tags = (Path(d) / "tags.txt").read_text().split()
            card = json.loads((Path(d) / "card.json").read_text())
            self.assertEqual(tags, fp.tags_for(inp.set, card))
            man = json.loads((Path(d) / "manifest.json").read_text())
            self.assertNotIn("release/facsimile/tags.json", man["inputs"])
            self.assertTrue((Path(d) / "caption.txt").read_text().endswith(" ".join(tags) + "\n"))

    def test_audit_refuses_other_tags(self):
        import public_audit
        inp = fp.Inputs(ROOT, DB)
        with tempfile.TemporaryDirectory() as d:
            fp.build(inp, "diary1", "2026-12-01", Path(d))
            self.assertNotIn("tags.txt: not the tags derived from the record", public_audit.audit_package(d))
            with mock.patch.object(fp, "tags_for", lambda set_doc, card: ["#a", "#b", "#c", "#d", "#e"]):
                other = Path(d) / "other"
                fp.build(fp.Inputs(ROOT, DB), "diary1", "2026-12-01", other)
            self.assertIn("tags.txt: not the tags derived from the record", public_audit.audit_package(other))

    def test_invalid_vocabulary_stops_the_package_command(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "tags.json"
            bad.write_text(json.dumps(vocab(forbidden=[])))
            real = tag_set.load_vocab
            with mock.patch.object(tag_set, "load_vocab", lambda path=None: real(bad)):
                code, _, err = quiet(fp.main, ["page", "diary1", "--date", "2026-12-01", "--out", str(Path(d) / "p")])
            self.assertEqual(code, 64)
            self.assertIn("forbidden must name #versforms", err)


class CommandLine(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(quiet(tag_set.main, ["check"])[:2], (0, "OK\n"))
        self.assertEqual(quiet(tag_set.main, ["piece", "p001"])[:2], (0, "#poetry #handwriting #manuscript\n"))
        self.assertEqual(quiet(tag_set.main, ["page", "diary1"])[:2], (0, "#poetry #handwriting #manuscript\n"))
        code, _, err = quiet(tag_set.main, ["piece", "p999"])
        self.assertEqual(code, 64)
        self.assertIn("unknown piece p999", err)
        self.assertEqual(quiet(tag_set.main, ["page", "diary999"])[0], 64)
        self.assertEqual(quiet(tag_set.main, [])[0], 64)
        self.assertEqual(quiet(tag_set.main, ["--help"])[0], 0)
        import runpy
        with mock.patch.object(sys, "argv", ["tag_set.py", "check"]), self.assertRaises(SystemExit) as e:
            quiet(lambda: runpy.run_path(str(ROOT / "tools" / "tag_set.py"), run_name="__main__"))
        self.assertEqual(e.exception.code, 0)
        with tempfile.TemporaryDirectory() as d:
            js = Path(d) / "r.json"
            code, out, _ = quiet(tag_set.main, ["report", "--json", str(js)])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(js.read_text())["pieces"], len(fp.Inputs(ROOT).items))
            self.assertIn("pieces have fewer than", out)
            self.assertEqual(quiet(tag_set.main, ["report"])[1], out)
            bad = Path(d) / "tags.json"
            bad.write_text("{")
            with mock.patch.object(tag_set, "VOCAB_FILE", bad):
                code, _, err = quiet(tag_set.main, ["check"])
            self.assertEqual(code, 2)
            self.assertIn("invalid:", err)


if __name__ == "__main__":
    unittest.main()
