"""tests/test_docs_paths.py

tools/docs_paths.py (#522): fixed-text checks plus the real-repo run.

Covered:
- a documented path that exists (pass) and one that does not (missing path),
- a documented command whose tool is missing,
- a documented flag the tool does not declare (missing flag),
- placeholders that must be skipped (<piece>, EXPORT_DIR, MIME types, timezones),
- the DOCUMENTED_ABSENT allowlist: every key is still named by a scanned doc
  and really absent from git,
- the real gate run over the repository reports no problems.
"""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import docs_paths  # noqa: E402


def tracked(path: str) -> bool:
    r = subprocess.run(["git", "ls-files", "--error-unmatch", "--", path], cwd=ROOT,
                       capture_output=True)
    return r.returncode == 0


def all_tracked() -> set[str]:
    r = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    return {p.decode("utf-8", "replace") for p in r.stdout.split(b"\0") if p}


class FixedText(unittest.TestCase):
    """Checks run on made-up doc text against the real repository's tracked
    files, so existing tools are found and made-up ones are not."""

    def setUp(self):
        self.tracked = all_tracked()
        self.roots = docs_paths.repo_roots(ROOT)
        self.ignored = docs_paths.ignored(ROOT, [])

    def problems(self, **named_texts):
        """{name: text} or {name: (text, base)} -> problems; base is the doc's
        folder, used to resolve relative link targets (unset = root level)."""
        texts = {}
        for name, value in named_texts.items():
            if isinstance(value, tuple):
                texts[name] = value
            else:
                texts[name] = (value, "")
        return docs_paths.evaluate(texts, self.tracked, self.ignored, self.roots, ROOT)

    def test_existing_path_passes(self):
        problems = self.problems(
            readme="See `tools/check.py` and `site/data/j.json`; run `node tools/verify_site.mjs`.",
        )
        self.assertEqual(problems, [], problems)

    def test_missing_path_is_flagged(self):
        problems = self.problems(
            readme="The old `tools/forgotten_tool.py` handled this; see `docs/absent-page.md`.",
        )
        messages = [p for p in problems if p.startswith("MISSING PATH")]
        self.assertTrue(any("tools/forgotten_tool.py" in p for p in messages), problems)
        self.assertTrue(any("docs/absent-page.md" in p for p in messages), problems)

    def test_missing_tool_is_flagged(self):
        problems = self.problems(
            readme="Run `python3 tools/never_written_tool.py --write`.",
        )
        self.assertTrue(any("MISSING TOOL  tools/never_written_tool.py" in p
                            for p in problems), problems)

    def test_undeclared_flag_is_flagged(self):
        problems = self.problems(
            readme="Run `python3 tools/check.py --no-such-flag`.",
        )
        self.assertTrue(any("UNDECLARED FLAG" in p and "--no-such-flag" in p for p in problems),
                        problems)

    def test_declared_flag_passes(self):
        problems = self.problems(
            readme="Run `python3 tools/check.py --write` and `node tools/verify_site.mjs --out REPORT.md`.",
        )
        self.assertEqual(problems, [], problems)

    def test_placeholders_are_skipped(self):
        text = ("`tools/<piece>.py` writes `EXPORT_DIR/out.json`; the MIME type is "
                "`image/png` and the stamp is `America/New_York`; run "
                "`python3 tools/ci_local.py --only <suite>`.")
        problems = self.problems(readme=text)
        self.assertEqual(problems, [], problems)

    def test_flag_value_placeholders_are_not_flags(self):
        problems = self.problems(
            readme="`python3 tools/facsimile_post.py page diary1 --date 2026-11-30 [--db EXPORT] [--out DIR]`.",
        )
        self.assertEqual(problems, [], problems)

    def test_relative_link_targets_resolve_from_the_doc_folder(self):
        # docs/notes-workflow.md (base docs/) links to schemas/notes-v1.schema.json,
        # i.e. docs/schemas/notes-v1.schema.json, which is tracked.
        problems = self.problems(
            notes=("The [JSON Schema](schemas/notes-v1.schema.json) describes a revision.", "docs"),
        )
        self.assertEqual(problems, [], problems)

    def test_above_root_link_targets_stay_excluded(self):
        # ../-links leave the repository and are not repository paths.
        problems = self.problems(
            notes=("See ../other-repo/README.md.", "docs"),
        )
        self.assertEqual(problems, [], problems)


class ReviewFindings(unittest.TestCase):
    def test_equals_delimited_flag_is_split(self):
        texts = {"d": ("Run `python3 tools/check.py --only=docs-paths`.", "")}
        problems = docs_paths.evaluate(texts, all_tracked(), set(), docs_paths.repo_roots(ROOT), ROOT)
        self.assertEqual(problems, [], problems)

    def test_backup_file_does_not_satisfy_a_full_filename(self):
        tracked_files = {"docs/guide.md.bak"}
        self.assertFalse(docs_paths.present(ROOT, "docs/guide.md", tracked_files, set()))
        self.assertTrue(docs_paths.present(ROOT, "docs/guide", {"docs/guide.md"}, set()))

    def test_changed_selection_includes_documented_targets(self):
        import check as chk
        target = "schemas/witness-record.schema.json"
        self.assertTrue(docs_paths.touches_documented_path(ROOT, [target]))
        self.assertFalse(docs_paths.touches_documented_path(ROOT, ["nothing/documented/here.bin"]))
        names = [c.name for c in chk.select_changed_checks([target], list(chk.CHECKS), ROOT)]
        self.assertIn("docs-paths", names)


class SecondReviewFindings(unittest.TestCase):
    def test_chained_commands_do_not_share_flags(self):
        text = ("`python3 tools/check.py && python3 tools/ci_local.py --python /usr/bin/python3`\n"
                "python3 tools/check.py --write ; python3 tools/ci_local.py --python x | cat\n")
        flags = {}
        for runner, tool, fl in docs_paths.documented_commands(text):
            flags.setdefault((runner, tool), set()).update(fl)
        self.assertNotIn("--python", flags[("python3", "tools/check.py")])
        self.assertIn("--python", flags[("python3", "tools/ci_local.py")])
        self.assertIn("--write", flags[("python3", "tools/check.py")])

    def test_removed_root_is_still_recognised(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            def g(*a):
                subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=d, check=True,
                               capture_output=True)
            g("init", "-q")
            (Path(d) / "schemas").mkdir()
            (Path(d) / "schemas" / "x.json").write_text("{}")
            g("add", "."); g("commit", "-q", "-m", "x")
            g("rm", "-q", "schemas/x.json")
            self.assertIn("schemas", docs_paths.repo_roots(Path(d)))


class DocumentedAbsent(unittest.TestCase):
    """The allowlist: every key is still named by a scanned doc and really
    absent from git, so the list cannot hide a file that came back."""

    def test_allowlist_keys_are_named_and_absent(self):
        named: set[str] = set()
        for text, _base in docs_paths.read_texts(ROOT).values():
            named |= docs_paths.candidates(text, docs_paths.repo_roots(ROOT), "")
        for path, reason in docs_paths.DOCUMENTED_ABSENT.items():
            with self.subTest(path=path):
                self.assertIn(path, named, f"{path} is allowlisted but no scanned doc names it")
                self.assertTrue(reason, f"{path} has no reason")
                self.assertFalse(tracked(path),
                                 f"{path} is in the repository now: drop it from DOCUMENTED_ABSENT")


class RealRepo(unittest.TestCase):
    """The actual gate run over the repository."""

    def test_check_reports_no_problems(self):
        self.assertEqual(docs_paths.check(ROOT), [])

    def test_check_prints_a_count(self):
        _, all_paths, commands = docs_paths.scan(ROOT)
        self.assertGreater(len(all_paths) + len(commands), 100)


if __name__ == "__main__":
    unittest.main()
