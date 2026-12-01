"""README.md stays true: its repository paths exist and its state counts match their commands (#426).

Two checks, so a stale README fails the gate instead of drifting:

1. Paths. Every repository path the README names, in backticks or as a link target, exists in
   this checkout (or, for the site's own request paths such as `data/j.json`, under `site/`),
   and so does every entry of the Layout block (indented entries are read under
   the folder above them). A Layout entry that ends in a number is a folder whose file count is
   that number. Not repository paths, and so not checked: absolute and home paths, URLs, other
   repositories (`4444J99/...`), placeholders (`<piece>`, `COLLECTION/...`, `EXPORT_DIR`), and
   bare file names without a folder, except code files (`*.py`, `*.mjs`), which must exist
   somewhere in the repository. A path the README names on purpose although it is not here (a
   historical script that was never recovered, a file not generated yet, a path inside the
   public build) is listed in DOCUMENTED_ABSENT with the reason; each such path must really be
   absent from git, so the list cannot hide a file that came back.

2. Counts. Each row of the count table in the "Current state" section names a command and how
   its output prints the count. The command is run from the repository root (only
   `python3 tools/...` commands, run with this interpreter) and the printed value must equal
   the README's value. JSON output is read by key; any other output by the label the number
   follows.
"""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"

# path -> why the README names it although it is not in this repository
DOCUMENTED_ABSENT = {
    # "Not in this repository yet" / "Historical recovery inventory": never recovered
    "app_build/": "first build sessions' folder, not recovered",
    "app_build/assemble.py": "not recovered",
    "app_build/build.py": "not recovered",
    "app_build/ingest_version.py": "not recovered",
    "review_build/": "first build sessions' folder, not recovered",
    "review_build/apply_reviews.py": "not recovered",
    "review_build/assemble.py": "not recovered",
    "review_build/build_data.py": "not recovered",
    "archive/": "where recovered copies would go",
    "archive/data/journal.json": "not recovered",
    "font/": "where recovered font sources would go",
    "review/index.html": "the older studio page, superseded by studio/index.html",
    "apply_reviews.py": "named in the search record; not recovered",
    "assemble.py": "named in the search record; not recovered",
    "build_data.py": "named in the search record; not recovered",
    "ingest_version.py": "named in the search record; not recovered",
    "ingest_fillin.py": "named in the search record; rebuilt as tools/fillin_font.py",
    # generated, and not generated in this repository yet
    "source/witness_links.json": "written by tools/match_witnesses.py; not generated yet",
    "source/chronology.json": "written by tools/build_chronology.py; not generated yet",
    "archive-bundle/": "git-ignored output of tools/archive_bundle.py build",
    "site/CNAME": "added once a domain is chosen",
    ".venv/bin/python": "created by tools/bootstrap_env.py; untracked",
    # paths inside the public build (4444J99/versforms), or in another repository
    "data/cite.json": "written into the public build by tools/cite.py",
    "links/": "written into the public build by tools/short_links.py",
    "img/photos/diary/": "a folder of 4444J99/etceter4",
}

CODE = re.compile(r"\.(py|mjs|cjs|js)$")
FILEISH = re.compile(r"\.(py|mjs|cjs|js|json|md|html|txt|sha256|pdf|csv|ya?ml|png|jpe?g|webp|woff2)$")


def is_placeholder(token: str) -> bool:
    first = token.split("/")[0]
    return any(c in token for c in "<>*{}…") or bool(re.fullmatch(r"[A-Z][A-Z0-9_]*", first))


def candidates(text: str) -> set[str]:
    """Repository-path candidates from backtick spans and link targets."""
    tokens = set()
    for m in re.finditer(r"`([^`\n]+)`", text):
        tokens.update(m.group(1).split())
    for m in re.finditer(r"\]\(([^)\s]+)\)", text):
        tokens.add(m.group(1))
    out = set()
    for t in tokens:
        t = t.strip("(),;:'\"").split("#")[0]
        if not t or t.startswith(("/", "~", "-", "http:", "https:", "file:", "../", "4444J99/")):
            continue
        if is_placeholder(t):
            continue
        if "/" in t or FILEISH.search(t) and not t.startswith("."):
            out.add(t)
    return out


def layout_entries(text: str) -> list[tuple[str, int | None]]:
    """(path, expected file count or None) for every entry of the Layout code block."""
    m = re.search(r"^## Layout\n+```\n(.*?)\n```", text, re.S | re.M)
    if not m:
        return []
    out, parent = [], ""
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        indented = line.startswith(" ")
        first = line.split()[0]
        if not ("/" in first or FILEISH.search(first)):
            continue  # a continuation line
        path = (parent + first) if indented else first
        if not indented:
            parent = first if first.endswith("/") else ""
        count = re.search(r"\s(\d+)\s*$", line)
        out.append((path, int(count.group(1)) if count else None))
    return out


def tracked(path: str) -> bool:
    r = subprocess.run(["git", "ls-files", "--", path], cwd=ROOT, capture_output=True, text=True)
    return r.returncode == 0 and bool(r.stdout.strip())


class ReadmePaths(unittest.TestCase):
    def setUp(self):
        self.text = README.read_text(encoding="utf-8")

    def check_path(self, p: str):
        if p in DOCUMENTED_ABSENT:
            return
        if "/" not in p:
            if CODE.search(p):
                found = [q for q in ROOT.rglob(p) if ".venv" not in q.parts and "node_modules" not in q.parts]
                self.assertTrue(found, f"README names {p}, which is nowhere in the repository")
            else:
                return  # a bare file name: inside a package, the bundle or the intake, not a repository path
            return
        # the README also gives the site's own request paths (data/j.json), relative to site/
        self.assertTrue((ROOT / p).exists() or (ROOT / "site" / p).exists(), f"README names {p}, which does not exist")

    def test_backtick_and_link_paths_exist(self):
        found = candidates(self.text)
        self.assertGreater(len(found), 50)
        for p in sorted(found):
            with self.subTest(path=p):
                self.check_path(p)

    def test_layout_entries_exist_and_counts_hold(self):
        entries = layout_entries(self.text)
        self.assertGreater(len(entries), 20, "the Layout block was not found or not read")
        for p, n in entries:
            with self.subTest(path=p):
                self.check_path(p)
                if n is not None and p not in DOCUMENTED_ABSENT:
                    files = [q for q in (ROOT / p).iterdir() if q.is_file() and not q.name.startswith(".")]
                    self.assertEqual(len(files), n, f"Layout says {p} holds {n} files")

    def test_documented_absent_paths_are_absent(self):
        r = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=ROOT, capture_output=True)
        if r.returncode != 0:
            self.skipTest("not a git checkout")
        named = candidates(self.text) | {p for p, _ in layout_entries(self.text)}
        for p in DOCUMENTED_ABSENT:
            with self.subTest(path=p):
                self.assertIn(p, named, f"{p} is listed here but the README no longer names it")
                self.assertFalse(tracked(p), f"{p} is in the repository now: drop it from DOCUMENTED_ABSENT")


def state_rows(text: str) -> list[tuple[str, int, str, str]]:
    """(what, value, command, label) from the count table of the Current state section."""
    m = re.search(r"^## Current state.*?(?=^## )", text, re.S | re.M)
    if not m:
        return []
    rows = []
    for line in m.group(0).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4 or not re.fullmatch(r"[\d,]+", cells[1]):
            continue
        cmd, label = (re.fullmatch(r"`([^`]+)`", c) for c in cells[2:])
        if not cmd or not label:
            raise AssertionError(f"count row without a backticked command and label: {line}")
        rows.append((cells[0], int(cells[1].replace(",", "")), cmd.group(1), label.group(1)))
    return rows


def read_count(output: str, label: str) -> int:
    try:
        data = json.loads(output)
    except ValueError:
        data = None
    if isinstance(data, dict):
        if label not in data:
            raise AssertionError(f"the command's JSON has no key {label!r}")
        return int(data[label])
    m = re.search(re.escape(label) + r"\s*(\d[\d,]*)", output)
    if not m:
        raise AssertionError(f"no number after {label!r} in the command's output")
    return int(m.group(1).replace(",", ""))


class ReadmeCounts(unittest.TestCase):
    def test_state_counts_match_their_commands(self):
        rows = state_rows(README.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(rows), 5, "the Current state count table was not found")
        self.assertTrue({"pages", "pieces", "versions", "lines"} <= {r[3] for r in rows})
        runs: dict[str, subprocess.CompletedProcess] = {}
        for what, value, cmd, label in rows:
            with self.subTest(count=what):
                argv = cmd.split()
                self.assertEqual(argv[0], "python3", f"only python3 commands are run: {cmd}")
                self.assertTrue(argv[1].startswith("tools/") and (ROOT / argv[1]).is_file(), cmd)
                if cmd not in runs:
                    runs[cmd] = subprocess.run([sys.executable, *argv[1:]], cwd=ROOT, capture_output=True,
                                               text=True, timeout=600)
                r = runs[cmd]
                if r.returncode != 0 and ("ModuleNotFoundError" in r.stderr or "ImportError" in r.stderr):
                    self.skipTest(f"{cmd}: a required module is missing ({r.stderr.strip().splitlines()[-1]})")
                self.assertEqual(r.returncode, 0, f"{cmd} failed: {r.stderr[-500:]}")
                self.assertEqual(read_count(r.stdout, label), value,
                                 f"README says {value} {what}; `{cmd}` prints otherwise")


class Parsers(unittest.TestCase):
    """The readers above, on fixed text, so a broken parser cannot pass by finding nothing."""

    def test_layout_reads_indented_entries_under_their_folder(self):
        text = "## Layout\n\n```\nsite/   x\n  img/p/   scans   123\n          continued text\nREADME.md  y\n```\n"
        self.assertEqual(layout_entries(text), [("site/", None), ("site/img/p/", 123), ("README.md", None)])

    def test_candidates_skip_non_repository_paths(self):
        text = ("`tools/check.py --write` [d](docs/plan.md#x) `/srv/a/` `~/x/y` `4444J99/versforms` "
                "`share/<vf>.png` `COLLECTION/DOCID.json` `index.html` `ci_local.py` [w](https://e.org/a)")
        self.assertEqual(candidates(text), {"tools/check.py", "docs/plan.md", "index.html", "ci_local.py"})

    def test_count_rows_and_labels(self):
        text = ("## Current state\n\n| Count | Value | Command | Printed as |\n|---|---:|---|---|\n"
                "| pages | 1,234 | `python3 tools/x.py` | `pages` |\n\n## Next\n")
        self.assertEqual(state_rows(text), [("pages", 1234, "python3 tools/x.py", "pages")])
        self.assertEqual(read_count('{"pages": 7}', "pages"), 7)
        self.assertEqual(read_count("Posted (3)\n", "Posted ("), 3)
        self.assertEqual(read_count("editions: 1 (p001); facsimile pages: 89", "facsimile pages:"), 89)
        with self.assertRaises(AssertionError):
            read_count("nothing", "editions:")


if __name__ == "__main__":
    unittest.main()
