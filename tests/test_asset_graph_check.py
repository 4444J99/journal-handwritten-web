"""tools/asset_graph_check.py (#691): a small synthetic site, one fault at a time, then the real builds.

    python3 -m unittest tests.test_asset_graph_check -v
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import asset_graph_check as ag  # noqa: E402

BASE = "https://site.example"
INDEX = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>t</title>
<link rel="manifest" href="manifest.webmanifest"><link rel="stylesheet" href="style.css">
<style>.a{background:url("img/inline.png")}</style></head>
<body style="background:url(img/attr.png)">
<img src="img/one.png" srcset="img/two.png 1x, img/three.png 2x"><a href="sub/">s</a>
<script src="app.mjs" type="module"></script></body></html>"""
FILES = {
    "index.html": INDEX,
    "style.css": '@import "more.css"; .b{background:url(\'img/css.png\')} .c{background:url(data:image/png;base64,AAAA)}',
    "more.css": "p{margin:0}",
    "app.mjs": 'import "./lib.mjs"; fetch("data/list.json"); navigator.serviceWorker.register("sw.js"); const u = `img/g${n}.png`; const p = "img/dir/" + x; // "img/comment.png"',
    "lib.mjs": "export const x = 1;",
    "manifest.webmanifest": '{"start_url":"./","icons":[{"src":"icons/i.png"}]}',
    "sw.js": "const PRECACHE = [\n  'index.html',\n  'data/list.json',\n];\nconst PRECACHE_OPTIONAL = [\n  'lib.mjs',\n];\n",
    "sub/index.html": '<!doctype html><title>s</title><a href="../index.html">home</a><img src="../img/one.png">',
    "data/list.json": '{"a": "img/json.png", "name": "plain words.png", "bare": "one.png"}',
    "feed.xml": f'<feed xmlns="http://www.w3.org/2005/Atom"><link href="{BASE}/sub/"/></feed>',
    "404.html": "<!doctype html><title>x</title>",
}
IMAGES = ["img/inline.png", "img/attr.png", "img/one.png", "img/two.png", "img/three.png", "img/css.png", "img/g1.png",
          "img/g2.png", "img/dir/a.png", "img/dir/b.png", "img/json.png", "icons/i.png"]
ALLOW = {"404.html": "host page", "feed.xml": "found by address"}


class Site(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="asset-graph-"))
        self.out = self.tmp / "out"
        self.src = self.tmp / "src"
        self.src.mkdir()
        for rel, text in FILES.items():
            self.put(rel, text)
        for rel in IMAGES:
            self.put(rel, "x")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, rel, text, root=None):
        path = (root or self.out) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def audit(self, allow=ALLOW, **kw):
        return ag.audit(self.out, BASE, allow, **kw)

    def edit(self, rel, old, new):
        path = self.out / rel
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new), encoding="utf-8")


class CleanSite(Site):
    def test_clean_site_has_no_findings(self):
        res = self.audit(site_root=self.src)
        self.assertEqual(([], []), (res.dangling, res.orphans))
        self.assertEqual({"404.html", "feed.xml"}, res.allow_used)

    def test_every_reference_kind_reaches_its_file(self):
        # remove each image in turn: its kind of reference must then dangle or orphan nothing else
        for rel, kind in (("img/inline.png", "<style>"), ("img/attr.png", "style attribute"), ("img/css.png", "css url()"),
                          ("img/json.png", "json"), ("icons/i.png", "manifest")):
            (self.out / rel).unlink()
            res = self.audit(site_root=self.src)
            self.assertEqual([rel], [d.split(": ")[1].split(" ")[0] for d in res.dangling], kind)
            self.put(rel, "x")


class Dangling(Site):
    def test_dangling_image(self):
        self.edit("index.html", 'src="img/one.png"', 'src="img/nine.png"')
        res = self.audit(site_root=self.src)
        self.assertEqual(["index.html: img/nine.png (html reference) opens no file in the build"], res.dangling)
        self.assertNotIn("img/one.png", res.orphans)  # sub/index.html still references it

    def test_srcset_with_several_candidates_checks_each(self):
        (self.out / "img/three.png").unlink()
        res = self.audit(site_root=self.src)
        self.assertEqual(["index.html: img/three.png (html reference) opens no file in the build"], res.dangling)

    def test_srcset_candidate_that_nothing_else_references_is_not_an_orphan(self):
        self.assertNotIn("img/two.png", self.audit().orphans)

    def test_css_url_and_import(self):
        (self.out / "more.css").unlink()
        (self.out / "img/css.png").unlink()
        res = self.audit(site_root=self.src)
        self.assertEqual({"style.css: more.css (css reference) opens no file in the build",
                          "style.css: img/css.png (css reference) opens no file in the build"}, set(res.dangling))

    def test_data_uri_and_external_address_are_not_references(self):
        self.edit("index.html", "<script", '<img src="https://other.example/x.png"><img src="data:image/png;base64,AA"><script')
        self.assertEqual([], self.audit(site_root=self.src).dangling)

    def test_relative_reference_resolves_from_the_page_directory(self):
        self.edit("sub/index.html", "../img/one.png", "img/one.png")
        self.assertEqual(["sub/index.html: img/one.png (html reference) opens no file in the build"], self.audit().dangling)

    def test_directory_address_opens_its_index(self):
        (self.out / "sub/index.html").unlink()
        self.assertIn("index.html: sub/ (html reference) opens no file in the build", self.audit().dangling)

    def test_manifest_icon_and_json_value(self):
        self.edit("manifest.webmanifest", "icons/i.png", "icons/missing.png")
        self.assertTrue(any("icons/missing.png" in d for d in self.audit().dangling))

    def test_json_words_and_bare_names_are_not_references(self):
        self.assertEqual([], self.audit().dangling)

    def test_feed_and_sitemap_links_under_the_origin(self):
        self.edit("feed.xml", f"{BASE}/sub/", f"{BASE}/nowhere/")
        self.assertTrue(any("feed.xml: /nowhere/" in d for d in self.audit().dangling))
        self.put("sitemap.xml", f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>{BASE}/#piece/a/b</loc></url>'
                                f'<url><loc>https://other.example/zz</loc></url></urlset>')
        self.assertFalse(any("sitemap.xml" in d for d in self.audit({**ALLOW, "sitemap.xml": "x"}).dangling))

    def test_unreadable_json_is_a_finding(self):
        self.put("data/list.json", "{not json")
        self.assertTrue(any(d.startswith("data/list.json: <unreadable") for d in self.audit().dangling))


class JavaScript(Site):
    def test_import_and_template_pattern_and_prefix_reach_files(self):
        res = self.audit(site_root=self.src)
        self.assertEqual([], res.orphans)  # img/g1.png and g2 via the template, img/dir/* via the prefix, lib.mjs via import

    def test_comments_are_not_references(self):
        self.put("img/comment.png", "x")
        self.assertIn("img/comment.png", self.audit().orphans)

    def test_literal_for_a_file_the_build_left_out_is_a_note_when_the_source_has_it(self):
        self.put("data/other.json", "{}", root=self.src)
        self.edit("app.mjs", 'fetch("data/list.json")', 'fetch("data/list.json"); fetch("data/other.json")')
        res = self.audit(site_root=self.src)
        self.assertEqual([], res.dangling)
        self.assertTrue(any("data/other.json is left out of this build" in n for n in res.notes))

    def test_literal_for_a_file_neither_the_build_nor_the_source_has_fails(self):
        self.edit("app.mjs", 'fetch("data/list.json")', 'fetch("data/list.json"); fetch("data/typo.json")')
        self.assertEqual(["app.mjs: data/typo.json (js reference) opens no file in the build"], self.audit(site_root=self.src).dangling)

    def test_strings_that_are_not_addresses_of_the_site_are_ignored(self):
        self.edit("app.mjs", "// ", 'const m = "image/webp", n = "assets/source.jpg", k = "cards.json"; // ')
        self.assertEqual([], self.audit(site_root=self.src).dangling)

    def test_template_that_matches_nothing_is_not_dangling(self):
        self.edit("app.mjs", "img/g${n}.png", "img/h${n}.png")
        res = self.audit(site_root=self.src)
        self.assertEqual([], res.dangling)
        self.assertIn("img/g1.png", res.orphans)


class ReviewFindings(Site):
    def test_static_import_resolves_from_the_importing_module_only(self):
        self.put("sub/app.mjs", 'import "./lib.mjs";')
        self.edit("sub/index.html", "<img", '<script type="module" src="app.mjs"></script><img')
        res = self.audit(site_root=self.src)
        self.assertEqual(["sub/app.mjs: ./lib.mjs (module reference) opens no file in the build"], res.dangling)

    def test_missing_static_import_fails_even_if_the_source_has_it_but_dynamic_import_is_soft(self):
        self.put("gone.mjs", "x", root=self.src)
        self.edit("app.mjs", 'import "./lib.mjs";', 'import "./lib.mjs"; import x from "./gone.mjs"; await import("./later.mjs");')
        self.put("later.mjs", "x", root=self.src)
        res = self.audit(site_root=self.src)
        self.assertEqual(["app.mjs: ./gone.mjs (module reference) opens no file in the build"], res.dangling)

    def test_root_relative_and_absolute_static_imports_are_strict(self):
        self.put("gone.mjs", "x", root=self.src)
        for spec in ("/gone.mjs", f"{BASE}/gone.mjs"):
            self.edit("app.mjs", 'import "./lib.mjs";', f'import "./lib.mjs"; import y from "{spec}";')
            res = self.audit(site_root=self.src)
            self.assertEqual(["app.mjs: /gone.mjs (module reference) opens no file in the build"], res.dangling, spec)
            self.edit("app.mjs", f' import y from "{spec}";', "")

    def test_absolute_same_origin_javascript_url_is_checked(self):
        self.edit("app.mjs", 'fetch("data/list.json")', f'fetch("{BASE}/data/typo.json")')
        self.assertEqual([f"app.mjs: /data/typo.json (js reference) opens no file in the build"], self.audit(site_root=self.src).dangling)

    def test_srcset_data_url_with_a_comma(self):
        self.edit("index.html", 'srcset="img/two.png 1x,', 'srcset="data:image/png;base64,AAAA 1x, img/two.png 1x,')
        self.assertEqual([], self.audit(site_root=self.src).dangling)

    def test_css_comment_is_not_a_reference(self):
        self.put("more.css", '/* background:url("img/old.png") */ p{margin:0}')
        self.assertEqual([], self.audit(site_root=self.src).dangling)

    def test_manifest_bare_filenames_are_checked(self):
        self.put("manifest.webmanifest", '{"start_url":"missing.html","icons":[{"src":"missing.png"}]}')
        self.assertEqual({"manifest.webmanifest: missing.html (manifest reference) opens no file in the build",
                          "manifest.webmanifest: missing.png (manifest reference) opens no file in the build"}, set(self.audit().dangling))

    def test_quote_inside_a_regular_expression_does_not_hide_a_later_reference(self):
        self.edit("app.mjs", 'fetch("data/list.json")', 'const q = /"/; fetch("data/typo.json")')
        self.assertEqual(["app.mjs: data/typo.json (js reference) opens no file in the build"], self.audit(site_root=self.src).dangling)


class Query(Site):
    def test_static_import_with_a_query_string_is_still_strict(self):
        self.put("gone.mjs", "x", root=self.src)
        self.edit("app.mjs", 'import "./lib.mjs";', 'import "./lib.mjs"; import y from "./gone.mjs?v=1";')
        self.assertEqual(["app.mjs: ./gone.mjs (module reference) opens no file in the build"], self.audit(site_root=self.src).dangling)


class Reachability(Site):
    def test_assets_that_only_reference_each_other_are_orphans(self):
        self.put("a.mjs", 'import "./b.mjs";')
        self.put("b.mjs", 'import "./a.mjs";')
        self.assertEqual(["a.mjs", "b.mjs"], self.audit().orphans)

    def test_manifest_urls_resolve_from_the_manifest_directory_only(self):
        self.put("app/manifest.webmanifest", '{"icons":[{"src":"icons/i.png"}]}')
        self.edit("index.html", 'href="manifest.webmanifest"', 'href="app/manifest.webmanifest"')
        self.assertTrue(any("app/manifest.webmanifest: icons/i.png" in d for d in self.audit().dangling))


class BaseAndComments(Site):
    def test_base_href_changes_where_relative_references_resolve(self):
        self.put("assets/app.js", "x")
        self.put("index.html", '<!doctype html><html lang="en"><head><base href="/assets/"><title>t</title></head><body><script src="app.js"></script></body></html>')
        res = self.audit(site_root=self.src)
        self.assertNotIn("assets/app.js", res.orphans)
        self.assertEqual([], [d for d in res.dangling if d.startswith("index.html")])

    def test_commented_static_import_does_not_make_a_dynamic_import_strict(self):
        self.put("optional.mjs", "x", root=self.src)
        self.edit("app.mjs", 'import "./lib.mjs";', 'import "./lib.mjs"; // import "./optional.mjs";\nawait import("./optional.mjs");')
        self.assertEqual([], self.audit(site_root=self.src).dangling)


class LateFindings(Site):
    def test_protocol_relative_same_origin_url_is_checked(self):
        self.edit("index.html", 'src="img/one.png"', 'src="//site.example/img/nine.png"')
        self.assertTrue(any("/img/nine.png (html reference)" in d for d in self.audit().dangling))

    def test_precache_constant_entries_keep_the_list_strictness(self):
        self.put("data/core.json", "{}", root=self.src)
        self.edit("sw.js", "const PRECACHE = [", "const CORE = 'data/core.json';\nconst PRECACHE = [\n  CORE,")
        self.assertEqual(["sw.js: data/core.json (precache reference) opens no file in the build"], self.audit(site_root=self.src).dangling)

    def test_allowance_for_pages_that_link_to_each_other_is_still_needed(self):
        self.put("share/a/index.html", '<!doctype html><title>a</title><a href="../b/">b</a>')
        self.put("share/b/index.html", '<!doctype html><title>b</title><a href="../a/">a</a>')
        allow = {**ALLOW, "share/*/index.html": "short links"}
        res = self.audit(allow)
        self.assertEqual([], res.orphans)
        self.assertEqual([], ag.stale_allow(allow, res.allow_used))


class BaseAndDirectories(Site):
    def test_relative_base_on_a_page_in_a_subdirectory_is_resolved_once(self):
        self.put("sub/assets/app.js", "x")
        self.put("sub/page.html", '<!doctype html><html lang="en"><head><base href="assets/"><title>t</title></head><body><script src="app.js"></script></body></html>')
        self.edit("index.html", 'href="sub/"', 'href="sub/page.html"')
        res = self.audit(site_root=self.src)
        self.assertEqual([], [d for d in res.dangling if d.startswith("sub/page.html")])
        self.assertNotIn("sub/assets/app.js", res.orphans)

    def test_external_base_sends_relative_references_to_the_other_origin(self):
        self.put("index.html", '<!doctype html><html lang="en"><head><base href="https://other.example/assets/"><title>t</title></head><body><script src="app.js"></script></body></html>')
        self.assertEqual([], [d for d in self.audit(site_root=self.src).dangling if d.startswith("index.html")])

    def test_root_relative_reference_takes_the_origin_of_an_external_base(self):
        self.put("index.html", '<!doctype html><html lang="en"><head><base href="https://other.example/assets/"><title>t</title></head><body><script src="/app.js"></script></body></html>')
        self.assertEqual([], [d for d in self.audit(site_root=self.src).dangling if d.startswith("index.html")])

    def test_trailing_slash_means_the_directory_index_only(self):
        self.put("img/a.png", "x")
        self.put("section.html", "<!doctype html><title>s</title>")
        self.edit("index.html", 'href="sub/"', 'href="sub/"><a href="section/"></a><img src="img/a.png/"')
        dangling = self.audit(site_root=self.src).dangling
        self.assertTrue(any("section/ (html reference)" in d for d in dangling), dangling)
        self.assertTrue(any("img/a.png/ (html reference)" in d for d in dangling), dangling)


class Clamp(Site):
    def test_parent_traversal_above_the_root_is_clamped_like_a_browser(self):
        self.edit("index.html", 'src="img/one.png"', 'src="../../img/one.png"')
        res = self.audit(site_root=self.src)
        self.assertEqual([], [d for d in res.dangling if d.startswith("index.html")])


class SourceLookup(Site):
    def test_root_relative_literal_is_looked_up_from_the_source_root_only(self):
        self.put("sub/app.js", 'fetch("/data/missing.json");')
        self.edit("sub/index.html", "<img", '<script src="app.js"></script><img')
        self.put("sub/data/missing.json", "{}", root=self.src)
        self.assertTrue(any("/data/missing.json (js reference)" in d for d in self.audit(site_root=self.src).dangling))
        self.put("data/missing.json", "{}", root=self.src)
        self.assertEqual([], [d for d in self.audit(site_root=self.src).dangling if "missing.json" in d])


class Extensionless(Site):
    def test_extensionless_static_import_is_checked(self):
        self.edit("app.mjs", 'import "./lib.mjs";', 'import "./lib.mjs"; import "./missing";')
        self.assertEqual(["app.mjs: ./missing (module reference) opens no file in the build"], self.audit(site_root=self.src).dangling)

    def test_extensionless_static_import_resolves_only_to_that_exact_file(self):
        self.put("thing", "x")
        self.put("thing.html", "<!doctype html><title>t</title>")
        self.edit("app.mjs", 'import "./lib.mjs";', 'import "./lib.mjs"; import "./thing";')
        res = self.audit(site_root=self.src)
        self.assertEqual([], res.dangling)
        self.assertIn("thing.html", res.orphans)


class Division(Site):
    def test_division_after_a_postfix_operator_is_not_a_regular_expression(self):
        self.edit("app.mjs", 'fetch("data/list.json")', 'let n = i++ / 2; fetch("data/typo.json")')
        self.assertEqual(["app.mjs: data/typo.json (js reference) opens no file in the build"], self.audit(site_root=self.src).dangling)


class ServiceWorker(Site):
    def test_bad_precache_entry(self):
        self.edit("sw.js", "'data/list.json',", "'data/lst.json',")
        res = self.audit(site_root=self.src)
        self.assertEqual(["sw.js: data/lst.json (precache reference) opens no file in the build"], res.dangling)

    def test_optional_entry_the_build_omits_passes_only_when_the_source_has_it(self):
        self.edit("sw.js", "'lib.mjs',", "'lib.mjs',\n  'data/omitted.json',")
        self.assertEqual(["sw.js: data/omitted.json (precache reference) opens no file in the build"], self.audit(site_root=self.src).dangling)
        self.put("data/omitted.json", "{}", root=self.src)
        res = self.audit(site_root=self.src)
        self.assertEqual([], res.dangling)
        self.assertTrue(any("data/omitted.json is left out" in n for n in res.notes))

    def test_optional_entry_with_no_source_site_to_compare_fails(self):
        self.edit("sw.js", "'lib.mjs',", "'lib.mjs',\n  'data/omitted.json',")
        self.assertEqual(1, len(self.audit().dangling))

    def test_precache_entry_counts_as_a_reference(self):
        self.edit("app.mjs", 'import "./lib.mjs"; ', "")
        self.assertNotIn("lib.mjs", self.audit(site_root=self.src).orphans)


class Orphans(Site):
    def test_orphan_file(self):
        self.put("img/stray.png", "x")
        res = self.audit(site_root=self.src)
        self.assertEqual(["img/stray.png"], res.orphans)
        self.assertEqual([], res.dangling)

    def test_orphans_and_dangling_are_reported_separately(self):
        self.put("img/stray.png", "x")
        self.edit("index.html", 'src="img/one.png"', 'src="img/nine.png"')
        res = self.audit(site_root=self.src)
        self.assertEqual(1, len(res.dangling))
        self.assertEqual(["img/stray.png"], res.orphans)

    def test_allow_list_entry_is_used_and_a_glob_works(self):
        self.put("share/a/index.html", "<!doctype html><title>s</title>")
        res = self.audit({**ALLOW, "share/*/index.html": "short link"})
        self.assertEqual([], res.orphans)
        self.assertIn("share/*/index.html", res.allow_used)

    def test_allow_list_entry_no_longer_needed_fails(self):
        allow = {**ALLOW, "gone.txt": "a file the build no longer makes", "index.html": "never an orphan"}
        res = self.audit(allow)
        self.assertEqual(["gone.txt", "index.html"], ag.stale_allow(allow, res.allow_used))

    def test_file_that_only_references_itself_is_an_orphan(self):
        self.put("loop.js", 'const self = "./loop.js";')
        self.assertEqual(["loop.js"], self.audit().orphans)


class Cli(Site):
    def run_cli(self, *args):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ag.main([*args])
        return code, buf.getvalue()

    def allow_file(self, allow):
        import json
        path = self.tmp / "allow.json"
        path.write_text(json.dumps({"orphans": allow}), encoding="utf-8")
        return str(path)

    def test_exit_codes_and_report(self):
        allow = self.allow_file(ALLOW)
        self.assertEqual(0, self.run_cli(str(self.out), "--allow", allow, "--base-url", BASE)[0])
        self.put("img/stray.png", "x")
        code, out = self.run_cli(str(self.out), "--allow", allow, "--base-url", BASE)
        self.assertEqual(1, code)
        self.assertIn("ASSET-GRAPH ORPHAN img/stray.png", out)
        self.assertEqual(2, self.run_cli(str(self.tmp / "none"), "--allow", allow)[0])

    def test_stale_flag(self):
        allow = self.allow_file({**ALLOW, "gone.txt": "x"})
        self.assertEqual(0, self.run_cli(str(self.out), "--allow", allow, "--base-url", BASE)[0])
        code, out = self.run_cli(str(self.out), "--allow", allow, "--base-url", BASE, "--stale")
        self.assertEqual(1, code)
        self.assertIn("ALLOW-STALE gone.txt", out)


class RealBuilds(unittest.TestCase):
    def test_empty_release_and_fixture_release_are_clean_and_the_allow_list_is_exact(self):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            total = ag.run_fixture()
        self.assertEqual(0, total, buf.getvalue())
        self.assertIn("[fixture]", buf.getvalue())

    def test_the_allow_list_has_a_reason_for_every_entry(self):
        allow = ag.load_allow()
        self.assertTrue(allow)
        self.assertTrue(all(isinstance(r, str) and len(r) > 10 for r in allow.values()))


if __name__ == "__main__":
    unittest.main()
