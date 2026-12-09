"""tools/secret_scan.py: every rule fires on a synthetic sample, output never shows a match, the allow list
holds, and the repository itself is clean (issue #756).

Every sample is assembled at run time from pieces, so no line of this file is itself a credential, a
private key, a custody path or a mailbox, and the scan does not flag its own tests.
"""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import secret_scan as ss  # noqa: E402

FILL = "Zq3x" * 12  # obviously fake filler, long enough for any token length

SAMPLES = {
    "github-token": "token = " + "gh" + "p_" + FILL[:36],
    "anthropic-key": "key = " + "sk" + "-ant-" + FILL[:30],
    "openai-key": "key = " + "sk" + "-proj-" + FILL[:40],
    "aws-access-key": "id = " + "AK" + "IA" + "ABCDEFGHIJKLMNOP",
    "aws-secret-key": "aws_secret_" + "access_key = " + FILL[:40],
    "cloudflare-token": "CLOUDFLARE_API_" + "TOKEN = " + FILL[:40],
    "bearer-token": "Authorization: Bear" + "er " + FILL[:30],
    "private-key": "-" * 5 + "BEGIN " + "OPENSSH PRIVATE" + " KEY" + "-" * 5,
    "env-assignment": "SERVICE_API_" + "TOKEN=" + "n0t-a-real-" + FILL[:10],
    "cloudflare-id": 'account_' + 'id = "' + "0123456789abcdef" * 2 + '"',
    "email": "write to " + "someone" + "@" + "corp-fixture" + ".com for details",
    "private-path": "cd " + ss._ARCHIVE + "/Media/intake/set-1",
}


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


class Repo(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "config", "user.email", "fixture@example.test")
        git(self.root, "config", "user.name", "fixture")
        git(self.root, "config", "core.hooksPath", "/dev/null")  # a global commit hook would block the planted samples
        (self.root / "tools").mkdir()

    def put(self, rel, text, add=True):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if add:
            git(self.root, "add", "-f", rel)

    def allow(self, entries, ceiling=None):
        self.put(ss.ALLOW, json.dumps({"ceiling": len(entries) if ceiling is None else ceiling, "entries": entries}))

    def commit(self, msg="c"):
        git(self.root, "commit", "-q", "-m", msg)

    def run_scan(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = ss.main(["--root", str(self.root), *args])
        return rc, out.getvalue(), err.getvalue()


class Rules(Repo):
    def test_every_rule_fires_on_its_sample(self):
        self.assertEqual(set(SAMPLES) | {"env-file"}, set(ss.RULE_NAMES))
        for rule, sample in SAMPLES.items():
            with self.subTest(rule=rule):
                fired = {r for r, _ in ss.scan_line(sample)}
                self.assertIn(rule, fired)

    def test_a_capture_repository_path_fires_private_path(self):
        sample = "export is at " + ss._CAPTURE + "/exports/day-1.json"
        self.assertIn("private-path", {r for r, _ in ss.scan_line(sample)})

    def test_the_private_capture_repository_name_alone_does_not_fire(self):
        self.assertEqual(list(ss.scan_line("device capture stays in " + ss._CAPTURE + ", a separate repository")), [])

    def test_other_key_formats_fire(self):
        for rule, sample in (
            ("github-token", "github_" + "pat_" + FILL[:30]),
            ("aws-access-key", "AS" + "IA" + "ABCDEFGHIJKLMNOP"),
            ("private-key", "-" * 5 + "BEGIN " + "RSA PRIVATE" + " KEY" + "-" * 5),
            ("private-key", "-" * 5 + "BEGIN " + "PRIVATE" + " KEY" + "-" * 5),
            ("cloudflare-id", 'data' + 'base_id = "' + "01234567-89ab-cdef-0123-456789abcdef" + '"'),
        ):
            with self.subTest(sample=rule):
                self.assertIn(rule, {r for r, _ in ss.scan_line(sample)})

    def test_an_env_file_fires_but_its_template_does_not(self):
        self.put(".env", "")
        self.put("app/.env.local", "")
        self.put(".env.example", "")
        got = [(r, rel) for r, rel, _n, _m in ss.scan_tree(self.root)]
        self.assertEqual(sorted(got), [("env-file", ".env"), ("env-file", "app/.env.local")])

    def test_rule_level_exemptions_are_not_findings(self):
        for line in (
            "owner" + "@example" + ".test",
            "owner" + "@mail." + "example.invalid",
            "a" + "@example" + ".org",
            "git" + "@github" + ".com:owner/repo.git",
            "SOME_" + "KEY = " + '"_timezone"',
            "API_" + "TOKEN = " + "<your-token>",
            "API_" + "TOKEN = " + "${TOKEN}",
            "API_" + "TOKEN=",
            "SECRET_" + "KEY = " + "os.environ[name]",
            "Authorization: Bearer ${TOKEN}",
            "Authorization: Bearer <token>",
            "icon" + "@2x" + ".png",
        ):
            with self.subTest(line=line):
                self.assertEqual(list(ss.scan_line(line)), [])

    def test_a_reserved_looking_but_real_domain_still_fires(self):
        self.assertIn("email", {r for r, _ in ss.scan_line("a" + "@" + "contest.com")})
        self.assertIn("email", {r for r, _ in ss.scan_line("a" + "@" + "notexample.com")})

    def test_binary_files_are_skipped_and_text_is_read(self):
        self.put("blob.bin", "\0" + SAMPLES["github-token"])
        self.put("note.txt", SAMPLES["github-token"])
        self.assertEqual([rel for _r, rel, _n, _m in ss.scan_tree(self.root)], ["note.txt"])

    def test_a_long_single_line_is_scanned(self):
        self.put("data.json", '{"k": "' + "a" * 50000 + '", "t": "' + SAMPLES["github-token"][8:] + '"}')
        self.assertEqual([r for r, *_ in ss.scan_tree(self.root)], ["github-token"])


class Output(Repo):
    def test_output_names_rule_file_and_line_and_never_the_match(self):
        self.put("docs/a.txt", "first\n" + SAMPLES["github-token"] + "\n")
        self.put("docs/b.txt", SAMPLES["private-key"] + "\n")
        self.put("docs/c.txt", SAMPLES["email"] + "\n" + SAMPLES["private-path"] + "\n")
        rc, out, err = self.run_scan()
        self.assertEqual(rc, 1)
        self.assertIn("github-token  docs/a.txt:2", out)
        self.assertIn("private-key  docs/b.txt:1", out)
        self.assertIn("email  docs/c.txt:1", out)
        self.assertIn("private-path  docs/c.txt:2", out)
        for piece in (FILL[:20], "corp-fixture", "/Media/intake", "n0t-a-real-", "someone", "OPENSSH"):
            self.assertNotIn(piece, out + err)

    def test_clean_tree_exits_zero(self):
        self.put("docs/a.txt", "nothing to see\n")
        rc, out, _ = self.run_scan()
        self.assertEqual(rc, 0)
        self.assertIn("0 problem(s)", out)

    def test_not_a_git_checkout_cannot_run(self):
        with tempfile.TemporaryDirectory() as d:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = ss.main(["--root", d])
        self.assertEqual(rc, 2)
        self.assertIn("could not run", err.getvalue())


class RoundTwo(Repo):
    def test_a_trailing_comment_does_not_hide_a_literal_secret(self):
        self.assertTrue(ss.scan_line('TOKEN="A1b2C3d4E5f6G7h8" # production'))
        self.assertTrue(ss.scan_line("export DB_PASSWORD=n0t-A-real-pass  # prod"))

    def test_an_added_line_starting_plus_plus_does_not_hide_the_rest_of_the_diff(self):
        self.put("docs/a.txt", "x\n")
        self.commit()
        git(self.root, "branch", "base")
        self.put("docs/a.txt", "x\n++ note\n" + SAMPLES["github-token"] + "\n")
        rc, out, _ = self.run_scan("--diff", "base")
        self.assertEqual(rc, 1)
        self.assertIn("github-token  docs/a.txt:3", out)

    def test_a_tracked_symlink_target_is_scanned(self):
        (self.root / "capture").symlink_to(ss._ARCHIVE + "/Media/intake/private-export")
        git(self.root, "add", "-f", "capture")
        rc, out, _ = self.run_scan()
        self.assertEqual(rc, 1)
        self.assertIn("private-path  capture:1", out)


class RoundThree(Repo):
    def test_aws_secret_key_lowercase_and_non_word_endings(self):
        key = "aws_secret_" + "access_key"
        for tail in (FILL[:40], FILL[:39] + "+", FILL[:39] + "/", FILL[:39] + "="):
            for line in (key + " = " + tail, key + ": '" + tail + "'", key.upper() + "=" + tail):
                with self.subTest(line=line[:24] + "..." + line[-3:]):
                    self.assertIn("aws-secret-key", {r for r, _ in ss.scan_line(line)})
        self.assertNotIn("aws-secret-key", {r for r, _ in ss.scan_line(key + " = " + FILL[:41])})

    def test_a_quoted_password_with_spaces_fires(self):
        for line in ('DB_PASS' + 'WORD = "correct horse battery"', "API_" + "SECRET = 'two words here'"):
            with self.subTest(line=line[:12]):
                self.assertIn("env-assignment", {r for r, _ in ss.scan_line(line)})
        self.assertEqual(list(ss.scan_line("API_" + 'TOKEN = "your token here"')), [])

    def test_diff_parsing_ignores_color_and_external_diff_config(self):
        self.put("docs/a.txt", "x\n")
        self.commit()
        git(self.root, "branch", "base")
        self.put("docs/a.txt", "x\n" + SAMPLES["github-token"] + "\n")
        for key, val in (("color.ui", "always"), ("color.diff", "always"), ("diff.noprefix", "true"),
                         ("diff.mnemonicPrefix", "true"), ("diff.external", "false")):
            git(self.root, "config", key, val)
        rc, out, _ = self.run_scan("--diff", "base")
        self.assertEqual(rc, 1)
        self.assertIn("github-token  docs/a.txt:2", out)


class AllowList(Repo):
    def entry(self, **kw):
        base = {"file": "docs/a.txt", "rule": "private-path", "match": "/Media/intake", "reason": "describes the custody area"}
        base.update(kw)
        return base

    def test_an_entry_with_a_reason_accepts_exactly_its_match(self):
        self.put("docs/a.txt", SAMPLES["private-path"] + "\n")
        self.allow([self.entry()])
        self.assertEqual(self.run_scan()[0], 0)
        self.put("docs/a.txt", SAMPLES["private-path"] + "\ncd " + ss._ARCHIVE + "/Projects/other\n")
        rc, out, _ = self.run_scan()
        self.assertEqual(rc, 1)
        self.assertIn("private-path  docs/a.txt:2", out)
        self.assertNotIn("docs/a.txt:1", out)

    def test_a_glob_and_a_list_of_files_cover(self):
        self.put("docs/a.txt", SAMPLES["private-path"] + "\n")
        self.put("docs/b.txt", SAMPLES["private-path"] + "\n")
        self.allow([self.entry(file=["docs/a.txt", "docs/b.*"])])
        self.assertEqual(self.run_scan()[0], 0)

    def test_a_stale_entry_is_a_finding(self):
        self.put("docs/a.txt", "clean\n")
        self.allow([self.entry()])
        rc, out, _ = self.run_scan()
        self.assertEqual(rc, 1)
        self.assertIn("stale allow-list entry 1", out)

    def test_an_entry_without_a_reason_is_a_finding(self):
        self.put("docs/a.txt", SAMPLES["private-path"] + "\n")
        for reason in ("", "  ", None):
            with self.subTest(reason=reason):
                e = self.entry()
                if reason is None:
                    del e["reason"]
                else:
                    e["reason"] = reason
                self.allow([e])
                rc, out, _ = self.run_scan()
                self.assertEqual(rc, 1)
                self.assertIn("has no reason", out)

    def test_private_path_and_email_entries_need_a_match(self):
        self.put("docs/a.txt", SAMPLES["private-path"] + "\n")
        e = self.entry()
        del e["match"]
        self.allow([e])
        self.assertIn("needs a `match`", self.run_scan()[1])

    def test_an_unknown_rule_is_a_finding(self):
        self.put("docs/a.txt", "clean\n")
        self.allow([self.entry(rule="no-such-rule")])
        self.assertIn("unknown rule", self.run_scan()[1])

    def test_more_entries_than_the_ceiling_is_a_finding(self):
        self.put("docs/a.txt", SAMPLES["private-path"] + "\n")
        self.allow([self.entry()], ceiling=0)
        rc, out, _ = self.run_scan()
        self.assertEqual(rc, 1)
        self.assertIn("over the ceiling", out)

    def test_a_missing_ceiling_is_a_finding(self):
        self.put("docs/a.txt", "clean\n")
        self.put(ss.ALLOW, json.dumps({"entries": []}))
        self.assertIn("ceiling", self.run_scan()[1])

    def test_a_broken_allow_file_cannot_run(self):
        self.put(ss.ALLOW, "{not json")
        self.assertEqual(self.run_scan()[0], 2)

    def test_the_allow_list_file_is_not_scanned(self):
        self.allow([self.entry(match=ss._ARCHIVE + "/Media/intake")])
        self.put("docs/a.txt", "clean\n")
        self.assertNotIn("private-path  " + ss.ALLOW, self.run_scan()[1])


class Review(Repo):
    def test_bare_secret_names_fire_like_prefixed_ones(self):
        for name in ("PASS" + "WORD", "TO" + "KEN", "DB_PASS" + "WORD"):
            with self.subTest(name=name):
                line = f'{name}="' + "n0t-a-real-" + FILL[:10] + '"'
                self.assertEqual([r for r, _ in ss.scan_line(line)], ["env-assignment"])
        self.assertEqual(list(ss.scan_line("TO" + 'KEN="<your-token>"')), [])
        self.assertEqual(list(ss.scan_line("PASS" + 'WORD="_timezone"')), [])

    def test_lines_in_a_non_ascii_or_quoted_filename_are_scanned(self):
        self.put("a.txt", "x\n")
        self.commit("base")
        git(self.root, "branch", "base")
        for name in ("caf\u00e9.txt", 'q"uote.txt', "sp ace.txt"):
            self.put(name, "fine\n" + SAMPLES["private-key"] + "\n")
        self.commit("topic")
        rc, out, _ = self.run_scan("--diff", "base")
        self.assertEqual(rc, 1)
        self.assertEqual(out.count("private-key"), 3)
        self.assertIn("private-key  caf\u00e9.txt:2", out)
        self.assertIn('private-key  q"uote.txt:2', out)
        self.assertIn("private-key  sp ace.txt:2", out)

    def test_the_quoted_header_decoder(self):
        self.assertEqual(ss._diff_path('"b/caf\\303\\251.txt"'), "b/caf\u00e9.txt"[2:])
        self.assertIsNone(ss._diff_path("/dev/null"))

    def test_the_gate_fails_on_a_broken_allow_list_and_skips_only_a_non_git_tree(self):
        import check
        (self.root / "tools").mkdir(exist_ok=True)
        (self.root / "tools" / "secret_scan.py").write_text("")
        self.put(ss.ALLOW, "{not json")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(check.run_secret_scan(self.root), 1)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "tools").mkdir()
            (Path(d) / "tools" / "secret_scan.py").write_text("")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(check.run_secret_scan(Path(d)), 0)


class Diff(Repo):
    def test_only_added_lines_since_the_merge_base_are_scanned(self):
        self.put("old.txt", SAMPLES["github-token"] + "\n")
        self.commit("base")
        git(self.root, "branch", "base")
        git(self.root, "checkout", "-q", "-b", "topic")
        self.put("new.txt", "fine\n" + SAMPLES["private-key"] + "\n")
        self.commit("topic")
        rc, out, _ = self.run_scan("--diff", "base")
        self.assertEqual(rc, 1)
        self.assertIn("private-key  new.txt:2", out)
        self.assertNotIn("old.txt", out)
        self.assertNotIn("stale", out)

    def test_a_clean_change_passes_and_an_unknown_ref_cannot_run(self):
        self.put("a.txt", "x\n")
        self.commit("base")
        git(self.root, "branch", "base")
        self.put("b.txt", "y\n")
        self.assertEqual(self.run_scan("--diff", "base")[0], 0)
        self.assertEqual(self.run_scan("--diff", "no-such-ref")[0], 2)


class Gate(unittest.TestCase):
    def test_the_repository_scans_clean(self):
        lines, total = ss.run_check(ROOT)
        self.assertEqual(lines, [])
        self.assertGreater(total, 0)  # the allow list is in use, so the scan is reading files

    def test_the_tool_and_its_tests_do_not_flag_themselves(self):
        for rel in ("tools/secret_scan.py", "tests/test_secret_scan.py", "docs/check.md"):
            with self.subTest(rel=rel):
                self.assertEqual(ss.scan_text(rel, (ROOT / rel).read_text()), [])

    def test_the_allow_list_of_the_repository_is_well_formed(self):
        entries, ceiling, problems = ss.load_allow(ROOT)
        self.assertEqual(problems, [])
        self.assertEqual(ceiling, len(entries))


if __name__ == "__main__":
    unittest.main()
