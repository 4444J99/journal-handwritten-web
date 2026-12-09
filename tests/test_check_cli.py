"""Tests for tools/check.py CLI flags: --timings, --only, --list and --changed (#502).

Every test uses either read-only checks on the real repository or temporary
invented fixtures (no poem text, no local paths).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import check as check_mod  # noqa: E402

EXPECTED_CHECK_NAMES = (
    "references",
    "checksums",
    "image-tiers",
    "crop-tier",
    "size-tier",
    "silent-launches",
    "size-budget",
    "third-party",
    "lint",
    "workflow-audit",
    "variorum-coordinates",
    "translations",
    "discourse",
    "witnesses",
    "corrections",
    "date-ranges",
    "uncertain-readings",
    "notebook-map",
    "posting-log",
    "cadence",
    "reader-judgements",
    "docs-links",
    "prosody",
    "pronunciation",
    "committee",
    "tools-index",
    "html",
    "asset-graph",
    "test-inventory",
    "origin-audit-allow",
    "secret-scan",
    "launch-status",
    "plan-sync",
    "intake",
    "docs-paths",
    "profile",
)


def _run_check(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(root / "tools" / "check.py"), *args],
        cwd=str(root),
        capture_output=True,
        text=True,
    )


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "git",
            "-c", "user.name=Fixture Worker",
            "-c", "user.email=fixture@example.com",
            "-c", "init.defaultBranch=main",
            "-c", "commit.gpgsign=false",
            "-c", "core.excludesFile=" + os.devnull,
            *args,
        ],
        cwd=str(root),
        capture_output=True,
        text=True,
    )


def _build_minimal_fixture(root: Path, *, with_git: bool = False) -> None:
    (root / "tools").mkdir(parents=True, exist_ok=True)
    for name in ("check.py", "silent_launch_lint.py", "lint.py"):
        shutil.copy2(TOOLS / name, root / "tools" / name)
    (root / "site" / "data").mkdir(parents=True, exist_ok=True)
    (root / "studio" / "data").mkdir(parents=True, exist_ok=True)
    (root / "site" / "index.html").write_text("<html><body>fixture-site</body></html>", encoding="utf-8")
    (root / "site" / "data" / "j.json").write_text(json.dumps({"pages": [], "atlas": []}), encoding="utf-8")
    (root / "site" / "data" / "notes.json").write_text("{}", encoding="utf-8")
    (root / "studio" / "index.html").write_text("<html><body>fixture-studio</body></html>", encoding="utf-8")
    (root / "studio" / "data" / "review.json").write_text(json.dumps({"pages": []}), encoding="utf-8")
    r = _run_check(root, "--write")
    assert r.returncode == 0, r.stdout + r.stderr
    if with_git:
        (root / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
        assert _git(root, "init", "-q").returncode == 0
        assert _git(root, "add", "-A").returncode == 0
        assert _git(root, "commit", "-qm", "base").returncode == 0


def _sample_for_pattern(pattern: str) -> str:
    if pattern == "*":
        return "fixture-any.txt"
    if pattern.endswith("/"):
        return pattern + "fixture-sample.txt"
    if pattern.startswith("*."):
        return "tools/fixture-sample" + pattern[1:]
    return pattern


class CheckDefaultAndSelectionTest(unittest.TestCase):
    def test_real_repo_default_matches_only_all_byte_for_byte(self):
        listed = _run_check(ROOT, "--list")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        names = [line.split()[0] for line in listed.stdout.splitlines() if line.strip()]
        self.assertEqual(tuple(names), EXPECTED_CHECK_NAMES)
        self.assertEqual(len(names), len(set(names)))

        default = _run_check(ROOT)
        self.assertEqual(default.returncode, 0, default.stdout + default.stderr)
        self.assertTrue(default.stdout.endswith("OK\n"))

        only_all = _run_check(ROOT, "--only", ",".join(names))
        self.assertEqual(only_all.returncode, 0, only_all.stdout + only_all.stderr)
        self.assertEqual(default.stdout, only_all.stdout)

    def test_fixture_default_matches_only_all_clean_and_failing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_minimal_fixture(root)
            all_arg = ",".join(EXPECTED_CHECK_NAMES)

            clean_default = _run_check(root)
            clean_all = _run_check(root, "--only", all_arg)
            self.assertEqual(clean_default.returncode, 0)
            self.assertEqual(clean_default.stdout, clean_all.stdout)

            (root / "site" / "data" / "notes.json").write_text('{"edited": 1}', encoding="utf-8")
            fail_default = _run_check(root)
            fail_all = _run_check(root, "--only", all_arg)
            self.assertEqual(fail_default.returncode, 1)
            self.assertEqual(fail_all.returncode, 1)
            self.assertEqual(fail_default.stdout, fail_all.stdout)

    def test_list_does_not_run_checks_even_when_broken(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_minimal_fixture(root)
            (root / "site" / "data" / "notes.json").write_text('{"broken": true}', encoding="utf-8")
            r = _run_check(root, "--list")
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
            self.assertEqual(len(lines), len(EXPECTED_CHECK_NAMES))
            for name, line in zip(EXPECTED_CHECK_NAMES, lines):
                self.assertTrue(line.startswith(name), line)
                self.assertIn(", ", line) if len(check_mod.CHECKS_BY_NAME[name].inputs) > 1 else None

    def test_only_selection_and_canonical_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_minimal_fixture(root)
            (root / "site" / "data" / "notes.json").write_text('{"edited": true}', encoding="utf-8")

            r_refs = _run_check(root, "--only", "references")
            self.assertEqual(r_refs.returncode, 0, r_refs.stdout)
            self.assertIn("references: ", r_refs.stdout)
            self.assertNotIn("checksums:", r_refs.stdout)

            r_csum = _run_check(root, "--only", "checksums")
            self.assertEqual(r_csum.returncode, 1, r_csum.stdout)
            self.assertIn("CHANGED  site/data/notes.json", r_csum.stdout)
            self.assertNotIn("references:", r_csum.stdout)

            r_comma = _run_check(root, "--only", "checksums,references")
            r_repeat = _run_check(root, "--only", "checksums", "--only", "references")
            self.assertEqual(r_comma.returncode, 1)
            self.assertEqual(r_comma.stdout, r_repeat.stdout)
            self.assertLess(r_comma.stdout.index("references:"), r_comma.stdout.index("checksums:"))

    def test_invalid_cli_arguments_exit_2(self):
        cases = [
            ("--only", "not-a-check"),
            ("--only", ""),
            ("--only", "checksums,"),
            ("--base", "main"),
            ("--write", "--timings"),
            ("--write", "--only", "checksums"),
            ("--write", "--changed"),
            ("--write", "--list"),
            ("--list", "--timings"),
            ("--list", "--only", "checksums"),
            ("--list", "--changed"),
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                r = _run_check(ROOT, *argv)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertTrue(r.stderr.strip())


class CheckTimingsTest(unittest.TestCase):
    def test_real_repo_timings_sorted_slowest_first(self):
        r = _run_check(ROOT, "--timings")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("timings (slowest first):\n", r.stdout)
        self.assertTrue(r.stdout.endswith("OK\n"))
        after = r.stdout.split("timings (slowest first):\n", 1)[1]
        rows = re.findall(r"^\s+(\d+\.\d{3})s\s+(\S+)$", after, re.M)
        self.assertEqual(len(rows), len(EXPECTED_CHECK_NAMES))
        times = [float(t) for t, _ in rows]
        self.assertEqual(times, sorted(times, reverse=True))
        self.assertEqual({n for _, n in rows}, set(EXPECTED_CHECK_NAMES))
        self.assertRegex(after, rf"total:\s+\d+\.\d{{3}}s \({len(EXPECTED_CHECK_NAMES)} check\(s\)\)")

    def test_only_with_timings_lists_only_selected_checks(self):
        r = _run_check(ROOT, "--only", "checksums,references", "--timings")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        after = r.stdout.split("timings (slowest first):\n", 1)[1]
        rows = re.findall(r"^\s+(\d+\.\d{3})s\s+(\S+)$", after, re.M)
        self.assertEqual({n for _, n in rows}, {"references", "checksums"})
        self.assertIn("total:", after)
        self.assertIn("(2 check(s))", after)


class CheckChangedGitFixtureTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        _build_minimal_fixture(self.root, with_git=True)
        self.assertEqual(_git(self.root, "checkout", "-qb", "feat").returncode, 0)

    def tearDown(self):
        self._tmp.cleanup()

    def test_no_changes_runs_zero_checks(self):
        r = _run_check(self.root, "--changed")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("0 check(s) selected", r.stdout)
        self.assertTrue(r.stdout.endswith("OK\n"))

    def test_unrelated_file_runs_only_the_repository_wide_checks(self):
        (self.root / "NOTES.txt").write_text("unrelated fixture note\n", encoding="utf-8")
        _git(self.root, "add", "NOTES.txt")
        _git(self.root, "commit", "-qm", "unrelated")
        r = _run_check(self.root, "--changed")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # size-budget (#643) and secret-scan (#756) read every tracked file, so any change selects them and nothing else
        self.assertIn("running 2 of", r.stdout)
        self.assertIn("size-budget, secret-scan", r.stdout)

    def test_committed_breakages_trigger_matching_checks_only(self):
        # Broken crop manifest committed on feat; also plant an unrelated broken cadence file
        # NOT committed until later or check that crop-tier runs and cadence does not.
        (self.root / "images-crops.json").write_text("{not valid json", encoding="utf-8")
        _git(self.root, "add", "images-crops.json")
        _git(self.root, "commit", "-qm", "break crops")

        r = _run_check(self.root, "--changed")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("crop tier: 1 problem(s)", r.stdout)
        self.assertIn("CROPS   CROPS-MANIFEST unreadable", r.stdout)
        self.assertNotIn("checksums:", r.stdout)
        self.assertNotIn("cadence:", r.stdout)

    def test_distinct_input_types_caught_by_changed(self):
        # 1. image-tiers
        (self.root / "images-manifest.json").write_text("{bad", encoding="utf-8")
        _git(self.root, "add", "images-manifest.json")
        _git(self.root, "commit", "-qm", "bad images-manifest")
        r1 = _run_check(self.root, "--changed")
        self.assertEqual(r1.returncode, 1, r1.stdout)
        self.assertIn("image tiers: 1 problem(s)", r1.stdout)
        _git(self.root, "reset", "--hard", "-q", "main")

        # 2. size-tier
        (self.root / "images-sizes.json").write_text("{bad", encoding="utf-8")
        _git(self.root, "add", "images-sizes.json")
        _git(self.root, "commit", "-qm", "bad images-sizes")
        r2 = _run_check(self.root, "--changed")
        self.assertEqual(r2.returncode, 1, r2.stdout)
        self.assertIn("size tier: 1 problem(s)", r2.stdout)
        _git(self.root, "reset", "--hard", "-q", "main")

        # 3. silent-launches (*.js)
        (self.root / "tools" / "probe.js").write_text("chromium.launch();\n", encoding="utf-8")
        _git(self.root, "add", "tools/probe.js")
        _git(self.root, "commit", "-qm", "bare launch")
        r3 = _run_check(self.root, "--changed")
        self.assertEqual(r3.returncode, 1, r3.stdout)
        self.assertIn("BARE LAUNCH  tools/probe.js:1", r3.stdout)
        _git(self.root, "reset", "--hard", "-q", "main")

        # 4. cadence (release/facsimile/cadence.json)
        (self.root / "release" / "facsimile").mkdir(parents=True, exist_ok=True)
        (self.root / "release" / "facsimile" / "cadence.json").write_text("{bad", encoding="utf-8")
        shutil.copy2(TOOLS / "facsimile_batch.py", self.root / "tools" / "facsimile_batch.py")
        shutil.copy2(TOOLS / "facsimile_gate.py", self.root / "tools" / "facsimile_gate.py")
        shutil.copy2(TOOLS / "posting_log.py", self.root / "tools" / "posting_log.py")
        shutil.copy2(TOOLS / "release_list.py", self.root / "tools" / "release_list.py")
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "bad cadence")
        r4 = _run_check(self.root, "--changed")
        self.assertEqual(r4.returncode, 1, r4.stdout)
        self.assertIn("cadence: 1 problem(s)", r4.stdout)

    def test_unstaged_and_untracked_changes_are_caught(self):
        (self.root / "site" / "data" / "notes.json").write_text('{"unstaged": true}', encoding="utf-8")
        (self.root / "site" / "untracked.txt").write_text("new file\n", encoding="utf-8")
        r = _run_check(self.root, "--changed")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("CHANGED  site/data/notes.json", r.stdout)
        self.assertIn("NEW      site/untracked.txt", r.stdout)

    def test_merge_conflict_markers_caught_under_changed(self):
        (self.root / "docs").mkdir(exist_ok=True)
        (self.root / "docs" / "plan.md").write_text("<<<<<<< HEAD\n", encoding="utf-8")
        r = _run_check(self.root, "--changed")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("CONFLICT docs/plan.md:1", r.stdout)

    def test_editing_check_py_runs_all_checks(self):
        p = self.root / "tools" / "check.py"
        p.write_text(p.read_text(encoding="utf-8") + "\n# fixture touch\n", encoding="utf-8")
        r = _run_check(self.root, "--changed")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"running {len(EXPECTED_CHECK_NAMES)} of {len(EXPECTED_CHECK_NAMES)} check(s)", r.stdout)

    def test_explicit_base_and_invalid_base(self):
        (self.root / "site" / "data" / "notes.json").write_text('{"v": 2}', encoding="utf-8")
        _run_check(self.root, "--write")
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "update notes")

        r = _run_check(self.root, "--changed", "--base", "main")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("references", r.stdout)
        self.assertIn("checksums", r.stdout)

        bad = _run_check(self.root, "--changed", "--base", "no-such-ref-xyz")
        self.assertEqual(bad.returncode, 2, bad.stdout + bad.stderr)
        self.assertTrue(bad.stderr.strip())

    def test_no_merge_base_runs_all_checks(self):
        # a clone with neither origin/main nor main (single-branch/shallow): committed changes must not be skipped
        (self.root / "images-crops.json").write_text("{not valid json", encoding="utf-8")
        _git(self.root, "add", "images-crops.json")
        _git(self.root, "commit", "-qm", "break crops")
        self.assertEqual(_git(self.root, "branch", "-m", "main", "other").returncode, 0)
        r = _run_check(self.root, "--changed")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"running all {len(EXPECTED_CHECK_NAMES)} check(s)", r.stdout)
        self.assertIn("crop tier: 1 problem(s)", r.stdout)

    def test_profile_check_depends_on_recorded_credit(self):
        chk = check_mod
        sel = chk.select_changed_checks(["studio/notes.html"], list(chk.CHECKS))
        self.assertIn("profile", [c.name for c in sel])

    def test_changed_markdown_target_selects_docs_links(self):
        chk = check_mod
        sel = chk.select_changed_checks(["assets/guide.md"], list(chk.CHECKS))
        self.assertIn("docs-links", [c.name for c in sel])

    def test_changed_combined_with_only_intersects(self):
        (self.root / "site" / "data" / "notes.json").write_text('{"edited": true}', encoding="utf-8")
        r = _run_check(self.root, "--changed", "--only", "references")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("references:", r.stdout)
        self.assertNotIn("checksums:", r.stdout)

    def test_non_git_directory_fails_safe_and_runs_all_checks(self):
        with tempfile.TemporaryDirectory() as plain_tmp:
            plain = Path(plain_tmp)
            _build_minimal_fixture(plain, with_git=False)
            r = _run_check(plain, "--changed")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn(f"running all {len(EXPECTED_CHECK_NAMES)} check(s)", r.stdout)


class CheckInputsSoundnessTest(unittest.TestCase):
    def test_every_declared_input_pattern_selects_its_check(self):
        for spec in check_mod.CHECKS:
            for pattern in spec.inputs:
                sample = _sample_for_pattern(pattern)
                selected = [c.name for c in check_mod.select_changed_checks([sample])]
                self.assertIn(spec.name, selected, f"{pattern!r} -> {sample!r} did not select {spec.name}")

    def test_real_repo_checks_only_read_declared_inputs(self):
        real_open = Path.open
        opened_by_check: dict[str, set[str]] = {}
        current_check: list[str] = [""]

        def tracked_open(self_path: Path, *args, **kwargs):
            try:
                resolved = self_path.resolve()
                if resolved.is_relative_to(ROOT) and resolved.is_file():
                    rel = resolved.relative_to(ROOT).as_posix()
                    # .venv is the environment tools/bootstrap_env.py creates; installed
                    # packages (cmudict's dictionary, for one) are not repository inputs.
                    if not rel.startswith((".git/", ".venv/", "tools/__pycache__/")):
                        opened_by_check.setdefault(current_check[0], set()).add(rel)
            except OSError:
                pass
            return real_open(self_path, *args, **kwargs)

        with mock.patch.object(Path, "open", tracked_open):
            for spec in check_mod.CHECKS:
                current_check[0] = spec.name
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    problems = spec.run(ROOT)
                self.assertEqual(problems, 0, f"{spec.name} failed during soundness check:\n{buf.getvalue()}")

        for spec in check_mod.CHECKS:
            patterns = spec.inputs + check_mod.GLOBAL_INPUTS
            opened = sorted(opened_by_check.get(spec.name, set()))
            unmatched = [
                rel for rel in opened
                if not any(check_mod.input_matches(rel, pat) for pat in patterns)
            ]
            self.assertEqual(
                unmatched,
                [],
                f"{spec.name} opened files outside its declared inputs {spec.inputs}: {unmatched}",
            )


if __name__ == "__main__":
    unittest.main()
