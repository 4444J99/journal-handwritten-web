import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import rollback_drill  # noqa: E402


GOOD_GUARD_SCRIPT = """import argparse
import subprocess
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--root", required=True)
ap.add_argument("--base", default="HEAD")
args = ap.parse_args()
root = Path(args.root)
untracked = subprocess.run(
    ["git", "-C", str(root), "ls-files", "--others", "--exclude-standard"],
    capture_output=True, text=True, check=True,
).stdout.splitlines()
if not any(line.startswith("_rollback_drill_build/") for line in untracked):
    print("expected built files visible to public_guard", file=sys.stderr)
    sys.exit(1)
print("public guard: OK")
"""


FAILING_GUARD_SCRIPT = """import argparse
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--root", required=True)
ap.add_argument("--base", default="HEAD")
ap.parse_args()
print("index.html:1: synthetic-rule: simulated guard failure")
sys.exit(1)
"""


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout


def _init_repo(repo: Path) -> None:
    subprocess.run(["git", "init", str(repo)], capture_output=True, text=True, check=True)
    _git(repo, "config", "user.name", "Fixture")
    _git(repo, "config", "user.email", "fixture@example.com")
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "config", "tag.gpgsign", "false")


def _commit_files(repo: Path, files: dict[str, str | None], message: str, tag: str | None = None) -> None:
    for rel, content in files.items():
        path = repo / rel
        if content is None:
            if path.exists():
                path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message)
    if tag is not None:
        _git(repo, "tag", tag)


def _worktree_count(repo: Path) -> int:
    out = _git(repo, "worktree", "list", "--porcelain")
    return sum(1 for line in out.splitlines() if line.startswith("worktree "))


def _run_main(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = rollback_drill.main(argv)
    return rc, buf.getvalue()


class RollbackDrillTests(unittest.TestCase):
    def test_two_tag_fixture_failing_and_clean_removes_worktrees(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo)
            _commit_files(
                repo,
                {
                    "release/public.json": json.dumps({"pieces": ["p001"]}),
                    "tools/build_public.py": (
                        "import sys\n"
                        "print('simulated build failure', file=sys.stderr)\n"
                        "sys.exit(1)\n"
                    ),
                    "tools/public_guard.py": GOOD_GUARD_SCRIPT,
                },
                "broken release tag",
                tag="v2026.12.01",
            )
            _commit_files(
                repo,
                {
                    "release/public.json": json.dumps({"pieces": ["p001"]}),
                    "tools/build_public.py": (
                        "import json, sys\n"
                        "from pathlib import Path\n"
                        "out = Path(sys.argv[1])\n"
                        "(out / 'data').mkdir(parents=True, exist_ok=True)\n"
                        "(out / 'index.html').write_text('<!doctype html><title>fixture</title>', encoding='utf-8')\n"
                        "(out / 'data' / 'j.json').write_text(json.dumps({'pieces': [{'id': 'p001'}]}), encoding='utf-8')\n"
                    ),
                    "tools/public_guard.py": GOOD_GUARD_SCRIPT,
                },
                "clean release tag",
                tag="v2026.12.02",
            )

            rc, out = _run_main(["--root", str(repo), "--json"])
            self.assertEqual(rc, 1)
            report = json.loads(out)
            self.assertEqual(report["total"], 2)
            self.assertEqual(report["passed"], 1)
            self.assertEqual(report["failed"], 1)
            self.assertFalse(report["ok"])

            first, second = report["tags"]
            self.assertEqual(first["tag"], "v2026.12.01")
            self.assertFalse(first["ok"])
            self.assertFalse(first["build_ok"])
            self.assertEqual(first["file_count"], 0)
            self.assertIsNone(first["digest"])

            self.assertEqual(second["tag"], "v2026.12.02")
            self.assertTrue(second["ok"])
            self.assertTrue(second["build_ok"])
            self.assertTrue(second["non_empty_ok"])
            self.assertTrue(second["guard_ok"])
            self.assertEqual(second["release_pieces"], 1)
            self.assertEqual(second["file_count"], 2)
            self.assertRegex(second["digest"], r"^[0-9a-f]{64}$")

            rc2, out2 = _run_main(["--root", str(repo), "--last", "1", "--json"])
            self.assertEqual(rc2, 0)
            report2 = json.loads(out2)
            self.assertEqual(report2["tags"][0]["digest"], second["digest"])

            rc_txt, txt = _run_main(["--root", str(repo)])
            self.assertEqual(rc_txt, 1)
            self.assertIn("v2026.12.01", txt)
            self.assertIn("FAIL", txt)
            self.assertIn("v2026.12.02", txt)
            self.assertIn("PASS", txt)
            self.assertEqual(_worktree_count(repo), 1)

    def test_relative_python_path_resolves_from_invoking_directory(self) -> None:
        import os
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo)
            _commit_files(
                repo,
                {
                    "release/public.json": json.dumps({"pieces": ["p001"]}),
                    "tools/build_public.py": (
                        "import json, sys\n"
                        "from pathlib import Path\n"
                        "out = Path(sys.argv[1])\n"
                        "(out / 'data').mkdir(parents=True, exist_ok=True)\n"
                        "(out / 'index.html').write_text('<!doctype html><title>f</title>', encoding='utf-8')\n"
                        "(out / 'data' / 'j.json').write_text(json.dumps({'pieces': [{'id': 'p001'}]}), encoding='utf-8')\n"
                    ),
                    "tools/public_guard.py": GOOD_GUARD_SCRIPT,
                },
                "release",
                tag="v2026.12.01",
            )
            bindir = Path(tmp) / "venv" / "bin"
            bindir.mkdir(parents=True)
            (bindir / "python").symlink_to(sys.executable)
            old = os.getcwd()
            os.chdir(tmp)
            try:
                rc, out = _run_main(["--root", str(repo), "--python", "venv/bin/python", "--json"])
            finally:
                os.chdir(old)
            self.assertEqual(rc, 0, out)

    def test_last_flag_and_usage_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo)
            _commit_files(
                repo,
                {
                    "release/public.json": json.dumps({"pieces": []}),
                    "tools/build_public.py": "import sys; sys.exit(1)\n",
                    "tools/public_guard.py": GOOD_GUARD_SCRIPT,
                },
                "first tag fails",
                tag="v2026.12.01",
            )
            _commit_files(
                repo,
                {
                    "release/public.json": json.dumps({"pieces": []}),
                    "tools/build_public.py": (
                        "import sys\n"
                        "from pathlib import Path\n"
                        "out = Path(sys.argv[1])\n"
                        "out.mkdir(parents=True, exist_ok=True)\n"
                        "(out / 'index.html').write_text('<!doctype html><title>fixture</title>', encoding='utf-8')\n"
                    ),
                    "tools/public_guard.py": GOOD_GUARD_SCRIPT,
                },
                "second tag passes",
                tag="v2026.12.02",
            )

            rc, out = _run_main(["--root", str(repo), "--last", "1", "--json"])
            self.assertEqual(rc, 0)
            report = json.loads(out)
            self.assertEqual([t["tag"] for t in report["tags"]], ["v2026.12.02"])

            rc_bad, _ = _run_main(["--root", str(repo), "--last", "0"])
            self.assertEqual(rc_bad, 64)
            self.assertEqual(_worktree_count(repo), 1)

    def test_empty_output_fails_when_release_has_pieces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo)
            _commit_files(
                repo,
                {
                    "release/public.json": json.dumps({"pieces": ["p001"]}),
                    "tools/build_public.py": (
                        "import sys\n"
                        "from pathlib import Path\n"
                        "out = Path(sys.argv[1])\n"
                        "out.mkdir(parents=True, exist_ok=True)\n"
                        "(out / 'index.html').write_text('<!doctype html><title>blank</title>', encoding='utf-8')\n"
                    ),
                    "tools/public_guard.py": GOOD_GUARD_SCRIPT,
                },
                "release declares pieces but build drops data",
                tag="v2026.12.01",
            )

            rc, out = _run_main(["--root", str(repo), "--json"])
            self.assertEqual(rc, 1)
            item = json.loads(out)["tags"][0]
            self.assertTrue(item["build_ok"])
            self.assertFalse(item["non_empty_ok"])
            self.assertFalse(item["ok"])
            self.assertEqual(_worktree_count(repo), 1)

    def test_empty_release_blank_paper_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo)
            _commit_files(
                repo,
                {
                    "release/public.json": json.dumps({"pieces": []}),
                    "tools/build_public.py": (
                        "import sys\n"
                        "from pathlib import Path\n"
                        "out = Path(sys.argv[1])\n"
                        "out.mkdir(parents=True, exist_ok=True)\n"
                        "(out / 'index.html').write_text('<!doctype html><title>blank</title>', encoding='utf-8')\n"
                    ),
                    "tools/public_guard.py": GOOD_GUARD_SCRIPT,
                },
                "empty release blank paper",
                tag="v2026.12.01",
            )

            rc, out = _run_main(["--root", str(repo), "--json"])
            self.assertEqual(rc, 0)
            item = json.loads(out)["tags"][0]
            self.assertTrue(item["ok"])
            self.assertEqual(item["release_pieces"], 0)
            self.assertEqual(item["file_count"], 1)
            self.assertEqual(_worktree_count(repo), 1)

    def test_public_guard_failure_reported_and_worktree_removed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo)
            _commit_files(
                repo,
                {
                    "release/public.json": json.dumps({"pieces": ["p001"]}),
                    "tools/build_public.py": (
                        "import json, sys\n"
                        "from pathlib import Path\n"
                        "out = Path(sys.argv[1])\n"
                        "(out / 'data').mkdir(parents=True, exist_ok=True)\n"
                        "(out / 'index.html').write_text('<!doctype html><title>fixture</title>', encoding='utf-8')\n"
                        "(out / 'data' / 'j.json').write_text(json.dumps({'pieces': [{'id': 'p001'}]}), encoding='utf-8')\n"
                    ),
                    "tools/public_guard.py": FAILING_GUARD_SCRIPT,
                },
                "guard failure tag",
                tag="v2026.12.01",
            )

            rc, out = _run_main(["--root", str(repo), "--json"])
            self.assertEqual(rc, 1)
            item = json.loads(out)["tags"][0]
            self.assertTrue(item["build_ok"])
            self.assertTrue(item["non_empty_ok"])
            self.assertFalse(item["guard_ok"])
            self.assertFalse(item["ok"])
            self.assertTrue(any("public_guard.py exited 1" in e for e in item["errors"]))
            self.assertEqual(_worktree_count(repo), 1)

    def test_tag_scripts_do_not_inherit_the_callers_other_variables(self) -> None:
        probe = "import os, sys\nif 'DRILL_SENTINEL' in os.environ: sys.exit(1)\n"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo)
            _commit_files(
                repo,
                {
                    "tools/build_public.py": probe + (
                        "from pathlib import Path\n"
                        "out = Path(sys.argv[1])\n"
                        "out.mkdir(parents=True, exist_ok=True)\n"
                        "(out / 'index.html').write_text('<!doctype html>', encoding='utf-8')\n"
                    ),
                    "tools/public_guard.py": probe,
                },
                "env tag",
                tag="v2026.12.01",
            )
            with mock.patch.dict(os.environ, {"DRILL_SENTINEL": "1"}):
                rc, out = _run_main(["--root", str(repo), "--json"])
            self.assertEqual(rc, 0, out)

    def test_missing_build_or_guard_tool(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo)
            _commit_files(
                repo,
                {"README.md": "# fixture\n"},
                "no build_public",
                tag="v2026.12.01",
            )
            _commit_files(
                repo,
                {
                    "release/public.json": json.dumps({"pieces": []}),
                    "tools/build_public.py": (
                        "import sys\n"
                        "from pathlib import Path\n"
                        "out = Path(sys.argv[1])\n"
                        "out.mkdir(parents=True, exist_ok=True)\n"
                        "(out / 'index.html').write_text('<!doctype html><title>blank</title>', encoding='utf-8')\n"
                    ),
                },
                "build_public without public_guard",
                tag="v2026.12.02",
            )

            rc, out = _run_main(["--root", str(repo), "--json"])
            self.assertEqual(rc, 1)
            first, second = json.loads(out)["tags"]
            self.assertIn("tools/build_public.py not present at tag", first["errors"])
            self.assertTrue(second["build_ok"])
            self.assertEqual(second["file_count"], 1)
            self.assertIsNotNone(second["digest"])
            self.assertIn("tools/public_guard.py not present at tag", second["errors"])
            self.assertEqual(_worktree_count(repo), 1)

    def test_non_git_root_returns_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rc, _ = _run_main(["--root", tmp])
            self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
