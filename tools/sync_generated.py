#!/usr/bin/env python3
"""Regenerate every generated file after a merge or rebase (issue #519).

    python3 tools/sync_generated.py              # after `git merge origin/main` or `git rebase`
    python3 tools/sync_generated.py --no-check   # regenerate only; skip the final tools/check.py
    python3 tools/sync_generated.py --root DIR   # another checkout (its own tools/ are used)

Workers kept losing sessions to conflicts in files nobody writes by hand. This runs, in dependency
order: remove the retired MANIFEST.sha256; union the rows of docs/chats/README.md; tools/tools_index.py
--write (docs/tools.md); tools/changelog.py --write (CHANGELOG.md); tools/asks.py build (docs/asks.md,
from the committed snapshot, never the network; skipped when there is no snapshot); tools/check.py
--write (manifest/ shards); then tools/check.py. Each step is skipped, with a line saying so, when its
tool or input is not in the checkout.

Conflicts in generated files are resolved by regenerating them. docs/chats/README.md is resolved by
union: the rows of both sides are kept, exact duplicates dropped, rows sorted newest date first then
slug. A conflict hunk there that holds anything but table rows is not guessed.

Any other file with an unresolved conflict marker (poems, source data, tools, docs, a shard whose
content is itself in conflict) is reported as `file:line` and nothing is written: regenerating would
checksum or index text that is still in conflict. Resolve those by hand, then run this again.

The script never commits and never edits poem or source data: it writes only MANIFEST.sha256 (removed),
manifest/, docs/tools.md, CHANGELOG.md, docs/asks.md, docs/launch-status.md and docs/chats/README.md. Generated paths that were
unmerged are staged (or removed from the index) once regenerated, so `git merge --continue` or
`git rebase --continue` can proceed; nothing else is staged.

Exit status: 0 regenerated and tools/check.py passes; 1 a conflict was left or a step or the check
failed; 2 not a git checkout or bad arguments.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CHATS_README = "docs/chats/README.md"
LEGACY_MANIFEST = "MANIFEST.sha256"
# Paths this tool may rewrite. A conflict in any of these is resolved by regenerating (or, for the
# chat README, by union); a conflict anywhere else is reported.
GENERATED_EXACT = {CHATS_README, LEGACY_MANIFEST, "docs/tools.md", "CHANGELOG.md", "docs/asks.md", "docs/launch-status.md"}
GENERATED_PREFIX = ("manifest/",)

OPEN = re.compile(r"^<{7}(?: .*)?$")
BASE = re.compile(r"^\|{7}(?: .*)?$")
MID = re.compile(r"^={7}$")
CLOSE = re.compile(r"^>{7}(?: .*)?$")
ROW = re.compile(r"^\| (\d{4}-\d{2}-\d{2}) \|")
ROW_TARGET = re.compile(r"\]\(<?([^)>\s]+?)>?\)")


def is_generated(rel):
    return rel in GENERATED_EXACT or rel.startswith(GENERATED_PREFIX)


def markers(text):
    """[(line_no, line)] of unresolved conflict markers. A bare ======= counts only inside a hunk."""
    found, inside = [], False
    for n, line in enumerate(text.splitlines(), 1):
        if OPEN.match(line):
            inside = True
            found.append((n, line))
        elif inside and (BASE.match(line) or MID.match(line)):
            found.append((n, line))
        elif CLOSE.match(line):
            inside = False
            found.append((n, line))
    return found


def row_slug(row):
    m = ROW_TARGET.search(row)
    name = m.group(1).rsplit("/", 1)[-1] if m else row
    return re.sub(r"^\d{4}-\d{2}-\d{2}-", "", name[:-3] if name.endswith(".md") else name)


def union_chat_rows(text):
    """Resolve conflict hunks in docs/chats/README.md by union.

    Returns (new_text, problems, warnings). Problems are (line_no, why) for a hunk that holds anything
    but chat-record table rows or blank lines, or for unbalanced markers; then new_text is None.
    Without markers the text comes back unchanged."""
    lines = text.split("\n")
    if not markers(text):
        return text, [], []
    items, problems, i = [], [], 0  # items: ("line", s) | ("row", s)
    while i < len(lines):
        line = lines[i]
        if not OPEN.match(line):
            items.append(("row" if ROW.match(line) else "line", line))
            i += 1
            continue
        start, j, sides, side = i + 1, i + 1, ([], [], []), 0  # ours, base, theirs
        closed = False
        while j < len(lines):
            cur = lines[j]
            if BASE.match(cur) and side == 0:
                side = 1
            elif MID.match(cur) and side in (0, 1):
                side = 2
            elif CLOSE.match(cur):
                closed = True
                break
            else:
                sides[side].append(cur)
            j += 1
        if not closed:
            problems.append((start, "conflict marker without a closing >>>>>>>"))
            break
        bad = [s for s in sides[0] + sides[2] if s.strip() and not ROW.match(s)]
        if bad:
            problems.append((start, "conflict hunk holds more than chat-record table rows: " + bad[0][:60]))
        else:
            items += [("row", s) for s in sides[0] + sides[2] if s.strip()]
        i = j + 1
    if problems:
        return None, problems, []
    rows, seen = [], set()
    for kind, s in items:
        if kind == "row" and s not in seen:
            seen.add(s)
            rows.append(s)
    by_slug = {}
    for r in rows:
        by_slug.setdefault(row_slug(r), []).append(r)
    warnings = [f"two different rows for record {slug}; both kept" for slug, rs in by_slug.items() if len(rs) > 1]
    rows.sort(key=row_slug)
    rows.sort(key=lambda r: ROW.match(r).group(1), reverse=True)
    first = next((n for n, (k, _) in enumerate(items) if k == "row"), None)
    last = max((n for n, (k, _) in enumerate(items) if k == "row"), default=None)
    out = []
    for n, (kind, s) in enumerate(items):
        if first is not None and first <= n <= last:
            if n == first:
                out += rows
            continue  # rows, and any blank line that split the table, are re-emitted above
        out.append(s)
    return "\n".join(out), [], warnings


class Sync:
    def __init__(self, root, base=None):
        self.root = Path(root).resolve()
        self.base = base
        self.problems = []

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True)

    def git_lines(self, *args):
        p = self.git(*args)
        return [x for x in p.stdout.split("\n") if x] if p.returncode == 0 else []

    def unmerged(self):
        return sorted({ln.split("\t", 1)[1] for ln in self.git_lines("ls-files", "-u") if "\t" in ln})

    def candidates(self):
        """Files that can hold markers from this merge: unmerged, or changed against HEAD (staged or not)."""
        names = set(self.unmerged())
        names |= set(self.git_lines("diff", "--name-only", "HEAD"))
        names |= set(self.git_lines("diff", "--name-only", "--cached"))
        names.discard("")
        return sorted(names)

    def read(self, rel):
        try:
            return (self.root / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def find_conflicts(self):
        """{rel: [(line_no, line)]} for every candidate file that still holds markers."""
        out = {}
        for rel in self.candidates():
            text = self.read(rel)
            if text is not None and markers(text):
                out[rel] = markers(text)
        return out

    def run_tool(self, label, tool, *args):
        path = self.root / "tools" / tool
        if not path.is_file():
            print(f"skipped  {label}: tools/{tool} is not in this checkout")
            return True
        p = subprocess.run([sys.executable, str(path), *args], cwd=str(self.root), capture_output=True, text=True)
        tail = (p.stdout + p.stderr).strip().splitlines()
        print(f"{'ok' if p.returncode == 0 else 'FAILED':<8} {label}" + (f": {tail[-1]}" if tail else ""))
        if p.returncode:
            for ln in tail[-15:]:
                print("         " + ln)
            self.problems.append(f"{label} failed (exit {p.returncode})")
        return p.returncode == 0

    def sync(self, run_check=True):
        if self.git("rev-parse", "--git-dir").returncode:
            print(f"sync_generated: {self.root} is not a git checkout", file=sys.stderr)
            return 2
        was_unmerged = [r for r in self.unmerged() if is_generated(r)]
        conflicts = self.find_conflicts()
        hand = {r: m for r, m in conflicts.items() if not is_generated(r)}
        # Modify/delete and binary conflicts leave an unmerged index entry and no marker at all.
        for rel in self.unmerged():
            if not is_generated(rel) and rel not in hand:
                hand[rel] = [(0, "unmerged in the index with no conflict marker (modify/delete or binary conflict)")]
        # The chat README is resolved by union, so a hunk there that the union cannot take is also a hand case.
        union_text = None
        if CHATS_README in conflicts:
            union_text, bad, warnings = union_chat_rows(self.read(CHATS_README))
            for line_no, why in bad:
                hand.setdefault(CHATS_README, []).append((line_no, why))
            for w in warnings:
                print(f"warning  {CHATS_README}: {w}")
        if hand:
            print("Unresolved conflicts that need a person; nothing was written:")
            for rel, ms in sorted(hand.items()):
                for line_no, text in ms:
                    print(f"  {rel}:{line_no}  {text[:100]}" if line_no else f"  {rel}  {text[:100]}")
            print("Resolve these by hand (git add each), then run python3 tools/sync_generated.py again.")
            return 1

        # 1. the retired single manifest
        legacy = self.root / LEGACY_MANIFEST
        if legacy.exists() or LEGACY_MANIFEST in was_unmerged:
            self.git("rm", "-q", "-f", "--ignore-unmatch", "--", LEGACY_MANIFEST)
            legacy.unlink(missing_ok=True)
            print(f"ok       removed {LEGACY_MANIFEST} (the manifest is sharded under manifest/)")
        # 2. chat README rows by union
        if union_text is not None:
            (self.root / CHATS_README).write_text(union_text, encoding="utf-8")
            n = sum(1 for ln in union_text.split("\n") if ROW.match(ln))
            print(f"ok       {CHATS_README}: rows of both sides kept, sorted ({n} rows)")
        # 3-6. generated files, in dependency order
        self.run_tool("docs/tools.md", "tools_index.py", "--write")
        self.run_tool("CHANGELOG.md", "changelog.py", "--write", *(["--base", self.base] if self.base else []))
        if (self.root / "docs" / "asks" / "ledgers.json").is_file():
            self.run_tool("docs/asks.md", "asks.py", "build")
        else:
            print("skipped  docs/asks.md: no docs/asks/ledgers.json snapshot")
        if (self.root / "docs" / "launch-status.md").is_file():
            self.run_tool("docs/launch-status.md", "launch_status.py", "--write")
        self.run_tool("manifest/", "check.py", "--write")

        leftover = self.find_conflicts()
        for rel, ms in sorted(leftover.items()):
            for line_no, text in ms:
                self.problems.append(f"{rel}:{line_no} still holds a conflict marker: {text[:60]}")

        # Mark regenerated paths resolved, so a merge or rebase can continue. Nothing is committed.
        for rel in was_unmerged:
            if rel in leftover:
                continue
            if (self.root / rel).exists():
                self.git("add", "--", rel)
            else:
                self.git("rm", "-q", "--cached", "--ignore-unmatch", "--", rel)

        if self.problems:
            print("Left for a person:")
            for p in self.problems:
                print("  " + p)
            return 1
        if run_check:
            check = self.root / "tools" / "check.py"
            if not check.is_file():
                print("skipped  check: tools/check.py is not in this checkout")
                return 0
            p = subprocess.run([sys.executable, str(check)], cwd=str(self.root), capture_output=True, text=True)
            lines = (p.stdout + p.stderr).strip().splitlines()
            print(f"{'ok' if p.returncode == 0 else 'FAILED':<8} tools/check.py" + (f": {lines[-1]}" if lines else ""))
            if p.returncode:
                for ln in lines[-30:]:
                    print("         " + ln)
                return 1
        print("Synced. Review `git status`, then continue the merge or rebase; this tool never commits.")
        return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=str(ROOT), help="checkout to sync (default: this one)")
    ap.add_argument("--no-check", action="store_true", help="skip the final python3 tools/check.py")
    ap.add_argument("--changelog-base", default=None, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    return Sync(a.root, a.changelog_base).sync(run_check=not a.no_check)


if __name__ == "__main__":
    sys.exit(main())
