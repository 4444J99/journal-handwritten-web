import json
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tools import external_links


class Handler(BaseHTTPRequestHandler):
    hits = 0
    requests = []

    def log_message(self, *_args):
        pass

    def do_HEAD(self):
        self._respond(False)

    def do_GET(self):
        self._respond(True)

    def _respond(self, body):
        type(self).hits += 1
        type(self).requests.append((self.path, time.monotonic()))
        if self.path == "/disconnect":
            self.connection.shutdown(2)
            self.connection.close()
            return
        if self.path == "/ok":
            self.send_response(200)
        elif self.path == "/missing":
            self.send_response(404)
        elif self.path == "/redirect":
            self.send_response(301)
            self.send_header("Location", "/ok")
        elif self.path == "/redirect-missing":
            self.send_response(301)
            self.send_header("Location", "/missing")
        elif self.path == "/head-redirects" and not body:
            self.send_response(301)
            self.send_header("Location", "/missing")
        elif self.path == "/head-redirects":
            self.send_response(404)
        elif self.path == "/redirect-disconnect":
            self.send_response(308)
            self.send_header("Location", "/disconnect")
        elif self.path == "/slow":
            time.sleep(0.15)
            self.send_response(200)
        elif self.path == "/head-fails" and not body:
            self.send_response(405)
        else:
            self.send_response(200)
        self.end_headers()
        if body:
            try:
                self.wfile.write(b"ok")
            except BrokenPipeError:
                pass


class ExternalLinksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"https://127.0.0.1:{cls.server.server_port}"
        # The production collector intentionally accepts HTTPS only. Tests keep all traffic local
        # by replacing the scheme immediately before urllib opens it.
        cls.real_request = external_links.request_once

        def local_request(url, method, timeout, limiter=None):
            return cls.real_request(
                url.replace("https://127.0.0.1", "http://127.0.0.1"),
                method, timeout, limiter)

        external_links.request_once = local_request

    @classmethod
    def tearDownClass(cls):
        external_links.request_once = cls.real_request
        cls.server.shutdown()
        cls.server.server_close()

    def fixture(self, urls, ignored=()):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        (root / "docs").mkdir()
        (root / "README.md").write_text("\n".join(urls), encoding="utf-8")
        (root / "docs" / "more.md").write_text(urls[0], encoding="utf-8")
        (root / "docs" / "external-links-ignore.json").write_text(
            json.dumps([{"url": url, "reason": "local fixture"} for url in ignored]), encoding="utf-8")
        return temp, root

    def test_ok_404_timeout_redirect_allowlist_and_head_fallback(self):
        urls = [self.base + suffix for suffix in
                ("/ok", "/missing", "/slow", "/redirect", "/ignored", "/head-fails")]
        temp, root = self.fixture(urls, [urls[4]])
        self.addCleanup(temp.cleanup)
        report = external_links.run(root, root / "cache.json", 24, 0.03, delay=0)
        self.assertEqual(report["checked"], 5)
        self.assertEqual(report["ignored"], 1)
        self.assertEqual(report["failures"], 3)
        failures = {item["url"]: item for item in report["files"]["README.md"]}
        self.assertEqual(failures[urls[1]]["status"], 404)
        self.assertEqual(failures[urls[2]]["kind"], "timeout")
        self.assertEqual(failures[urls[3]]["kind"], "permanent_redirect")
        self.assertNotIn(urls[4], failures)
        self.assertNotIn(urls[5], failures)

    def test_cache_reuses_result_without_a_request(self):
        url = self.base + "/ok"
        temp, root = self.fixture([url])
        self.addCleanup(temp.cleanup)
        cache = root / "cache.json"
        external_links.run(root, cache, 24, 1, delay=0, now=100)
        hits = Handler.hits
        report = external_links.run(root, cache, 24, 1, delay=0, now=101)
        self.assertEqual(report["cache_hits"], 1)
        self.assertEqual(Handler.hits, hits)

    def test_collect_preserves_balanced_parentheses_and_removes_markdown_delimiter(self):
        temp, root = self.fixture([
            "[source](https://example.org/Foo_(bar))",
            "[ordinary](https://example.org/plain)",
        ])
        self.addCleanup(temp.cleanup)
        citations = external_links.collect(root)
        self.assertIn("https://example.org/Foo_(bar)", citations)
        self.assertIn("https://example.org/plain", citations)

    def test_limiter_applies_to_redirect_hops_and_get_fallback(self):
        Handler.requests = []
        delay = 0.04
        redirect = self.base + "/redirect"
        result = external_links.check_url(redirect, 1, delay)
        self.assertEqual(result["kind"], "permanent_redirect")
        redirect_requests = Handler.requests[-2:]
        self.assertEqual([item[0] for item in redirect_requests], ["/redirect", "/ok"])
        self.assertGreaterEqual(redirect_requests[1][1] - redirect_requests[0][1], delay * 0.8)

        Handler.requests = []
        result = external_links.check_url(self.base + "/head-fails", 1, delay)
        self.assertTrue(result["ok"])
        fallback_requests = Handler.requests[-2:]
        self.assertEqual([item[0] for item in fallback_requests], ["/head-fails", "/head-fails"])
        self.assertGreaterEqual(fallback_requests[1][1] - fallback_requests[0][1], delay * 0.8)

    def test_remote_disconnect_is_reported_per_url_and_scan_continues(self):
        urls = [self.base + "/disconnect", self.base + "/ok"]
        temp, root = self.fixture(urls)
        self.addCleanup(temp.cleanup)
        report = external_links.run(root, root / "cache.json", 24, 1, delay=0)
        self.assertEqual(report["checked"], 2)
        self.assertEqual(report["failures"], 1)
        failure = report["files"]["README.md"][0]
        self.assertEqual(failure["url"], urls[0])
        self.assertEqual(failure["kind"], "network")
        self.assertEqual(failure["error"], "RemoteDisconnected")

    def test_permanent_redirect_is_kept_when_destination_fails(self):
        for source, destination, kind in (("/redirect-missing", "/missing", "http"),
                                          ("/redirect-disconnect", "/disconnect", "network")):
            result = external_links.check_url(self.base + source, 1, 0)
            self.assertFalse(result["ok"])
            self.assertEqual(result["kind"], kind)
            self.assertTrue(result["permanent_redirect_destination"].endswith(destination))
            self.assertIn(result["permanent_redirect_status"], (301, 308))
        method_dependent = external_links.check_url(self.base + "/head-redirects", 1, 0)
        self.assertEqual((method_dependent["kind"], method_dependent["status"]), ("http", 404))
        self.assertEqual(method_dependent["permanent_redirect_status"], 301)
        self.assertTrue(method_dependent["permanent_redirect_destination"].endswith("/missing"))
        direct = external_links.check_url(self.base + "/disconnect", 1, 0)
        self.assertEqual(direct["kind"], "network")
        self.assertNotIn("permanent_redirect_status", direct)

    def test_tls_eof_is_a_network_failure_not_a_crash(self):
        with mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=ssl.SSLEOFError(8, "EOF")):
            result = external_links.request_once("https://example.org/", "HEAD", 1)
        self.assertEqual((result["ok"], result["kind"], result["error"]), (False, "network", "SSLEOFError"))

    def test_bad_allowlist_exits_2_as_documented(self):
        temp, root = self.fixture([self.base + "/ok"])
        self.addCleanup(temp.cleanup)
        (root / "docs" / "external-links-ignore.json").write_text("not json", encoding="utf-8")
        done = subprocess.run([sys.executable, str(Path(external_links.__file__)), "--root", str(root)],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)
        self.assertIn("Exit codes: 0 all checked links pass;", external_links.__doc__)
        self.assertIn("2 bad input", external_links.__doc__)

    def test_classified_entries_are_skipped_and_counted_by_class(self):
        urls = ["https://claude.ai/chat/abc-123", "https://claude.ai/code/session_x",
                "https://example.org/walled", "https://example.org/exact", self.base + "/missing"]
        temp, root = self.fixture(urls)
        self.addCleanup(temp.cleanup)
        (root / "docs" / "external-links-ignore.json").write_text(json.dumps([
            {"prefix": "https://claude.ai/", "class": "auth_gated", "reason": "private"},
            {"url": "https://example.org/walled", "class": "bot_walled", "reason": "waf"},
            {"url": "https://example.org/exact", "reason": "no class"},
        ]), encoding="utf-8")
        report = external_links.run(root, root / "cache.json", 24, 1, delay=0)
        self.assertEqual(report["checked"], 1)
        self.assertEqual(report["ignored"], 4)
        self.assertEqual(report["ignored_by_class"], {"auth_gated": 2, "bot_walled": 1, "other": 1})
        self.assertEqual([f["status"] for f in report["files"]["README.md"]], [404])

    def test_prefix_does_not_hide_real_public_failures_and_exact_does_not_match_longer(self):
        temp, root = self.fixture([self.base + "/missing", self.base + "/redirect"])
        self.addCleanup(temp.cleanup)
        (root / "docs" / "external-links-ignore.json").write_text(json.dumps([
            {"url": self.base + "/mis", "reason": "exact only"},
            {"prefix": "https://claude.ai/chat/", "class": "auth_gated", "reason": "private"}]), encoding="utf-8")
        report = external_links.run(root, root / "cache.json", 24, 1, delay=0)
        self.assertEqual(report["failures"], 2)
        kinds = {f["kind"] for f in report["files"]["README.md"]}
        self.assertEqual(kinds, {"http", "permanent_redirect"})

    def test_allowlist_rejects_missing_reason_both_keys_and_unknown_class(self):
        temp, root = self.fixture([self.base + "/ok"])
        self.addCleanup(temp.cleanup)
        path = root / "docs" / "external-links-ignore.json"
        for bad in ([{"url": "https://a.org/"}], [{"url": "https://a.org/", "prefix": "https://a.org", "reason": "x"}],
                    [{"url": "https://a.org/", "reason": "x", "class": "nope"}], [{"reason": "x"}]):
            path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                external_links.load_ignore(path)

    def test_repo_allowlist_is_valid_and_classifies_known_provenance(self):
        entries = external_links.load_ignore(external_links.ROOT / "docs" / "external-links-ignore.json")
        for url, cls in (("https://claude.ai/chat/0daa58e2", "auth_gated"),
                         ("https://claude.ai/project/x", "auth_gated"),
                         ("https://versforms.pages.dev/links/", "unregistered_or_prelaunch")):
            self.assertEqual(external_links.classify(url, entries)["class"], cls)
        self.assertIsNone(external_links.classify(
            "https://developers.facebook.com/docs/instagram-platform/content-publishing", entries))


if __name__ == "__main__":
    unittest.main()
