"""Discourse track scaffold (journal-handwritten-web #269): no entry renders without its label and method.

Every fixture here is built in a temporary folder and marked "fixture": true; no commentary
is committed. The fixture text is a placeholder, not commentary on any piece.
"""
import copy
import io
import json
import re
import sys
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stdout
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import discourse as dc  # noqa: E402

METHOD = {
    "id": "fixture-method",
    "name": "Fixture method",
    "voice": "critical",
    "description": "Fixture description.",
    "derivedFrom": ["Fixture Source"],
    "declared": "2026-12-01",
    "fixture": True,
}
ENTRY = {
    "format": dc.ENTRY_FORMAT,
    "formatVersion": dc.FORMAT_VERSION,
    "id": "fixture-entry",
    "pieceId": "p001",
    "versionId": "p001-a-0",
    "method": "fixture-method",
    "label": dc.LABEL,
    "prompt": "Fixture prompt.",
    "model": "fixture-model",
    "date": "2026-12-01",
    "status": "public",
    "text": ["Fixture paragraph one.", "Fixture paragraph two."],
    "fixture": True,
}
CANONICAL = {"pieces": [{"id": "p001", "versionIds": ["p001-a-0"]}, {"id": "p002", "versionIds": ["p002-b-0"]}]}


def quiet(fn, *a, **k):
    with redirect_stdout(io.StringIO()) as out:
        rc = fn(*a, **k)
    return rc, out.getvalue()


class Blocks(HTMLParser):
    """Each <article class="entry">: its visible text."""

    def __init__(self):
        super().__init__()
        self.articles, self.depth, self.buf = [], 0, None

    def handle_starttag(self, tag, attrs):
        if tag == "article" and ("class", "entry") in attrs:
            self.buf, self.depth = [], 1
        elif self.buf is not None and tag == "article":
            self.depth += 1

    def handle_endtag(self, tag):
        if self.buf is not None and tag == "article":
            self.depth -= 1
            if self.depth == 0:
                self.articles.append(" ".join(self.buf))
                self.buf = None

    def handle_data(self, data):
        if self.buf is not None and data.strip():
            self.buf.append(data.strip())


def articles(html_text):
    p = Blocks()
    p.feed(html_text)
    return p.articles


class Repo:
    """A throwaway checkout: canonical pieces, a methods registry and entry files."""

    def __init__(self, methods=(), entries=()):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "source").mkdir()
        (self.root / "source" / "canonical.json").write_text(json.dumps(CANONICAL))
        self.write_methods(list(methods))
        for e in entries:
            self.write_entry(e)

    def write_methods(self, methods):
        d = self.root / dc.SOURCE_DIR
        d.mkdir(parents=True, exist_ok=True)
        (d / "methods.json").write_text(json.dumps(
            {"format": dc.METHODS_FORMAT, "formatVersion": dc.FORMAT_VERSION, "methods": methods}))

    def write_entry(self, e, piece=None, name=None):
        d = self.root / dc.ENTRIES_DIR / (piece or e.get("pieceId", "p001"))
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{name or e.get('id', 'x')}.json").write_text(json.dumps(e))

    def collect(self):
        return dc.collect(self.root, allow_fixture=True)

    def close(self):
        self.tmp.cleanup()


class RenderGuard(unittest.TestCase):
    methods = {"fixture-method": METHOD}

    def test_entry_renders_with_label_and_method(self):
        block = dc.render_entry(ENTRY, self.methods)
        (text,) = articles(block)
        self.assertIn(dc.LABEL, text)
        self.assertIn("Fixture method", text)
        self.assertIn('href="methods.html#fixture-method"', block)
        self.assertIn("fixture-model", text)
        self.assertIn("2026-12-01", text)
        self.assertIn("Fixture prompt.", text)

    def test_refuses_without_label(self):
        for label in (None, "", "machine generated", "AI"):
            e = dict(ENTRY)
            if label is None:
                e.pop("label")
            else:
                e["label"] = label
            with self.assertRaises(dc.Unrenderable):
                dc.render_entry(e, self.methods)

    def test_refuses_without_declared_method(self):
        for method in (None, "", "undeclared", 3):
            e = dict(ENTRY)
            if method is None:
                e.pop("method")
            else:
                e["method"] = method
            with self.assertRaises(dc.Unrenderable):
                dc.render_entry(e, self.methods)
        with self.assertRaises(dc.Unrenderable):
            dc.render_entry(ENTRY, {})

    def test_refuses_without_prompt_model_date_or_text(self):
        for key, bad in (("prompt", ""), ("model", " "), ("date", "2026-13-01"), ("text", []), ("text", [""])):
            e = dict(ENTRY)
            e[key] = bad
            with self.assertRaises(dc.Unrenderable, msg=key):
                dc.render_entry(e, self.methods)
            e.pop(key)
            with self.assertRaises(dc.Unrenderable, msg=key):
                dc.render_entry(e, self.methods)

    def test_text_is_escaped(self):
        e = dict(ENTRY, text=["<script>x</script>"], prompt="<b>p</b>")
        block = dc.render_entry(e, self.methods)
        self.assertNotIn("<script>", block)
        self.assertNotIn("<b>p</b>", block)


class BuildPages(unittest.TestCase):
    def test_every_rendered_entry_carries_label_and_method(self):
        m2 = dict(METHOD, id="fixture-poetic", name="Fixture poetic", voice="poetic")
        e2 = dict(ENTRY, id="fixture-entry-2", pieceId="p002", versionId="p002-b-0", method="fixture-poetic")
        repo = Repo([METHOD, m2], [ENTRY, e2])
        try:
            pages, entries, _, problems = repo.collect()
            self.assertEqual(problems, [])
            blocks = articles(pages[dc.INDEX_PAGE])
            self.assertEqual(len(blocks), 2)
            for text in blocks:
                self.assertTrue(text.startswith(dc.LABEL), text)
                self.assertRegex(text, r"Method (Fixture method|Fixture poetic)")
            self.assertEqual(len(re.findall(r'<article class="entry"', pages[dc.INDEX_PAGE])),
                             len(re.findall(r'href="methods\.html#', pages[dc.INDEX_PAGE])))
            self.assertIn('id="fixture-method"', pages[dc.METHODS_PAGE])
            self.assertIn('id="fixture-poetic"', pages[dc.METHODS_PAGE])
        finally:
            repo.close()

    def test_every_page_shows_the_label_band(self):
        repo = Repo()
        try:
            pages, _, _, problems = repo.collect()
            self.assertEqual(problems, [])
            for name, text in pages.items():
                body = text.split("<body>", 1)[1]
                self.assertTrue(body.lstrip().startswith(f'<p class="label" role="note"><span>{dc.LABEL}</span>'), name)
            self.assertIn("No entries.", pages[dc.INDEX_PAGE])
            self.assertIn("No methods declared.", pages[dc.METHODS_PAGE])
        finally:
            repo.close()

    def test_unlabelled_entry_refuses_the_whole_build(self):
        bad = dict(ENTRY, id="fixture-bad")
        bad.pop("label")
        repo = Repo([METHOD], [ENTRY, bad])
        try:
            pages, _, _, problems = repo.collect()
            self.assertIsNone(pages)
            self.assertTrue(any("missing label" in p for p in problems), problems)
        finally:
            repo.close()

    def test_entry_with_undeclared_method_refuses_the_whole_build(self):
        repo = Repo([], [ENTRY])
        try:
            pages, _, _, problems = repo.collect()
            self.assertIsNone(pages)
            self.assertTrue(any("is not declared" in p for p in problems), problems)
        finally:
            repo.close()

    def test_build_refuses_an_entry_that_slips_past_validation(self):
        bad = dict(ENTRY)
        bad.pop("label")
        with self.assertRaises(dc.Unrenderable):
            dc.build_pages([bad], {"fixture-method": METHOD}, ["fixture-method"], ["p001"])

    def test_drafts_are_not_shown(self):
        repo = Repo([METHOD], [dict(ENTRY, status="draft")])
        try:
            pages, entries, _, problems = repo.collect()
            self.assertEqual(problems, [])
            self.assertEqual(len(entries), 1)
            self.assertEqual(articles(pages[dc.INDEX_PAGE]), [])
        finally:
            repo.close()

    def test_deterministic(self):
        repo = Repo([METHOD], [ENTRY])
        try:
            self.assertEqual(repo.collect()[0], repo.collect()[0])
        finally:
            repo.close()


class Validation(unittest.TestCase):
    def problems(self, methods=(METHOD,), entries=(ENTRY,)):
        repo = Repo(list(methods), list(entries))
        try:
            return repo.collect()[3]
        finally:
            repo.close()

    def test_valid_fixture(self):
        self.assertEqual(self.problems(), [])

    def test_attribution_fields_are_refused(self):
        for key in ("critic", "author", "byline", "attributedTo"):
            ps = self.problems(entries=[dict(ENTRY, **{key: "Someone"})])
            self.assertTrue(any(f"unknown field {key!r}" in p for p in ps), (key, ps))

    def test_method_never_named_after_its_source(self):
        ps = self.problems(methods=[dict(METHOD, name="After fixture source")])
        self.assertTrue(any("real person's name" in p for p in ps), ps)

    def test_fixtures_refused_outside_tests(self):
        repo = Repo([METHOD], [ENTRY])
        try:
            problems = dc.collect(repo.root)[3]
            self.assertTrue(any("fixture method outside tests" in p for p in problems), problems)
        finally:
            repo.close()

    def test_unknown_piece_and_wrong_version(self):
        ps = self.problems(entries=[dict(ENTRY, pieceId="p999")])
        self.assertTrue(any("unknown pieceId" in p for p in ps), ps)
        ps = self.problems(entries=[dict(ENTRY, versionId="p002-b-0")])
        self.assertTrue(any("is not a version of p001" in p for p in ps), ps)

    def test_path_must_match_piece_and_id(self):
        repo = Repo([METHOD])
        try:
            repo.write_entry(ENTRY, piece="p002")
            ps = repo.collect()[3]
            self.assertTrue(any("path must be entries/p001/fixture-entry.json" in p for p in ps), ps)
        finally:
            repo.close()

    def test_bad_fields(self):
        cases = {
            "status": "published", "date": "2026-02-30", "prompt": "", "model": None,
            "text": "one string", "id": "Bad Id", "formatVersion": 2,
        }
        for key, bad in cases.items():
            self.assertNotEqual(self.problems(entries=[dict(ENTRY, **{key: bad})]), [], key)
        for key in ("voice", "declared", "derivedFrom", "description"):
            m = copy.deepcopy(METHOD)
            m[key] = {"voice": "neutral", "declared": "yesterday", "derivedFrom": "x", "description": ""}[key]
            self.assertNotEqual(self.problems(methods=[m], entries=[]), [], key)

    def test_json_null_sources_are_rejected(self):
        repo = Repo([METHOD], [])
        try:
            (repo.root / "source/discourse/methods.json").write_text("null")
            p = repo.root / "source/discourse/entries/p001/null.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("null")
            problems = repo.collect()[3]
            self.assertEqual(sum("JSON null is not an object" in x for x in problems), 2)
        finally:
            repo.close()

    def test_unversioned_entry_links_to_a_reader_version(self):
        unversioned = {k: v for k, v in ENTRY.items() if k != "versionId"}
        html = dc.render_entry(unversioned, {METHOD["id"]: METHOD}, {"p001": ["p001-a-0"]})
        self.assertIn('#piece/p001/p001-a-0"', html)
        # a piece with no versions, or one the repository does not hold, refuses rather than linking p001/None
        for versions in ({"p001": []}, {}, None):
            with self.assertRaises(dc.Unrenderable):
                dc.render_entry(unversioned, {METHOD["id"]: METHOD}, versions)

    def test_unversioned_entry_reads_the_repository_it_builds(self):
        # --repo: the version comes from that repository's canonical.json, not this checkout's
        other = {"pieces": [{"id": "p001", "versionIds": ["p001-elsewhere-0"]}, {"id": "p002", "versionIds": []}]}
        unversioned = {k: v for k, v in ENTRY.items() if k != "versionId"}
        repo = Repo([METHOD], [unversioned])
        try:
            (repo.root / "source" / "canonical.json").write_text(json.dumps(other))
            with mock.patch.object(dc, "load_pieces", wraps=dc.load_pieces) as loads:
                pages, _, _, problems = repo.collect()
            self.assertEqual(problems, [])
            self.assertIn('#piece/p001/p001-elsewhere-0"', pages[dc.INDEX_PAGE])
            self.assertEqual([c.args[0] for c in loads.call_args_list], [repo.root])
        finally:
            repo.close()

    def test_duplicate_method(self):
        ps = self.problems(methods=[METHOD, METHOD], entries=[])
        self.assertTrue(any("duplicate id" in p for p in ps), ps)


class Repository(unittest.TestCase):
    """The committed scaffold: empty of commentary, current, and off the poem's page."""

    def test_ships_empty(self):
        methods = json.loads((ROOT / dc.METHODS_FILE).read_text())
        self.assertEqual(methods["methods"], [])
        entries = ROOT / dc.ENTRIES_DIR
        self.assertEqual([p for p in entries.rglob("*.json")] if entries.is_dir() else [], [])
        self.assertEqual(articles((ROOT / dc.OUT_DIR / dc.INDEX_PAGE).read_text()), [])

    def test_check_passes(self):
        self.assertEqual(dc.check(ROOT), [])

    def test_build_cli_reports_up_to_date(self):
        rc, out = quiet(dc.main, ["build"])
        self.assertEqual(rc, 0, out)

    def test_poem_pages_do_not_reference_the_section(self):
        self.assertEqual(dc.poem_page_references(ROOT), [])
        repo = Repo()
        try:
            (repo.root / "site").mkdir()
            (repo.root / "site" / "index.html").write_text('<a href="discourse/index.html">x</a>')
            self.assertEqual(len(dc.poem_page_references(repo.root)), 1)
        finally:
            repo.close()

    def test_stray_and_stale_outputs_are_reported(self):
        repo = Repo()
        try:
            pages = repo.collect()[0]
            out = repo.root / dc.OUT_DIR
            out.mkdir(parents=True)
            for name, text in pages.items():
                (out / name).write_text(text)
            self.assertEqual(dc.stale_outputs(repo.root, pages), [])
            (out / "extra.html").write_text("x")
            (out / dc.INDEX_PAGE).write_text("changed")
            ps = dc.stale_outputs(repo.root, pages)
            self.assertTrue(any("not produced" in p for p in ps), ps)
            self.assertTrue(any("stale" in p for p in ps), ps)
        finally:
            repo.close()


if __name__ == "__main__":
    unittest.main()
