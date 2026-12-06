"""public_audit_issue: open / update / close logic and the audit's --json output, all offline."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import public_audit as pa  # noqa: E402
import public_audit_issue as pi  # noqa: E402

FINDINGS = {"tool": "public_audit", "exit": 2, "url": "https://example.test", "counts": {"author": 3, "differs": 1},
            "findings": ["1 public line(s) differs: p001-0-1"], "packages": 0}
CLEAN = {"tool": "public_audit", "exit": 0, "url": "https://example.test", "counts": {"author": 4}, "findings": [], "packages": 0}


class Fake:
    def __init__(self, issues=()):
        self.issues, self.calls = list(issues), []

    def __call__(self, args, payload=None):
        self.calls.append((args, payload))
        if "GET" in args:
            return self.issues
        return {}


def write(d, doc, name="r.json"):
    p = Path(d) / name
    p.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
    return str(p)


class Plan(unittest.TestCase):
    def test_clean_without_issue_does_nothing(self):
        self.assertEqual(pi.plan(CLEAN, None, 0, None)["action"], "none")

    def test_clean_closes_open_issue_with_comment(self):
        p = pi.plan(CLEAN, None, 0, {"number": 5, "body": "x"}, "http://run", "T")
        self.assertEqual(p["action"], "close")
        self.assertIn("clean", p["comment"])
        self.assertIn("http://run", p["comment"])

    def test_findings_open_new_issue(self):
        p = pi.plan(FINDINGS, None, 2, None, "http://run", "T")
        self.assertEqual(p["action"], "open")
        self.assertIn("p001-0-1", p["body"])
        self.assertIn("Lines: author 3, differs 1", p["body"])
        self.assertIsNone(p["comment"])

    def test_findings_update_comment_only_when_changed(self):
        first = pi.plan(FINDINGS, None, 2, None, "http://run1", "T1")["body"]
        same = pi.plan(FINDINGS, None, 2, {"number": 5, "body": first}, "http://run2", "T2")
        self.assertEqual(same["action"], "update")
        self.assertIsNone(same["comment"])
        other = dict(FINDINGS, findings=["alt text outside the uniform template: 'x'"])
        changed = pi.plan(other, None, 2, {"number": 5, "body": first}, "http://run2", "T2")
        self.assertIsNotNone(changed["comment"])

    def test_checker_failure_is_not_a_finding_and_never_closes(self):
        for status in (3, 1, 64):
            p = pi.plan({}, "the audit wrote no readable report (OSError)", status, {"number": 5, "body": ""})
            self.assertEqual(p["action"], "update")
            self.assertIn("not a finding about the site", p["body"])
            self.assertIn(f"checker error (exit {status})", p["body"])
        self.assertEqual(pi.plan({}, "r", 3, None)["action"], "open")

    def test_long_findings_are_capped(self):
        many = dict(FINDINGS, findings=[f"f{i}" for i in range(pi.MAX_FINDINGS + 5)])
        body = pi.plan(many, None, 2, None)["body"]
        self.assertIn("and 5 more", body)
        self.assertNotIn(f"f{pi.MAX_FINDINGS + 4}", body)


class Report(unittest.TestCase):
    def test_load_report(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(pi.load_report(write(d, FINDINGS))[1], None)
            self.assertIsNotNone(pi.load_report(Path(d) / "missing.json")[1])
            self.assertIsNotNone(pi.load_report(write(d, "not json"))[1])
            self.assertIsNotNone(pi.load_report(write(d, {"tool": "other", "findings": []}))[1])


class Main(unittest.TestCase):
    def run_main(self, doc, status, issues=()):
        fake = Fake(issues)
        with tempfile.TemporaryDirectory() as d:
            rc = pi.main(["--report", write(d, doc), "--status", str(status), "--repo", "o/r"], fake, "T")
        return rc, fake

    def writes(self, fake):
        return [c for c in fake.calls if "GET" not in c[0]]

    def test_findings_open_issue(self):
        rc, fake = self.run_main(FINDINGS, 2)
        self.assertEqual(rc, 0)
        (args, payload), = self.writes(fake)
        self.assertEqual(args[0], "repos/o/r/issues")
        self.assertEqual(payload["title"], "Public audit findings")

    def test_finds_only_the_exact_title_and_no_pull_requests(self):
        issues = [{"number": 1, "title": "Public audit findings (old)"},
                  {"number": 2, "title": pi.TITLE, "pull_request": {}},
                  {"number": 3, "title": pi.TITLE, "body": ""}]
        rc, fake = self.run_main(CLEAN, 0, issues)
        self.assertEqual(self.writes(fake)[0][0][0], "repos/o/r/issues/3/comments")
        patch = self.writes(fake)[-1]
        self.assertEqual(patch[1]["state"], "closed")

    def test_clean_with_no_issue_makes_no_write(self):
        rc, fake = self.run_main(CLEAN, 0)
        self.assertEqual(self.writes(fake), [])

    def test_report_exit_mismatch_is_a_checker_error(self):
        rc, fake = self.run_main(CLEAN, 2)
        (args, payload), = self.writes(fake)
        self.assertIn("checker error", payload["body"])

    def test_missing_report_opens_checker_error(self):
        fake = Fake()
        rc = pi.main(["--report", "/nonexistent/r.json", "--status", "3", "--repo", "o/r"], fake, "T")
        (args, payload), = [c for c in fake.calls if "GET" not in c[0]]
        self.assertIn("checker error (exit 3)", payload["body"])

    def test_dry_run_changes_nothing(self):
        fake = Fake()
        with tempfile.TemporaryDirectory() as d:
            pi.main(["--report", write(d, FINDINGS), "--status", "2", "--repo", "o/r", "--dry-run"], fake, "T")
        self.assertEqual([c for c in fake.calls if "GET" not in c[0]], [])

    def test_usage_error(self):
        self.assertEqual(pi.main(["--status", "x"], Fake(), "T"), 64)

    def test_pagination_finds_issue_on_second_page(self):
        pages = [[{"number": i, "title": "other"} for i in range(100)], [{"number": 200, "title": pi.TITLE}]]

        def call(args, payload=None):
            return pages[int([a for a in args if a.startswith("page=")][0][5:]) - 1]
        self.assertEqual(pi.find_open("o/r", call)["number"], 200)


class AuditJson(unittest.TestCase):
    def test_stop_writes_error_json_and_findings_write_counts(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "sub" / "r.json"
            rc = pa.main(["--posts", str(Path(d) / "nope"), "--json", str(out)])
            self.assertEqual(rc, pa.EXIT_STOP)
            doc = json.loads(out.read_text())
            self.assertEqual((doc["tool"], doc["exit"]), ("public_audit", 3))
            self.assertIn("error", doc)
            self.assertEqual(pi.load_report(out)[1], None)

    def test_result_json_has_no_poem_text_fields(self):
        site = {"findings": ["a"], "counts": {"author": 2}}
        doc = pa.result_json(site, [(Path("/x/vf-0001"), ["bad"])], "u", 2)
        self.assertEqual(doc["findings"], ["a", "x/vf-0001: bad"])
        self.assertEqual(set(doc), {"tool", "exit", "url", "findings", "counts", "packages"})

    def test_posts_only_run_writes_json(self):
        with tempfile.TemporaryDirectory() as d:
            posts = Path(d) / "posts"
            posts.mkdir()
            out = Path(d) / "r.json"
            self.assertEqual(pa.main(["--posts", str(posts), "--json", str(out)]), pa.EXIT_OK)
            doc = json.loads(out.read_text())
            self.assertEqual((doc["exit"], doc["findings"], doc["packages"]), (0, [], 0))


if __name__ == "__main__":
    unittest.main()
