"""tools/sync_generated.py: regenerate generated files after a merge or rebase (issue #519).

The end-to-end tests build a scratch git repository (copies of the tools it needs, a tiny site/ and
studio/, a chat README, a tools index and a changelog), merge two branches that each add a chat row, a
tool header and a manifest shard, and run the script. The real tree is never touched.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
import sync_generated  # noqa: E402

COPIED = ("check.py", "docs_paths.py", "silent_launch_lint.py", "tools_index.py", "changelog.py", "sync_generated.py")
README = (
    "# Chat log\n\nConventions\n- One file per chat.\n\n## Chats\n\n| Date | Chat | Status |\n|---|---|---|\n"
    "| 2026-12-01 | [Base record](2026-12-01-base.md) | The base. |\n"
)
NOTES = "".join(f"line {n}\n" for n in range(1, 13))


def row(date, slug, note="a record"):
    return f"| {date} | [{slug}]({date}-{slug}.md) | {note} |"


def tool_source(name):
    return f'#!/usr/bin/env python3\n"""Tool {name} (issue #1).\n\n    python3 tools/{name}.py\n"""\n'


class Scratch:
    def __init__(self, path):
        self.path = Path(path)

    def git(self, *args, check=False):
        p = subprocess.run(["git", "-C", str(self.path), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                            "-c", "commit.gpgsign=false", "-c", "core.excludesFile=" + os.devnull, *args],
                           capture_output=True, text=True)
        if check and p.returncode:
            raise AssertionError(p.stderr + p.stdout)
        return p

    def write(self, rel, text):
        target = self.path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def read(self, rel):
        return (self.path / rel).read_text()

    def tool(self, script, *args):
        return subprocess.run([sys.executable, str(self.path / "tools" / script), *args], cwd=str(self.path),
                              capture_output=True, text=True)

    def regenerate(self):
        """What a worker on one branch does before committing: index, changelog-free manifest."""
        self.assertOk(self.tool("tools_index.py", "--write"))
        self.assertOk(self.tool("check.py", "--write"))

    @staticmethod
    def assertOk(p):
        if p.returncode:
            raise AssertionError(p.stdout + p.stderr)

    def commit(self, msg):
        self.git("add", "-A", check=True)
        self.git("commit", "-q", "-m", msg, check=True)
        return self.git("rev-parse", "HEAD", check=True).stdout.strip()

    def head(self):
        return self.git("rev-parse", "HEAD", check=True).stdout.strip()


class SyncTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Scratch(self._tmp.name)
        r = self.repo
        subprocess.run(["git", "init", "-q", "-b", "main", self._tmp.name], check=True)
        (r.path / "tools").mkdir()
        for name in COPIED:
            shutil.copy2(TOOLS / name, r.path / "tools" / name)
        r.write("site/index.html", "<html>site</html>")
        r.write("site/data/j.json", '{"pages": [], "atlas": []}')
        r.write("site/data/notes.json", NOTES)
        r.write("site/data/pools.json", "{}")
        r.write("studio/index.html", "<html>studio</html>")
        r.write("studio/data/review.json", '{"pages": []}')
        r.write("docs/chats/README.md", README)
        r.write("docs/chats/2026-12-01-base.md", "the base chat record\n")
        r.write("CHANGELOG.md", "# Changelog\n\n## v2026.11.05 — merged piece v4\n\n- hand written.\n")
        r.regenerate()
        self.base = r.commit("site: base")
        self.assertEqual(r.tool("check.py").returncode, 0)

    def branch(self, name, notes_line=None, notes_at=0, chat=None, tool=None, start=None):
        """A branch off the base that adds a chat row, a tool header and a manifest shard."""
        r = self.repo
        r.git("checkout", "-q", "-B", name, start or self.base, check=True)
        if notes_line:
            lines = NOTES.splitlines(keepends=True)
            lines[notes_at] = notes_line + "\n"
            r.write("site/data/notes.json", "".join(lines))
        if chat:
            r.write("docs/chats/README.md", r.read("docs/chats/README.md") + chat + "\n")
            m = re.search(r"\]\(([^)]+\.md)\)", chat)
            if m:
                r.write("docs/chats/" + m.group(1), "chat record\n")
        if tool:
            r.write(f"tools/{tool}.py", tool_source(tool))
        r.regenerate()
        return r.commit(f"branch {name}")

    def merge_conflicting(self):
        """Branch a and b both change the generated files; return the merge result."""
        self.branch("a", notes_line="line one by a", notes_at=0, chat=row("2026-12-02", "alpha"), tool="alpha")
        self.branch("b", notes_line="line twelve by b", notes_at=11, chat=row("2026-12-03", "beta"), tool="beta")
        self.repo.git("checkout", "-q", "a", check=True)
        return self.repo.git("merge", "--no-commit", "--no-ff", "b")

    def sync(self, *args):
        return self.repo.tool("sync_generated.py", "--changelog-base", self.base, *args)


class EndToEndTest(SyncTestCase):
    def test_two_branches_merge_with_conflicts_and_one_command_cleans_it(self):
        merged = self.merge_conflicting()
        self.assertNotEqual(merged.returncode, 0, "the scratch merge must conflict")
        unmerged = {ln.split("\t", 1)[1] for ln in self.repo.git("ls-files", "-u").stdout.splitlines()}
        self.assertIn("docs/chats/README.md", unmerged)
        self.assertIn("docs/tools.md", unmerged)
        self.assertIn("manifest/site/data/notes.json.sha256", unmerged)
        # the check refuses the conflicted record before the script runs
        self.assertNotEqual(self.repo.tool("check.py").returncode, 0)
        head = self.repo.head()

        p = self.sync()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.repo.head(), head, "the script never commits")
        self.assertEqual(self.repo.git("ls-files", "-u").stdout, "", "regenerated paths are marked resolved")
        for rel in ("docs/chats/README.md", "docs/tools.md", "CHANGELOG.md",
                    "manifest/site/data/notes.json.sha256"):
            self.assertEqual(sync_generated.markers(self.repo.read(rel)), [], rel)
        readme = self.repo.read("docs/chats/README.md")
        self.assertIn("alpha", readme)
        self.assertIn("beta", readme)
        self.assertIn("base", readme)
        rows = [ln for ln in readme.splitlines() if ln.startswith("| 2026")]
        self.assertEqual([ln.split(" | ")[0] for ln in rows], ["| 2026-12-03", "| 2026-12-02", "| 2026-12-01"])
        tools_md = self.repo.read("docs/tools.md")
        self.assertIn("`alpha.py`", tools_md)
        self.assertIn("`beta.py`", tools_md)
        notes = self.repo.read("site/data/notes.json")
        self.assertTrue(notes.startswith("line one by a\n") and "line twelve by b\n" in notes)
        self.assertEqual(self.repo.tool("check.py").returncode, 0)
        self.assertEqual(self.repo.tool("tools_index.py", "--check").returncode, 0)

    def test_second_run_changes_nothing(self):
        self.merge_conflicting()
        self.assertEqual(self.sync().returncode, 0)
        snapshot = {p: p.read_bytes() for p in self.repo.path.rglob("*") if p.is_file() and ".git" not in p.parts}
        self.assertEqual(self.sync().returncode, 0)
        self.assertEqual(snapshot, {p: p.read_bytes() for p in self.repo.path.rglob("*")
                                    if p.is_file() and ".git" not in p.parts})

    def test_conflict_in_content_is_reported_with_file_and_line_and_nothing_is_written(self):
        self.branch("a", notes_line="line three by a", notes_at=2, chat=row("2026-12-02", "alpha"))
        self.branch("b", notes_line="line three by b", notes_at=2, chat=row("2026-12-03", "beta"))
        self.repo.git("checkout", "-q", "a", check=True)
        self.assertNotEqual(self.repo.git("merge", "--no-commit", "--no-ff", "b").returncode, 0)
        before = {rel: self.repo.read(rel) for rel in
                  ("site/data/notes.json", "docs/chats/README.md", "manifest/site/data/notes.json.sha256")}
        p = self.sync()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("site/data/notes.json:3", p.stdout)
        self.assertIn("nothing was written", p.stdout)
        self.assertEqual(before, {rel: self.repo.read(rel) for rel in before})
        self.assertIn("site/data/notes.json", self.repo.git("ls-files", "-u").stdout)

    def test_modify_delete_conflict_without_markers_is_reported_and_nothing_is_written(self):
        r = self.repo
        r.git("checkout", "-q", "-B", "a", self.base, check=True)
        r.write("site/data/notes.json", NOTES.replace("line 1\n", "line 1 by a\n"))
        r.regenerate()
        r.commit("a edits notes")
        r.git("checkout", "-q", "-B", "b", self.base, check=True)
        r.git("rm", "-q", "site/data/notes.json", check=True)
        r.regenerate()
        r.commit("b deletes notes")
        r.git("checkout", "-q", "a", check=True)
        self.assertNotEqual(r.git("merge", "--no-commit", "--no-ff", "b").returncode, 0)
        self.assertIn("site/data/notes.json", r.git("ls-files", "-u").stdout)
        self.assertEqual(sync_generated.markers(r.read("site/data/notes.json")), [])
        shard = r.read("manifest/site/data/notes.json.sha256") if (r.path / "manifest/site/data/notes.json.sha256").exists() else None
        p = self.sync()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("site/data/notes.json  unmerged in the index", p.stdout)
        self.assertIn("nothing was written", p.stdout)
        self.assertIn("site/data/notes.json", r.git("ls-files", "-u").stdout)
        self.assertEqual(shard, r.read("manifest/site/data/notes.json.sha256")
                         if (r.path / "manifest/site/data/notes.json.sha256").exists() else None)

    def test_markers_left_in_a_poem_data_file_are_not_guessed_even_when_staged(self):
        self.repo.write("site/data/j.json", '<<<<<<< ours\n{"pages": []}\n=======\n{"pages": [1]}\n>>>>>>> theirs\n')
        self.repo.git("add", "-A")
        p = self.sync()
        self.assertEqual(p.returncode, 1)
        self.assertIn("site/data/j.json:1", p.stdout)
        self.assertIn("site/data/j.json:3", p.stdout)
        self.assertIn("site/data/j.json:5", p.stdout)

    def test_retired_manifest_that_returns_in_a_rebase_is_removed(self):
        self.repo.write("MANIFEST.sha256", "0" * 64 + "  site/index.html\n")
        self.repo.git("add", "MANIFEST.sha256")
        p = self.sync()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse((self.repo.path / "MANIFEST.sha256").exists())
        self.assertNotIn("MANIFEST.sha256", self.repo.git("ls-files").stdout)

    def test_only_generated_paths_are_written(self):
        self.merge_conflicting()
        before = {p.relative_to(self.repo.path).as_posix(): p.read_bytes()
                  for p in self.repo.path.rglob("*") if p.is_file() and ".git" not in p.parts}
        self.assertEqual(self.sync().returncode, 0)
        after = {p.relative_to(self.repo.path).as_posix(): p.read_bytes()
                 for p in self.repo.path.rglob("*") if p.is_file() and ".git" not in p.parts}
        changed = {rel for rel in set(before) | set(after) if before.get(rel) != after.get(rel)}
        self.assertTrue(changed)
        for rel in changed:
            self.assertTrue(sync_generated.is_generated(rel), f"{rel} is not a generated path")
        for rel in before:
            if rel.startswith(("site/", "studio/", "source/")):
                self.assertEqual(before[rel], after[rel], rel)

    def test_no_check_flag_skips_the_final_check(self):
        p = self.sync("--no-check")
        self.assertEqual(p.returncode, 0)
        self.assertNotIn("tools/check.py:", p.stdout)

    def test_missing_tools_and_snapshot_are_skipped_not_failed(self):
        p = self.sync()
        self.assertIn("skipped  docs/asks.md: no docs/asks/ledgers.json snapshot", p.stdout)

    def test_not_a_git_checkout_exits_2(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(sync_generated.main(["--root", d]), 2)


class UnionTest(unittest.TestCase):
    def conflicted(self, ours, theirs, base=None):
        mid = "||||||| base\n" + "".join(l + "\n" for l in base) if base is not None else ""
        return (README + "<<<<<<< HEAD\n" + "".join(l + "\n" for l in ours) + mid + "=======\n"
                + "".join(l + "\n" for l in theirs) + ">>>>>>> other\n")

    def test_keeps_both_sides_drops_exact_duplicates_and_sorts_by_date_then_slug(self):
        a, b, c = row("2026-12-02", "zeta"), row("2026-12-02", "alpha"), row("2026-12-04", "late")
        text, problems, warnings = sync_generated.union_chat_rows(self.conflicted([a, b], [a, c]))
        self.assertEqual((problems, warnings), ([], []))
        rows = [ln for ln in text.splitlines() if ln.startswith("| 2026")]
        self.assertEqual(rows, [c, b, a, "| 2026-12-01 | [Base record](2026-12-01-base.md) | The base. |"])
        self.assertEqual(sync_generated.markers(text), [])

    def test_diff3_base_is_ignored(self):
        old = row("2026-12-01", "gone")
        a, b = row("2026-12-02", "a"), row("2026-12-03", "b")
        text, problems, _ = sync_generated.union_chat_rows(self.conflicted([old, a], [b], base=[old]))
        self.assertEqual(problems, [])
        self.assertIn(a, text)
        self.assertIn(b, text)

    def test_table_stays_contiguous_when_a_blank_line_split_it(self):
        split = README + "\n" + row("2026-11-30", "stray") + "\n"
        text, _, _ = sync_generated.union_chat_rows(
            split.replace("\n\n| 2026-11-30", "\n<<<<<<< HEAD\n" + row("2026-12-05", "x") + "\n=======\n| 2026-11-30", 1)
            + ">>>>>>> o\n")
        lines = text.splitlines()
        first = next(i for i, ln in enumerate(lines) if ln.startswith("| 2026"))
        last = max(i for i, ln in enumerate(lines) if ln.startswith("| 2026"))
        self.assertTrue(all(ln.startswith("| 2026") for ln in lines[first:last + 1]))

    def test_same_record_with_different_wording_is_kept_twice_with_a_warning(self):
        text, problems, warnings = sync_generated.union_chat_rows(
            self.conflicted([row("2026-12-02", "same", "ours")], [row("2026-12-02", "same", "theirs")]))
        self.assertEqual(problems, [])
        self.assertEqual(len(warnings), 1)
        self.assertEqual(text.count("[same]"), 2)

    def test_a_hunk_with_prose_is_not_guessed(self):
        text, problems, _ = sync_generated.union_chat_rows(
            README + "<<<<<<< HEAD\n- One file per chat, edited.\n=======\n- One file per chat, edited too.\n>>>>>>> o\n")
        self.assertIsNone(text)
        self.assertEqual(len(problems), 1)
        self.assertIn("more than chat-record table rows", problems[0][1])

    def test_unclosed_marker_is_a_problem(self):
        text, problems, _ = sync_generated.union_chat_rows(README + "<<<<<<< HEAD\n" + row("2026-12-02", "a") + "\n")
        self.assertIsNone(text)
        self.assertIn("without a closing", problems[0][1])

    def test_clean_text_comes_back_unchanged(self):
        self.assertEqual(sync_generated.union_chat_rows(README), (README, [], []))


class MarkerTest(unittest.TestCase):
    def test_finds_all_marker_lines_with_numbers(self):
        text = "a\n<<<<<<< HEAD\nx\n||||||| base\ny\n=======\nz\n>>>>>>> o\nb\n"
        self.assertEqual([n for n, _ in sync_generated.markers(text)], [2, 4, 6, 8])

    def test_a_lone_rule_of_equals_signs_is_not_a_marker(self):
        self.assertEqual(sync_generated.markers("Title\n=======\ntext\n"), [])

    def test_seven_marks_inside_a_line_or_indented_are_not_markers(self):
        self.assertEqual(sync_generated.markers("  <<<<<<< x\nfoo <<<<<<<\n<<<<<<<<\n"), [])

    def test_generated_paths(self):
        for rel in ("manifest/site/a.sha256", "docs/tools.md", "docs/asks.md", "CHANGELOG.md",
                    "docs/chats/README.md", "MANIFEST.sha256"):
            self.assertTrue(sync_generated.is_generated(rel), rel)
        for rel in ("site/data/j.json", "source/canonical.json", "tools/check.py", "docs/plan.md", "studio/index.html"):
            self.assertFalse(sync_generated.is_generated(rel), rel)


class AttributesTest(unittest.TestCase):
    def test_no_union_merge_under_manifest_and_each_choice_is_documented(self):
        text = (ROOT / ".gitattributes").read_text()
        lines = text.splitlines()
        union = [ln for ln in lines if "merge=union" in ln and not ln.lstrip().startswith("#")]
        for ln in union:
            self.assertFalse(ln.startswith(("manifest/", "/manifest/")), ln)
        for path in ("manifest/", "docs/chats/README.md", "docs/tools.md", "CHANGELOG.md", "docs/asks.md"):
            self.assertTrue(any(ln.startswith("#") and path in ln for ln in lines),
                            f".gitattributes does not explain the merge choice for {path}")

    def test_test_infra_has_the_after_a_merge_section(self):
        text = (ROOT / "TEST_INFRA.md").read_text()
        self.assertIn("## After a merge or rebase", text)
        self.assertIn("python3 tools/sync_generated.py", text)


if __name__ == "__main__":
    unittest.main()
