"""suites_report: the red-main issue carries failing test names and a log excerpt (#761); all offline."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import suites_report as sr  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "suites_report"
RUN = "https://github.com/o/r/actions/runs/900"


def fixture(name):
    return (FIX / name).read_text(encoding="utf-8")


class FakeGh:
    """Stands in for `gh api`: records writes, serves canned reads."""

    def __init__(self, logs, jobs, existing=None, prev_failed=("node-tests",), fail_logs=()):
        self.logs, self.jobs, self.existing = logs, jobs, existing
        self.prev_failed, self.fail_logs = prev_failed, set(fail_logs)
        self.writes = []

    def call(self, args, payload=None):
        path = next(a for a in args if a.startswith("repos/"))
        if payload is not None or "--input" in args:
            self.writes.append((args, payload))
            return None
        if path.endswith("/issues"):
            return [self.existing] if self.existing else []
        if path.endswith("/actions/runs/900/jobs"):
            return {"jobs": self.jobs}
        if path.endswith("/actions/runs/800/jobs"):
            return {"jobs": [{"name": n, "conclusion": "failure"} for n in self.prev_failed]}
        if "/workflows/" in path:
            return {"workflow_runs": [{"id": 900, "conclusion": "failure"}, {"id": 800, "conclusion": "failure"}]}
        if path.endswith("/pulls"):
            return [{"number": 42, "merged_at": "2026-12-08T09:00:00Z"}]
        if "/commits/" in path:
            return {"author": {"login": "someone"}, "commit": {"message": "Fix reader (#42)\n\nbody"}}
        raise AssertionError(path)

    def text(self, path):
        jid = path.split("/")[-2]
        if jid in self.fail_logs:
            raise RuntimeError("410 gone")
        return self.logs[jid]


def jobs():
    return [
        {"id": 1, "name": "node-tests", "conclusion": "failure", "html_url": RUN + "/job/1"},
        {"id": 2, "name": "py-tests (3/6)", "conclusion": "failure", "html_url": RUN + "/job/2"},
        {"id": 3, "name": "py-tests (1/6)", "conclusion": "success", "html_url": RUN + "/job/3"},
        {"id": 4, "name": "release-gate", "conclusion": "success"},
    ]


def needs(**kw):
    return {k: {"result": v} for k, v in kw.items()}


class Parsing(unittest.TestCase):
    def test_node_failures_skip_skipped_tests_and_colours(self):
        names = sr.parse_failures(sr.clean_log(fixture("node_fail.log")))
        self.assertEqual(names, ["node: menu stays hidden until tapped", "node: overlay red"])

    def test_pytest_failures_drop_the_trailing_reason(self):
        names = sr.parse_failures(sr.clean_log(fixture("pytest_fail.log")))
        self.assertEqual(names, ["pytest: tests/test_feeds.py::test_feed_has_items",
                                 "pytest: tests/test_feeds.py::TestAtom::test_ids[a-b]"])

    def test_unittest_failures_are_listed_once(self):
        names = sr.parse_failures(sr.clean_log(fixture("unittest_fail.log")))
        self.assertEqual(names, ["unittest: test_rule_one (test_workflow_audit.Rules.test_rule_one)",
                                 "unittest: test_loads (test_gate_timing.Budget.test_loads)"])

    def test_gate_receipt_lines_are_parsed(self):
        names = sr.parse_failures(sr.clean_log(fixture("gate_receipt.log")))
        self.assertEqual(names, ["unittest: test_rule_one (test_workflow_audit.Rules.test_rule_one)",
                                 "unittest: test_loads (test_gate_timing.Budget.test_loads)",
                                 "node: menu stays hidden until tapped"])
        # the same failure seen both as a raw header and in the receipt is listed once
        both = sr.clean_log("FAIL: test_a (m.C.test_a)\n    failed: FAIL: test_a (m.C.test_a)")
        self.assertEqual(sr.parse_failures(both), ["unittest: test_a (m.C.test_a)"])

    def test_tail_is_the_failing_step_not_the_post_step(self):
        tail = sr.failing_step_tail(sr.clean_log(fixture("node_fail.log")))
        self.assertTrue(tail[-1].startswith("##[error]"))
        self.assertFalse(any("Post step" in l for l in tail))
        long = [f"line {i}" for i in range(100)] + ["##[error]boom"]
        self.assertEqual(len(sr.failing_step_tail(long)), 40)
        self.assertEqual(sr.failing_step_tail(long)[-1], "##[error]boom")

    def test_tail_without_an_error_marker_is_the_end_of_the_log(self):
        self.assertEqual(sr.failing_step_tail(["a", "b", "c"], 2), ["b", "c"])


class Redaction(unittest.TestCase):
    def test_secrets_are_removed(self):
        samples = [
            "ghp_" + "a" * 36, "github_pat_" + "B" * 30, "sk-ant-" + "c" * 30, "AKIA" + "D" * 16,
            "Authorization: Bearer " + "e" * 30, "https://user:hunter2@example.com/x",
            "API_KEY=abcdef", '{"password": "json-pass-word", "api_key": "json-key-value"}', 'PASSWORD: "pa ss"', "::add-mask::sekrit",
            "-----" + "BEGIN PRIVATE KEY-----\nMIIE\n-----" + "END PRIVATE KEY-----",
        ]
        for s in samples:
            out = sr.redact(s)
            self.assertIn("[redacted]", out, s)
            for leak in ("hunter2", "abcdef", "json-pass-word", "json-key-value", "pa ss", "sekrit", "MIIE", "a" * 20, "e" * 20):
                self.assertNotIn(leak, out, s)

    def test_multiline_key_is_removed_even_when_its_header_is_outside_the_tail(self):
        key = ["-----" + "BEGIN PRIVATE KEY-----"] + [f"MIIEvQIBADANBgkq{i:04d}SECRETBODY" for i in range(60)] + ["-----" + "END PRIVATE KEY-----"]
        log = "##[group]Run x\n" + "\n".join(key) + "\nnot ok 1 - t\n##[error]boom\n"
        section = sr.job_section("node-tests", None, log, "no")
        self.assertNotIn("SECRETBODY", section)
        self.assertNotIn("MIIEvQ", section)

    def test_escaped_quotes_inside_a_secret_value_are_consumed(self):
        log = "##[group]Run x\n" + json.dumps({"password": 'prefix"still-secret-suffix', "k": 1}) + "\n##[error]x\n"
        section = sr.job_section("node-tests", None, log, "no")
        self.assertNotIn("still-secret-suffix", section)
        self.assertNotIn("prefix", section)

    def test_plain_text_is_unchanged(self):
        self.assertEqual(sr.redact("not ok 2 - menu stays hidden"), "not ok 2 - menu stays hidden")

    def test_log_secret_does_not_reach_the_body(self):
        gh = FakeGh({"1": fixture("node_fail.log")}, jobs())
        body = sr.build("o/r", "abc123", "900", RUN, "push", needs(**{"node-tests": "failure"}), gh.call, gh.text)
        self.assertNotIn("hunter2valueabcdef", body)
        self.assertIn("[redacted]", body)


class Body(unittest.TestCase):
    def build(self, n, gh):
        return sr.build("o/r", "abc123", "900", RUN, "push", n, gh.call, gh.text)

    def test_node_failure_body(self):
        gh = FakeGh({"1": fixture("node_fail.log")}, jobs())
        body = self.build(needs(**{"node-tests": "failure", "release-gate": "success"}), gh)
        for want in ("menu stays hidden until tapped", "Commit author: someone", "Merged pull request: #42",
                     "Failed on the previous push: yes", "Process completed with exit code 1", f"Run: {RUN}"):
            self.assertIn(want, body)
        self.assertNotIn("Post step output", body)
        self.assertNotIn("release-gate", body)

    def test_multiple_jobs_each_get_a_section_and_sharded_jobs_match(self):
        gh = FakeGh({"1": fixture("node_fail.log"), "2": fixture("unittest_fail.log")}, jobs())
        body = self.build(needs(**{"node-tests": "failure", "py-tests": "failure", "release-gate": "success"}), gh)
        self.assertIn("### node-tests", body)
        self.assertIn("### py-tests (3/6)", body)
        self.assertNotIn("py-tests (1/6)", body)
        self.assertIn("test_rule_one", body)
        self.assertEqual(body.count("Failed on the previous push:"), 2)
        self.assertIn("Failed on the previous push: no", body)  # py-tests did not fail before

    def test_pytest_names_in_body(self):
        gh = FakeGh({"1": fixture("pytest_fail.log")}, jobs())
        body = self.build(needs(**{"node-tests": "failure"}), gh)
        self.assertIn("tests/test_feeds.py::test_feed_has_items", body)

    def test_log_unavailable_says_so_and_still_links_the_run(self):
        gh = FakeGh({}, jobs(), fail_logs=("1",))
        body = self.build(needs(**{"node-tests": "failure"}), gh)
        self.assertIn("could not be fetched", body)
        self.assertIn(f"Run: {RUN}", body)
        self.assertNotIn("Failing tests", body)

    def test_job_missing_from_the_api_still_reported(self):
        gh = FakeGh({}, [])
        body = self.build(needs(**{"studio-cf-py": "failure"}), gh)
        self.assertIn("### studio-cf-py", body)
        self.assertIn("could not be fetched", body)

    def test_over_long_log_is_cut_with_a_note(self):
        huge = "\n".join(f"not ok {i} - test number {i} " + "x" * 300 for i in range(2000)) + "\n##[error]boom\n"
        gh = FakeGh({"1": huge, "2": huge}, jobs())
        body = self.build(needs(**{"node-tests": "failure", "py-tests": "failure"}), gh)
        self.assertLessEqual(len(body), 65536)
        self.assertIn("and 1960 more", body)
        self.assertIn("### py-tests (3/6)", body)  # the first job does not starve the second
        small = sr.cut("y" * 70000)
        self.assertLessEqual(len(small), sr.BODY_LIMIT)
        self.assertIn("Body cut at", small)

    def test_two_long_jobs_keep_fences_and_the_run_link(self):
        huge = "\n".join(f"not ok {i} - test number {i} " + "x" * 300 for i in range(2000)) + "\n##[error]boom\n"
        gh = FakeGh({"1": huge, "2": huge}, jobs())
        body = self.build(needs(**{"node-tests": "failure", "py-tests": "failure"}), gh)
        self.assertLessEqual(len(body), 65536)
        self.assertEqual(body.count("```") % 2, 0)
        self.assertTrue(body.rstrip().endswith(f"Run: {RUN}"))
        self.assertIn("### node-tests", body)
        self.assertIn("### py-tests (3/6)", body)

    def test_backticks_in_a_log_do_not_close_the_block(self):
        log = "##[group]Run x\n```\nnot ok 1 - a`b\n##[error]x\n"
        section = sr.job_section("node-tests", None, log, "no")
        self.assertEqual(section.count("```"), 2)

    def test_previous_push_unknown(self):
        gh = FakeGh({"1": fixture("node_fail.log")}, jobs())
        orig = gh.call

        def call(args, payload=None):
            if any("/workflows/" in a for a in args):
                raise RuntimeError("nope")
            return orig(args, payload)
        body = sr.build("o/r", "abc", "900", RUN, "push", needs(**{"node-tests": "failure"}), call, gh.text)
        self.assertIn("unknown (the previous push run could not be read)", body)


class RealWrapper(unittest.TestCase):
    def test_gh_json_sends_the_payload_on_stdin(self):
        seen = {}

        class P:
            returncode, stdout, stderr = 0, "{}", ""

        def fake_run(cmd, **kw):
            seen["cmd"], seen["input"] = cmd, kw.get("input")
            return P()
        orig = sr.subprocess.run
        sr.subprocess.run = fake_run
        try:
            sr.apply("o/r", {"action": "open", "body": "b", "comment": None}, None)  # the production wrapper by default
        finally:
            sr.subprocess.run = orig
        self.assertEqual(seen["cmd"][:2], ["gh", "api"])
        self.assertIn("--input", seen["cmd"])
        self.assertEqual(json.loads(seen["input"]), {"title": sr.TITLE, "body": "b"})


class Issue(unittest.TestCase):
    def run_main(self, gh, n, tmp_env=None):
        env = {"NEEDS_JSON": json.dumps(n)}
        rc = sr.main(["--repo", "o/r", "--sha", "abc", "--run-id", "900", "--run-url", RUN],
                     call=gh.call, text=gh.text, environ=env)
        self.assertEqual(rc, 0)
        return gh.writes

    def test_opens_one_issue(self):
        gh = FakeGh({"1": fixture("node_fail.log")}, jobs())
        w = self.run_main(gh, needs(**{"node-tests": "failure"}))
        self.assertEqual(len(w), 1)
        self.assertEqual(w[0][1]["title"], "Main is red: suites")
        self.assertIn("menu stays hidden", w[0][1]["body"])

    def test_updates_the_open_issue_instead_of_opening_a_second(self):
        gh = FakeGh({"1": fixture("node_fail.log")}, jobs(), existing={"number": 7, "title": sr.TITLE, "body": "old"})
        w = self.run_main(gh, needs(**{"node-tests": "failure"}))
        self.assertEqual(len(w), 1)
        self.assertIn("-X", w[0][0])
        self.assertIn("PATCH", w[0][0])
        self.assertIn("repos/o/r/issues/7", w[0][0])
        self.assertIn("menu stays hidden", w[0][1]["body"])

    def test_green_closes_the_open_issue(self):
        gh = FakeGh({}, jobs(), existing={"number": 7, "title": sr.TITLE, "body": "old"})
        w = self.run_main(gh, needs(**{"node-tests": "success"}))
        self.assertEqual(len(w), 2)
        self.assertIn("Main is green again", w[0][1]["body"])
        self.assertEqual(w[1][1], {"state": "closed"})

    def test_cancelled_run_does_not_close_and_green_without_issue_does_nothing(self):
        gh = FakeGh({}, jobs(), existing={"number": 7, "title": sr.TITLE, "body": "old"})
        self.assertEqual(self.run_main(gh, needs(**{"node-tests": "cancelled", "py-tests": "success"})), [])
        self.assertEqual(self.run_main(FakeGh({}, jobs()), needs(**{"node-tests": "success"})), [])

    def test_unreadable_needs_is_a_usage_error(self):
        self.assertEqual(sr.main(["--repo", "o/r", "--sha", "a", "--run-id", "1", "--run-url", "u"],
                                 environ={"NEEDS_JSON": "nope"}), 64)


if __name__ == "__main__":
    unittest.main()
