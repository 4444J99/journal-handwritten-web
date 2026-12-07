"""third_party: undeclared file, stale entry, missing licence, unknown licence listed as waiting, notices, real build."""
import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import third_party as tp  # noqa: E402


def entry(**kw):
    e = {"id": "lib-a", "name": "Lib A", "version": "1.2.3", "source": "https://example.invalid/lib-a",
         "license": "MIT", "kind": "script", "requires_attribution": True, "paths": ["vendor/lib-a.js"]}
    e.update(kw)
    return e


def registry(*entries, first=("*.html",)):
    return {"first_party": list(first), "entries": list(entries)}


class Audit(unittest.TestCase):
    def kinds(self, files, reg):
        problems, _ = tp.audit({f: "0" for f in files}, reg)
        return sorted((k, s) for k, s, _m in problems)

    def test_clean_fixture(self):
        self.assertEqual(self.kinds(["index.html", "vendor/lib-a.js"], registry(entry())), [])

    def test_undeclared_file_fails(self):
        self.assertEqual(self.kinds(["index.html", "vendor/lib-a.js", "vendor/other.js"], registry(entry())),
                         [("undeclared", "vendor/other.js")])

    def test_stale_entry_fails(self):
        self.assertEqual(self.kinds(["index.html"], registry(entry())), [("stale", "lib-a")])

    def test_missing_fields_fail(self):
        for key in ("name", "version", "source", "license"):
            e = entry()
            del e[key]
            got = self.kinds(["index.html", "vendor/lib-a.js"], registry(e))
            self.assertEqual(got, [("incomplete", "lib-a")], key)
        self.assertEqual(self.kinds(["index.html"], registry(entry(paths=[]))), [("incomplete", "lib-a")])

    def test_licence_must_be_spdx_shaped_or_unknown(self):
        self.assertEqual(self.kinds(["index.html", "vendor/lib-a.js"], registry(entry(license="some free licence"))),
                         [("incomplete", "lib-a")])
        for ok in ("MIT", "OFL-1.1", "Apache-2.0 OR MIT", "unknown"):
            self.assertEqual(self.kinds(["index.html", "vendor/lib-a.js"], registry(entry(license=ok))), [], ok)

    def test_unknown_licence_is_listed_as_waiting_not_failed(self):
        reg = registry(entry(license="unknown"))
        self.assertEqual(self.kinds(["index.html", "vendor/lib-a.js"], reg), [])
        self.assertEqual([e["id"] for e in tp.waiting(reg)], ["lib-a"])
        text = tp.render_doc(reg)
        waiting = text.split("## Waiting on the author")[1].split("##")[0]
        self.assertIn("`lib-a`", waiting)
        self.assertNotIn("Nothing:", waiting)
        self.assertIn("Nothing:", tp.render_doc(registry(entry())).split("## Waiting on the author")[1])

    def test_file_in_first_party_and_an_entry_is_ambiguous(self):
        reg = registry(entry(paths=["*.html"]))
        self.assertEqual(self.kinds(["index.html"], reg), [("ambiguous", "index.html")])

    def test_duplicate_ids_fail(self):
        reg = registry(entry(), entry(paths=["vendor/b.js"]))
        self.assertIn(("incomplete", "lib-a"), self.kinds(["index.html", "vendor/lib-a.js", "vendor/b.js"], reg))

    def test_attribution_flag_must_be_boolean(self):
        self.assertEqual(self.kinds(["index.html", "vendor/lib-a.js"], registry(entry(requires_attribution="yes"))),
                         [("incomplete", "lib-a")])


class Notices(unittest.TestCase):
    def test_none_without_an_attribution_entry(self):
        self.assertIsNone(tp.notices_text(registry(entry(requires_attribution=False))))
        self.assertIsNone(tp.notices_text(registry()))

    def test_text_names_the_entry_and_appends_the_licence_file(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "LIC.txt").write_text("Licence body placeholder.\n")
            text = tp.notices_text(registry(entry(notice_file="LIC.txt"), entry(id="b", name="Lib B", requires_attribution=False,
                                                                                paths=["b.js"])), t)
        self.assertIn("Lib A 1.2.3", text)
        self.assertIn("https://example.invalid/lib-a", text)
        self.assertIn("Licence body placeholder.", text)
        self.assertNotIn("Lib B", text)

    def test_unreadable_notice_file_stops(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(tp.Stop):
                tp.notices_text(registry(entry(notice_file="missing.txt")), t)


class Main(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "release").mkdir()
        (self.root / "docs").mkdir()
        self.site = self.root / "built"
        (self.site / "vendor").mkdir(parents=True)
        (self.site / "index.html").write_text("x")
        (self.site / "vendor" / "lib-a.js").write_text("y")
        self.put(registry(entry()))

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, reg):
        (self.root / tp.REGISTRY).write_text(json.dumps(reg))

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = tp.main(["--root", str(self.root), *args])
        return rc, out.getvalue(), err.getvalue()

    def test_site_audit_passes_then_fails_on_a_new_file(self):
        self.assertEqual(self.run_main("--site", str(self.site))[0], 0)
        (self.site / "vendor" / "new.js").write_text("z")
        rc, out, _ = self.run_main("--site", str(self.site))
        self.assertEqual(rc, 1)
        self.assertIn("UNDECLARED", out)

    def test_write_then_registry_check_then_stale_doc(self):
        self.assertEqual(self.run_main("--write")[0], 0)
        self.assertEqual(self.run_main("--registry-only")[0], 0)
        (self.root / tp.DOC).write_text("old\n")
        rc, out, _ = self.run_main("--registry-only")
        self.assertEqual(rc, 1)
        self.assertIn("stale", out)

    def test_unreadable_registry_is_exit_2(self):
        (self.root / tp.REGISTRY).write_text("{")
        self.assertEqual(self.run_main("--site", str(self.site))[0], 2)


class Repository(unittest.TestCase):
    def test_registry_and_generated_page_are_current(self):
        self.assertEqual(tp.run_registry_check(ROOT), [])

    def test_the_real_build_ships_nothing_undeclared(self):
        reg = tp.load_registry(ROOT)
        with tempfile.TemporaryDirectory() as t:
            tp.build_to(t, ROOT)
            files = tp.shipped_files(t)
            self.assertEqual(sorted(files.keys() & {tp.NOTICES}), [tp.NOTICES] if tp.notices_text(reg, ROOT) else [])
        problems, _ = tp.audit(files, reg)
        self.assertEqual(problems, [])

    def test_a_registry_with_an_attribution_entry_puts_the_notices_in_the_build(self):
        import build_public
        reg = copy.deepcopy(tp.load_registry(ROOT))
        reg["entries"].append(entry(paths=["nothing/*"]))
        orig = tp.load_registry
        tp.load_registry = lambda root=ROOT: reg
        try:
            with tempfile.TemporaryDirectory() as t:
                build_public.build(t, [], webp=False, rename_fonts=False)
                self.assertTrue((Path(t) / tp.NOTICES).is_file())
                self.assertIn("Lib A 1.2.3", (Path(t) / tp.NOTICES).read_text())
        finally:
            tp.load_registry = orig

    def test_no_notices_file_when_no_entry_requires_attribution(self):
        import build_public
        with tempfile.TemporaryDirectory() as t:
            build_public.build(t, [], webp=False, rename_fonts=False)
            self.assertFalse((Path(t) / tp.NOTICES).exists())


if __name__ == "__main__":
    unittest.main()


class Patterns(unittest.TestCase):
    def test_star_stays_in_one_folder(self):
        self.assertTrue(tp.matches("a.js", ["*.js"]))
        self.assertFalse(tp.matches("vendor/new-library.js", ["*.js"]))
        self.assertTrue(tp.matches("img/p/x.jpg", ["img/**/*.jpg"]))
        self.assertTrue(tp.matches("img/x.jpg", ["img/**/*.jpg"]))
        self.assertFalse(tp.matches("img/p/x.js", ["img/**/*.jpg"]))

    def test_a_vendored_script_in_the_real_registry_is_undeclared(self):
        reg = tp.load_registry(ROOT)
        problems, _ = tp.audit({"vendor/new-library.js": "0", "img/z/new-library.js": "0"}, reg)
        self.assertEqual(sorted(s for k, s, _m in problems if k == "undeclared"), ["img/z/new-library.js", "vendor/new-library.js"])
