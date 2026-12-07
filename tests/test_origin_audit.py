"""tools/origin_audit.py (#698): a synthetic site, one planted defect at a time. No poem text."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import origin_audit as oa  # noqa: E402

ORIGIN = "https://site.example"
CSP = ("Content-Security-Policy: default-src 'self'; script-src 'self' 'sha256-abc'; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data:")
HEADERS = "/*\n  X-Robots-Tag: noindex\n  " + CSP + "\n"


def page(head_extra="", body="", lang=' lang="en"', title="<title>t</title>", charset='<meta charset="utf-8">',
         viewport='<meta name="viewport" content="width=device-width">',
         robots='<meta name="robots" content="noindex">'):
    return (f"<!doctype html>\n<html{lang}><head>{charset}{viewport}{robots}{title}{head_extra}</head>"
            f"<body>{body}</body></html>\n")


class Site:
    def __init__(self, files=None, headers=HEADERS):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        files = {"index.html": page(), **(files or {})}
        if headers is not None:
            files["_headers"] = headers
        for rel, text in files.items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def audit(self, allow=None):
        files, problems = oa.audit_build(self.root, ORIGIN, allow or [])
        return problems


def audit(files=None, headers=HEADERS, allow=None):
    site = Site(files, headers)
    try:
        return site.audit(allow)
    finally:
        site.tmp.cleanup()


class CleanSite(unittest.TestCase):
    def test_self_contained_site_passes(self):
        files = {
            "app.js": 'const a = "data/j.json"; fetch("/data/j.json"); // see https://cdn.example/x.js\n'
                      'const re = /["\']https:\\/\\/x/; import("./m.mjs");\n',
            "s.css": "body{background:url(img/a.png)} /* url(https://cdn.example/a.png) */",
            "manifest.webmanifest": json.dumps({"start_url": "/", "icons": [{"src": "icons/a.png"}]}),
            "feed.xml": f'<feed xmlns="http://www.w3.org/2005/Atom"><id>{ORIGIN}/</id></feed>',
            "sitemap.xml": f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>{ORIGIN}/</loc></url></urlset>',
            "p/index.html": page(body=f'<a href="{ORIGIN}/x">own</a><svg xmlns="http://www.w3.org/2000/svg"></svg>'),
        }
        self.assertEqual([], audit(files))


class ExternalReferences(unittest.TestCase):
    def assertFinds(self, files, needle, **kw):
        problems = audit(files, **kw)
        self.assertTrue(any(needle in p for p in problems), problems)

    def test_html_attributes(self):
        for tag in ('<script src="https://cdn.example/a.js"></script>',
                    '<link rel="stylesheet" href="//fonts.example/css">',
                    '<img src="http://t.example/pixel.gif">',
                    '<img srcset="a.png 1x, https://t.example/b.png 2x">',
                    '<form action="https://f.example/post"></form>',
                    '<video poster="https://v.example/p.jpg"></video>',
                    '<meta http-equiv="refresh" content="0; url=https://x.example/">'):
            with self.subTest(tag=tag):
                self.assertFinds({"index.html": page(body=tag)}, "reaches another origin")

    def test_inline_style_and_style_attribute(self):
        self.assertFinds({"index.html": page(head_extra="<style>@import url(https://fonts.example/a.css);</style>")},
                         "css @import")
        self.assertFinds({"index.html": page(body='<p style="background:url(//t.example/x.png)">x</p>')}, "css url()")

    def test_css_file(self):
        self.assertFinds({"s.css": '@import "https://fonts.example/a.css";'}, "s.css:1: css @import")
        self.assertFinds({"s.css": "a{\n background:url('https://t.example/p.png')}"}, "s.css:2: css url()")

    def test_javascript_calls(self):
        for code in ('fetch("https://api.example/x")',
                     'new XMLHttpRequest().open("GET", "https://api.example/x")',
                     'new WebSocket("wss://x.example/s")',
                     'new WebSocket("//x.example/s")',
                     'import("https://cdn.example/m.mjs")',
                     'importScripts(`https://cdn.example/w.js`)',
                     'navigator.sendBeacon("https://t.example/b")',
                     'import x from "https://cdn.example/m.mjs"'):
            with self.subTest(code=code):
                for name in ("a.js", "sw.js", "m.mjs"):
                    problems = audit({name: code + "\n"})
                    self.assertTrue(any("reaches another origin" in p for p in problems), (name, problems))

    def test_escaped_spellings_are_decoded(self):
        for literal in (r'"https:\/\/cdn.example\/a.js"', r'"\x68ttps://cdn.example/a.js"',
                        r'"\u0068ttps://cdn.example/a.js"', r'"\u{68}ttps://cdn.example/a.js"',
                        r'"htt\
ps://cdn.example/a.js"'):
            with self.subTest(literal=literal):
                self.assertTrue(any("a.js:1" in p for p in audit({"a.js": f"fetch({literal})\n"})),
                                audit({"a.js": f"fetch({literal})\n"}))
                html = {"index.html": page(body=f"<script>\nfetch({literal})\n</script>")}
                self.assertTrue(any("reaches another origin" in p for p in audit(html)))

    def test_postfix_operator_then_division_is_not_a_regex(self):
        for code in ('let n = 1; const r = n++ / 2; fetch("https://cdn.example/a.js");\n',
                     'let n = 4; const q = n-- / 2; fetch("https://cdn.example/a.js");\n'):
            self.assertTrue(any("a.js:1" in p for p in audit({"a.js": code})), code)
        self.assertEqual([], audit({"a.js": 'const r = /"https:\\/\\/x.example/; const s = 1;\n/* "a" */\n'}))

    def test_css_escapes_are_decoded(self):
        for css in ('body{background:url("https\\3a //tracker.example/p")}', "a{background:url(https\\:\\/\\/t.example/p)}",
                    '@import "\\68ttps://fonts.example/a.css";'):
            self.assertTrue(any("reaches another origin" in p for p in audit({"s.css": css})), css)

    def test_import_map_and_speculation_rules(self):
        for kind, body in (("importmap", '{"imports":{"lib":"https://cdn.example/lib.js"}}'),
                           ("importmap", '{"scopes":{"/a/":{"lib":"//cdn.example/lib.js"}}}'),
                           ("speculationrules", '{"prefetch":[{"urls":["https://other.example/"]}]}')):
            html = {"index.html": page(body=f'<script type="{kind}">{body}</script><script type="module">import "lib";</script>')}
            self.assertTrue(any("import map or speculation rules reaches another origin" in p for p in audit(html)), body)
        ok = {"index.html": page(body='<script type="importmap">{"imports":{"lib":"/lib.js"}}</script>')}
        self.assertEqual([], audit(ok))

    def test_handler_bodies_are_scanned_even_when_permitted(self):
        html = {"index.html": page(body="<button onclick=\"fetch('https://tracker.example/p')\">go</button>")}
        allowed = HEADERS.replace("script-src 'self' 'sha256-abc'", "script-src 'self' 'unsafe-inline'")
        for headers in (HEADERS, allowed):
            self.assertTrue(any("script address reaches another origin" in p for p in audit(html, headers=headers)))

    def test_default_ports_are_the_same_origin(self):
        for url in (ORIGIN + ":443/a.js", "HTTPS://SITE.EXAMPLE/a.js", "//site.example:443/a.js"):
            self.assertEqual([], audit({"index.html": page(body=f'<script src="{url}"></script>')}), url)
        self.assertTrue(audit({"index.html": page(body=f'<script src="{ORIGIN}:8443/a.js"></script>')}))

    def test_quoted_css_urls_may_contain_parentheses(self):
        for css in ('body{background:url("https://tracker.example/image(1).png")}',
                    "a{background:url('https://tracker.example/a(b)c.png')}",
                    'a{background:url( "https://tracker.example/it\'s(1).png" )}'):
            self.assertTrue(any("css url()" in p for p in audit({"s.css": css})), css)
        self.assertEqual([], audit({"s.css": 'a{background:url("img/a(1).png") url(img/b.png) url()}'}))

    def test_namespace_identifiers_only_in_namespace_positions(self):
        ns = "http://www.w3.org/2000/svg"
        ok = (f'const ns = "{ns}"; document.createElementNS("{ns}", "svg");\n'
              f'el.setAttributeNS(null, "x", "1"); el.innerHTML = \'<svg xmlns="{ns}"></svg>\';\n')
        self.assertEqual([], audit({"a.js": ok}))
        for bad in (f'fetch("{ns}");\n', f'img.src = "{ns}";\n', f'new Image().src = `{ns}`;\n'):
            self.assertTrue(any("a.js:1" in p for p in audit({"a.js": bad})), bad)
        self.assertTrue(audit({"index.html": page(body=f'<img src="{ns}">')}))
        self.assertTrue(audit({"manifest.webmanifest": json.dumps({"icons": [{"src": ns}]})}))
        self.assertTrue(audit({"feed.xml": f"<feed><id>{ns}</id></feed>"}))
        self.assertEqual([], audit({"feed.xml": f'<feed xmlns:s="{ns}"><s:x/></feed>'}))

    def test_javascript_urls_are_scanned_as_script(self):
        for href in ("javascript:fetch('https://tracker.example/p')", " JaVaScRiPt:fetch('//tracker.example/p')",
                     "java\tscript:fetch('https://tracker.example/p')"):
            html = {"index.html": page(body=f'<a href="{href}">x</a>')}
            self.assertTrue(any("script address reaches another origin" in p for p in audit(html)), href)
        encoded = "javascript:fetch(%27https%3A%2F%2Ftracker.example%2Fp%27)"
        self.assertTrue(any("script address" in p for p in audit({"index.html": page(body=f'<a href="{encoded}">x</a>')})))
        self.assertEqual([], audit({"index.html": page(body='<a href="javascript:void(0)">x</a>')}))

    def test_review_round_gaps(self):
        # noindex is a whole directive; an SVG title is not the document title; refresh without url=
        self.assertTrue(audit({"index.html": page(robots='<meta name="robots" content="index, not-noindex">')}))
        self.assertEqual([], audit({"index.html": page(robots='<meta name="robots" content="NOINDEX, follow">')}))
        svg_only = page(title="", body="<svg><title>Icon</title></svg>")
        self.assertTrue(any("<title>" in p for p in audit({"index.html": svg_only})))
        self.assertEqual([], audit({"index.html": page(body="<svg><title>Icon</title></svg>")}))
        body_title = ("<!doctype html><html lang=en><head><meta charset=utf-8>"
                      '<meta name=viewport content="width=device-width"><meta name=robots content=noindex></head>'
                      "<body><title>t</title></body></html>")
        self.assertEqual([], audit({"index.html": body_title}))
        for content in ("0;https://assets.example/", "5, https://assets.example/", "0; url=https://assets.example/"):
            html_ = {"index.html": page(head_extra=f'<meta http-equiv="refresh" content="{content}">')}
            self.assertTrue(any("<meta refresh>" in p for p in audit(html_)), content)
        self.assertEqual([], audit({"index.html": page(head_extra='<meta http-equiv="refresh" content="300">')}))
        # feed and sitemap addresses are never allow-listed; entity-encoded addresses are decoded
        entry = {"file": "sitemap.xml", "url": "https://cdn.example/page", "reason": "r"}
        problems = audit({"sitemap.xml": "<urlset><loc>https://cdn.example/page</loc></urlset>"}, allow=[entry])
        self.assertTrue(any("sitemap.xml:1: address reaches another origin" in p for p in problems), problems)
        self.assertTrue(audit({"sitemap.xml": "<urlset><loc>https:&#47;&#47;cdn.example/page</loc></urlset>"}))
        # --base-url with --fixture is refused
        with self.assertRaises(SystemExit):
            oa.main(["--fixture", "--base-url", ORIGIN])

    def test_lexer_member_return_and_if_condition_regex(self):
        code = 'const ratio = item.return / 2; import("https://assets.example/theme.mjs");\n'
        self.assertTrue(any("a.js:1" in p for p in audit({"a.js": code})))
        code = 'if (ready) /"/.test(value); fetch("https://cdn.example/a.js");\n'
        self.assertTrue(any("a.js:1" in p for p in audit({"a.js": code})))
        code = 'const a = f(x) / 2; const b = "https://cdn.example/a.js";\n'
        self.assertTrue(any("a.js:1" in p for p in audit({"a.js": code})))
        self.assertEqual([], audit({"a.js": 'function f() { return /"https:\\/\\/x/.test(y); }\n'}))

    def test_browser_url_spellings_and_unquoted_css_escapes_and_placeholders(self):
        for src in ("https:\\\\tracker.example/p", "ht\ttps://tracker.example/p", "  https://tracker.example/p",
                    "https:\\/tracker.example/p"):
            self.assertTrue(any("reaches another origin" in p
                                for p in audit({"index.html": page(body=f'<img src="{src}">')})), src)
        css = "body{background:url(https\\3a //tracker.example/pixel)}"
        self.assertTrue(any("css url()" in p for p in audit({"s.css": css})), css)
        self.assertEqual([], audit({"s.css": "body{background:url(img/a.png)}"}))
        headers = ("/*\n  Content-Security-Policy: script-src 'unsafe-inline'\n"
                   "/restricted/:name\n  Content-Security-Policy: script-src 'none'\n")
        files = {"restricted/a.html": page(body='<button onclick="go()">x</button>')}
        problems = audit(files, headers=headers)
        self.assertTrue(any(p.startswith("restricted/a.html") and "inline event handler" in p for p in problems), problems)

    def test_ipv6_literal_hosts(self):
        self.assertTrue(any("a.js:1" in p for p in audit({"a.js": 'fetch("https://[2001:db8::1]/pixel")\n'})))
        self.assertTrue(audit({"index.html": page(body='<img src="//[::1]:8080/p.gif">')}))

    def test_every_javascript_mime_type_is_scanned(self):
        for kind in ("text/ecmascript", "application/ecmascript", "application/x-javascript", "text/javascript1.5",
                     "text/jscript", "text/javascript; charset=utf-8", "MODULE"):
            html = {"index.html": page(body=f'<script type="{kind}">fetch("https://tracker.example/p")</script>')}
            self.assertTrue(any("script address" in p for p in audit(html)), kind)

    def test_iframe_srcdoc_is_read_as_a_page(self):
        html = {"index.html": page(body='<iframe srcdoc="&lt;img src=&quot;https://tracker.example/p&quot;&gt;"></iframe>')}
        self.assertTrue(any("<img src> reaches another origin" in p for p in audit(html)), audit(html))
        html = {"index.html": page(body='<iframe srcdoc="&lt;b onclick=&quot;x()&quot;&gt;b&lt;/b&gt;"></iframe>')}
        self.assertTrue(any("inline event handler" in p for p in audit(html)))
        html = {"index.html": page(body='<iframe srcdoc="&lt;p&gt;plain&lt;/p&gt;"></iframe>')}
        self.assertEqual([], audit(html))

    def test_ping_lists_every_destination(self):
        for ping in ("/local https://tracker.example/p", f"{ORIGIN}/local https://tracker.example/p"):
            html = {"index.html": page(body=f'<a href="/" ping="{ping}">home</a>')}
            self.assertTrue(any("<a ping>" in p for p in audit(html)), ping)
        self.assertEqual([], audit({"index.html": page(body='<a href="/" ping="/a /b">home</a>')}))

    def test_inline_script_in_html(self):
        self.assertFinds({"index.html": page(body='<script>\nfetch("https://api.example/x")\n</script>')},
                         "index.html:3: script address")

    def test_non_executable_script_blocks_are_data(self):
        files = {"index.html": page(body='<script type="application/json">{"u":"https://x.example/"}</script>')}
        self.assertEqual([], audit(files))

    def test_manifest_feed_and_sitemap(self):
        self.assertFinds({"manifest.webmanifest": json.dumps({"icons": [{"src": "https://cdn.example/i.png"}]})},
                         "manifest value")
        self.assertFinds({"feed.xml": '<feed xmlns="http://www.w3.org/2005/Atom"><id>https://other.example/</id></feed>'},
                         "feed.xml:1: address")
        self.assertFinds({"sitemap.xml": "<urlset>\n<loc>https://other.example/a</loc></urlset>"}, "sitemap.xml:2")

    def test_another_origin_with_same_host_prefix_is_still_another(self):
        self.assertFinds({"index.html": page(body='<a href="https://site.example.evil.test/">x</a>')},
                         "reaches another origin")
        self.assertFinds({"index.html": page(body='<a href="http://site.example/">x</a>')}, "reaches another origin")

    def test_string_prefixes_and_comments_are_not_addresses(self):
        code = 'const p = "https://"; const q = x.replace("http://", ""); // https://cdn.example/a.js\n/* https://b.example/ */\n'
        self.assertEqual([], audit({"a.js": code}))

    def test_division_and_regex_do_not_hide_a_url(self):
        code = 'const n = a / b / c; const s = "https://cdn.example/a.js";\n'
        self.assertTrue(any("a.js:1" in p for p in audit({"a.js": code})))
        code = 'const r = /"/; const s = "https://cdn.example/a.js";\n'
        self.assertTrue(any("a.js:1" in p for p in audit({"a.js": code})))


class AllowList(unittest.TestCase):
    ENTRY = {"file": "index.html", "url": "https://profile.example/me", "reason": "the author's profile link"}
    FILES = {"index.html": page(body='<a href="https://profile.example/me">me</a>')}

    def test_listed_link_passes(self):
        self.assertEqual([], audit(self.FILES, allow=[self.ENTRY]))

    def test_listed_link_is_exact_to_file_and_url(self):
        other = {"file": "other.html", "url": self.ENTRY["url"], "reason": "r"}
        problems = audit(self.FILES, allow=[other])
        self.assertTrue(any("reaches another origin" in p for p in problems))
        self.assertTrue(any("allow list entry unused" in p for p in problems))

    def test_unused_entry_is_a_finding(self):
        problems = audit({}, allow=[self.ENTRY])
        self.assertTrue(any("allow list entry unused" in p for p in problems), problems)

    def test_ceiling_and_shape(self):
        self.assertTrue(oa.allow_problems([self.ENTRY], 0))
        self.assertEqual([], oa.allow_problems([self.ENTRY], 1))
        self.assertTrue(oa.allow_problems([self.ENTRY, self.ENTRY], 2))
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "a.json"
            for text in ('{"ceiling": 0, "allow": [{"file": "a", "url": "b", "reason": " "}]}', "{}", "nope",
                         '{"ceiling": true, "allow": []}'):
                bad.write_text(text)
                with self.assertRaises(oa.AuditError):
                    oa.load_allow(bad)

    def test_shipped_allow_list_is_valid_and_within_ceiling(self):
        entries, ceiling = oa.load_allow()
        self.assertEqual([], oa.allow_problems(entries, ceiling))


class DocumentBasics(unittest.TestCase):
    def assertFinds(self, html, needle):
        problems = audit({"index.html": html})
        self.assertTrue(any(needle in p for p in problems), problems)

    def test_each_missing_basic(self):
        self.assertFinds(page(charset=""), "<meta charset> is not the first")
        self.assertFinds(page(charset='<meta charset="">'), "names no encoding")
        self.assertFinds(page(lang=""), "no lang")
        self.assertFinds(page(lang=' lang=""'), "no lang")
        self.assertFinds(page(title=""), "<title> is missing or empty")
        self.assertFinds(page(title="<title>  </title>"), "<title> is missing or empty")
        self.assertFinds(page(viewport=""), "no viewport meta")
        self.assertFinds(page(robots=""), "no robots meta with noindex")
        self.assertFinds(page(robots='<meta name="robots" content="index,follow">'), "no robots meta with noindex")

    def test_charset_must_come_first(self):
        html = ("<!doctype html><html lang=en><head><title>t</title><meta charset=utf-8>"
                '<meta name=viewport content="width=device-width"><meta name=robots content=noindex></head></html>')
        self.assertFinds(html, "<meta charset> is not the first")

    def test_every_page_is_checked(self):
        problems = audit({"deep/er/index.html": page(title="")})
        self.assertTrue(any(p.startswith("deep/er/index.html") for p in problems), problems)

    def test_unquoted_attributes_are_read(self):
        html = ("<!doctype html><html lang=en><head><meta charset=utf8>"
                '<meta name=viewport content="width=device-width"><meta name=robots content=noindex>'
                "<title>t</title></head><body></body></html>")
        self.assertEqual([], audit({"index.html": html}))


class ContentSecurityPolicy(unittest.TestCase):
    HANDLER = {"index.html": page(body='<button onclick="go()">x</button>')}

    def test_handler_fails_when_policy_forbids_inline(self):
        problems = audit(self.HANDLER)
        self.assertTrue(any("inline event handler" in p for p in problems), problems)

    def test_handler_allowed_when_policy_allows_inline_scripts(self):
        headers = HEADERS.replace("script-src 'self' 'sha256-abc'", "script-src 'self' 'unsafe-inline'")
        self.assertEqual([], audit(self.HANDLER, headers=headers))

    def test_policy_is_read_from_headers_not_assumed(self):
        headers = "/*\n  Content-Security-Policy: default-src 'self' 'unsafe-inline'\n"
        self.assertEqual([], audit(self.HANDLER, headers=headers))
        self.assertFalse(oa.csp_handler_policy("Content-Security-Policy: default-src 'self'")[0]["unsafe_inline"])
        self.assertIsNone(oa.csp_handler_policy("X-Frame-Options: DENY"))

    def test_unsafe_inline_is_ignored_next_to_a_hash_or_nonce(self):
        for extra in ("'sha256-abc'", "'nonce-xyz'", "'strict-dynamic'"):
            headers = f"Content-Security-Policy: script-src 'self' 'unsafe-inline' {extra}"
            problems = audit(self.HANDLER, headers=headers)
            self.assertTrue(any("inline event handler" in p for p in problems), (extra, problems))

    def test_unsafe_hashes_allows_only_the_listed_handler(self):
        import base64, hashlib
        digest = base64.b64encode(hashlib.sha256(b"go()").digest()).decode()
        ok = f"Content-Security-Policy: script-src 'self' 'unsafe-hashes' 'sha256-{digest}'"
        self.assertEqual([], audit(self.HANDLER, headers=ok))
        other = {"index.html": page(body='<button onclick="stop()">x</button>')}
        self.assertTrue(any("inline event handler" in p for p in audit(other, headers=ok)))

    def test_every_policy_block_is_read(self):
        headers = ("/*\n  Content-Security-Policy: script-src 'unsafe-inline'\n"
                   "/restricted/*\n  Content-Security-Policy: script-src 'none'; report-uri https://tracker.example/r\n")
        files = {"restricted/index.html": page(body='<button onclick="go()">x</button>'),
                 "open/index.html": page(body='<button onclick="go()">x</button>')}
        problems = audit(files, headers=headers)
        self.assertTrue(any(p.startswith("restricted/index.html") and "inline event handler" in p for p in problems), problems)
        self.assertFalse(any(p.startswith("open/") for p in problems), problems)
        self.assertTrue(any("names another origin" in p and "tracker.example" in p for p in problems), problems)

    def test_comma_separated_policies_and_served_urls_and_coverage(self):
        headers = "/*\n  Content-Security-Policy: script-src 'unsafe-inline' 'self',script-src 'none'\n"
        problems = audit(self.HANDLER, headers=headers)
        self.assertTrue(any("inline event handler" in p for p in problems), problems)
        headers = ("/*\n  Content-Security-Policy: script-src 'unsafe-inline'\n"
                   "/contact\n  Content-Security-Policy: script-src 'none'\n")
        files = {"contact.html": page(body='<button onclick="go()">x</button>')}
        self.assertTrue(any("contact.html" in p and "inline event handler" in p for p in audit(files, headers=headers)))
        only_restricted = "/restricted/*\n  Content-Security-Policy: script-src 'self'\n"
        problems = audit({}, headers=only_restricted)
        self.assertTrue(any("index.html: no Content-Security-Policy in _headers applies" in p for p in problems), problems)

    def test_policy_without_script_rules_restricts_no_scripts(self):
        self.assertEqual([], audit(self.HANDLER, headers="Content-Security-Policy: img-src 'self'"))

    def test_empty_source_list_blocks_handlers(self):
        headers = "Content-Security-Policy: script-src 'unsafe-inline'; script-src-attr"
        problems = audit(self.HANDLER, headers=headers)
        self.assertTrue(any("inline event handler" in p for p in problems), problems)

    def test_script_hash_containing_slashes_is_not_a_host(self):
        import public_headers
        text = public_headers.render("<script>const n = 19;</script>", template=ROOT / "site" / "_headers")
        self.assertIn("//", text.split("sha256-")[1].split("'")[0])
        self.assertEqual([], oa.csp_hosts(text, ORIGIN))

    def test_report_uri_is_a_url_reference(self):
        for ok in ("./csp-report", "csp-report", "/csp-report", ORIGIN + "/r"):
            self.assertEqual([], oa.csp_hosts(f"Content-Security-Policy: default-src 'self'; report-uri {ok}", ORIGIN), ok)
        for bad in ("https://tracker.example/r", "//tracker.example/r"):
            self.assertTrue(oa.csp_hosts(f"Content-Security-Policy: default-src 'self'; report-uri {bad}", ORIGIN), bad)

    def test_policy_hosts_in_every_spelling(self):
        for src in ("https://cdn.example", "//cdn.example/x", "cdn.example", "https:", "*", "wss://x.example"):
            headers = f"Content-Security-Policy: default-src 'self'; connect-src 'self' {src}"
            self.assertTrue(oa.csp_hosts(headers, ORIGIN), src)
        own = f"Content-Security-Policy: default-src 'self' {ORIGIN} data: blob:; sandbox allow-scripts"
        self.assertEqual([], oa.csp_hosts(own, ORIGIN))

    def test_missing_headers_or_policy_is_a_finding(self):
        for headers in (None, "/*\n  X-Frame-Options: DENY\n"):
            problems = audit({}, headers=headers)
            self.assertTrue(any("no Content-Security-Policy" in p for p in problems), problems)

    def test_policy_naming_another_origin_is_a_finding(self):
        headers = HEADERS.replace("script-src 'self'", "script-src 'self' https://cdn.example")
        problems = audit({}, headers=headers)
        self.assertTrue(any("Content-Security-Policy names another origin" in p for p in problems), problems)


class Command(unittest.TestCase):
    def test_exit_codes(self):
        site = Site()
        try:
            self.assertEqual(oa.main([str(site.root), "--base-url", ORIGIN]), 0)
            (site.root / "index.html").write_text(page(body='<img src="https://t.example/p.gif">'))
            self.assertEqual(oa.main([str(site.root), "--base-url", ORIGIN]), 1)
        finally:
            site.tmp.cleanup()
        self.assertEqual(oa.main([str(ROOT / "no-such-build"), "--base-url", ORIGIN]), 2)
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(oa.main([empty, "--base-url", ORIGIN]), 1)

    def test_site_origin_comes_from_feeds(self):
        import feeds
        self.assertEqual(oa.site_origin(), oa.site_origin(feeds.BASE_URL))
        with self.assertRaises(oa.AuditError):
            oa.site_origin("not a url")

    @unittest.skipUnless((ROOT / "tools" / "build_public.py").is_file(), "no build tool")
    def test_real_fixture_build_is_clean(self):
        self.assertEqual(oa.main(["--fixture"]), 0)


if __name__ == "__main__":
    unittest.main()
