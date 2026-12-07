"""The public _headers file (JHW #674): security headers, CSP hashes and cache rules."""
import base64, hashlib, re, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import public_headers  # noqa: E402

PAGE = (ROOT / "site" / "index.html").read_text(encoding="utf-8")


def rules(text):
    out, key = {}, None
    for line in text.splitlines():
        if line and not line.startswith(" "):
            key = line
            out[key] = {}
        elif line.strip():
            name, value = line.strip().split(": ", 1)
            out[key][name] = value
    return out


class PublicHeadersTest(unittest.TestCase):
    def test_every_path_gets_the_security_headers(self):
        star = rules(public_headers.render(PAGE))["/*"]
        self.assertEqual(star["X-Content-Type-Options"], "nosniff")
        self.assertEqual(star["Referrer-Policy"], "no-referrer")
        self.assertEqual(star["X-Frame-Options"], "DENY")
        self.assertEqual(star["X-Robots-Tag"], "noindex")
        csp = star["Content-Security-Policy"]
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertNotIn("script-src 'self' 'unsafe-inline'", csp)
        self.assertNotRegex(csp, r"script-src[^;]*unsafe-inline")

    def test_the_policy_names_each_inline_script_by_hash(self):
        csp = rules(public_headers.render(PAGE))["/*"]["Content-Security-Policy"]
        script_src = next(d for d in csp.split("; ") if d.startswith("script-src"))
        bodies = [b for a, b in public_headers.SCRIPT_RE.findall(PAGE) if "text/plain" not in a]
        self.assertTrue(bodies)
        for body in bodies:
            digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
            self.assertIn(f"'sha256-{digest}'", script_src)
        self.assertEqual(len(re.findall(r"'sha256-", script_src)), len(set(bodies)))

    def test_a_non_executable_or_external_script_gets_no_hash(self):
        html = '<script type="text/plain">a</script><script src="x.js"></script><script>b()</script><script>b()</script>'
        self.assertEqual(len(public_headers.inline_script_hashes(html)), 1)

    def test_the_service_worker_and_reader_data_are_never_served_stale(self):
        r = rules(public_headers.render(PAGE))
        self.assertEqual(r["/sw.js"]["Cache-Control"], "no-cache")
        self.assertEqual(r["/data/j.json"]["Cache-Control"], "no-cache")
        self.assertIn("immutable", r["/fonts/*"]["Cache-Control"])

    def test_scan_cache_rule_only_with_the_scan_tier(self):
        self.assertNotIn("/img/w/*", public_headers.render(PAGE))
        self.assertIn("/img/w/*", public_headers.render(PAGE, scan_tier=True))
        self.assertNotIn("/img/*", public_headers.render(PAGE, scan_tier=True).replace("/img/w/*", ""))


if __name__ == "__main__":
    unittest.main()
