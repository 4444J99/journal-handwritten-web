#!/usr/bin/env python3
"""One command for the operator's daily facsimile run (journal-handwritten-web #415).

    python3 tools/release_day.py [--today D] [--per-day N] [--db EXPORT] [--out-root POSTS] [--write]

Runs the steps of docs/release-daily.md in their order, so that none is skipped or run out of turn:

  1. posted sweep     every POSTED marker under POSTS into release/facsimile/posted.json
                      (tools/facsimile_post.py posted --out-root POSTS)
  2. queue            today's queue (tools/facsimile_post.py queue --start D --per-day N --count 16
                      --db EXPORT --out-root POSTS --json POSTS/queue-D.json). Without --db the
                      lighter gate cannot pass, so the step is not run and nothing is slated.
  3. edition and map  when step 1 changed posted.json: tools/build_edition.py,
                      tools/search_index.py and tools/notebook_map.py, --check then --write (the
                      edition cards, the reader's search index of posted cards and the map read
                      posted.json). Otherwise all three are only checked.
  4. posting log      tools/facsimile_post.py check --out-root POSTS --per-day N
  5. hand-off batch   tools/facsimile_batch.py check, for each POSTS/batch-* folder that exists

Dry run by default: nothing in the repository or under POSTS is written. Step 1 runs on a
scratch copy of posted.json, step 2 builds into a scratch copy of POSTS, step 3 builds into
scratch folders and compares them with the files on disk; each step prints what it would change.
With --write the steps that write files do so, and the run ends with the exact `git add` list. It
never commits, and never runs tools/check.py --write; the summary says whether that is needed
(when a file under site/ changed, its manifest shard must be rewritten).

No step posts anything, edits a package by hand, changes release/public.json or exports/, or
confirms a line. `--per-day` is the author's pace: 1, 2 or 3 (3 is one set of three, #253); any
other value exits 64. `--today` defaults to the date in America/New_York.

The run ends with a summary: recorded, slated today (ids and folders), held (with reasons),
failing, and whether tools/check.py --write is needed. Output names ids, pages, dates, folders and
reasons only; it carries no poem text.

Exit codes: 0 every step passed; 2 a step failed or the run had no Studio export (so nothing
was slated); 64 usage.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
import facsimile_post as fp  # noqa: E402
import posting_log  # noqa: E402

COUNT = 16                                   # docs/release-daily.md, step 2
POSTED_REL = "release/facsimile/posted.json"
EDITION_REL = "site/edition"
CARDS_REL = "site/data/cards.json"
SEARCH_REL = "site/data/search.json"
MAP_REL = "docs/notebooks"


def today_ny() -> str:
    return dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def is_day(s) -> bool:
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return False
    try:
        dt.date.fromisoformat(s)
    except ValueError:
        return False
    return True


def run_tool(script: str, *args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOLS / script), *map(str, args)],
                          capture_output=True, text=True, cwd=str(ROOT))


def say(line: str = "") -> None:
    print(line, flush=True)


def shadow(root: Path, dest: Path, copies: dict) -> Path:
    """A read-through view of root at dest: every entry a symlink to the original, except the
    paths in `copies` (relative path -> source file), which are real files, and the folders
    leading to them, which are real folders. Writing one of those copies never reaches root."""
    dest.mkdir(parents=True, exist_ok=True)
    tree: dict = {}
    for rel in copies:
        node = tree
        for part in Path(rel).parts:
            node = node.setdefault(part, {})

    def fill(src: Path, dst: Path, node: dict, rel: Path) -> None:
        names = {p.name for p in src.iterdir()} if src.is_dir() else set()
        for name in sorted(names | set(node)):
            if name == ".git":
                continue
            s, d, r = src / name, dst / name, rel / name
            if name not in node:
                os.symlink(s, d)
            elif node[name]:
                d.mkdir()
                fill(s, d, node[name], r)
            else:
                source = Path(copies[str(r)])
                if source.is_file():
                    shutil.copyfile(source, d)
    fill(root, dest, tree, Path())
    return dest


def text_files(folder: Path, suffix: str) -> dict:
    if not folder.is_dir():
        return {}
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file() and p.suffix == suffix}


def snapshot(edition: Path, cards: Path, notebooks: Path, search: Path) -> dict:
    """{repository path: bytes} for the files step 3 manages."""
    out = {f"{EDITION_REL}/{n}": b for n, b in text_files(edition, ".html").items()}
    if cards.is_file():
        out[CARDS_REL] = cards.read_bytes()
    if search.is_file():
        out[SEARCH_REL] = search.read_bytes()
    out.update({f"{MAP_REL}/{n}": b for n, b in text_files(notebooks, ".md").items()})
    return out


def differ(before: dict, after: dict) -> list:
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def tail(proc: subprocess.CompletedProcess) -> str:
    lines = [ln for ln in (proc.stderr or proc.stdout or "").splitlines() if ln.strip()]
    return lines[-1] if lines else f"exit {proc.returncode}"


# ------------------------------------------------------------------ the steps

def step_sweep(out_root: Path, write: bool, order, scratch: Path) -> dict:
    """Step 1. Returns {page: date} recorded (or that would be)."""
    if write:
        added = fp.record_posted(ROOT, out_root, order=order)
    else:
        view = shadow(ROOT, scratch / "sweep", {POSTED_REL: ROOT / POSTED_REL})
        added = fp.record_posted(view, out_root, order=order)
    return added


def step_queue(today: str, per_day: int, db, out_root: Path, write: bool, scratch: Path) -> dict:
    """Step 2. Returns the queue summary, with folders named as they are (or would be) under out_root."""
    if db is None:
        return {"ran": False, "why": "no Studio export (--db): the lighter gate needs one; nothing slated"}
    if write:
        target, js = out_root, out_root / f"queue-{today}.json"
        out_root.mkdir(parents=True, exist_ok=True)
    else:
        target, js = scratch / "posts", scratch / f"queue-{today}.json"
        if out_root.is_dir():
            shutil.copytree(out_root, target, symlinks=True)
    proc = run_tool("facsimile_post.py", "queue", "--start", today, "--per-day", per_day, "--count", COUNT,
                    "--db", db, "--out-root", target, "--json", js)
    if proc.returncode != 0 or not js.is_file():
        return {"ran": True, "ok": False, "why": tail(proc)}
    res = json.loads(js.read_text())

    def real(p):
        p = str(p)
        return str(out_root) + p[len(str(target)):] if p.startswith(str(target)) else p
    for s in res["slots"] + res["skipped"]:
        if "dir" in s:
            s["dir"] = real(s["dir"])
    for r in res["retired"]:
        r["from"], r["to"] = real(r["from"]), real(r["to"])
    res.update(ran=True, ok=True, json=str(js) if write else None)
    return res


def step_refresh(changed: bool, write: bool, scratch: Path, posted_after: Path) -> dict:
    """Step 3. Returns {"changed": [paths], "stale": [names], "errors": [..]}."""
    edition, cards, notebooks, search = ROOT / EDITION_REL, ROOT / CARDS_REL, ROOT / MAP_REL, ROOT / SEARCH_REL
    before = snapshot(edition, cards, notebooks, search)
    res = {"refreshed": changed, "changed": [], "stale": [], "errors": []}
    # the search index reads the edition cards, so it is built after them
    tools = (("build_edition.py", "edition"), ("search_index.py", "search index"), ("notebook_map.py", "notebook map"))
    if not changed:
        for script, name in tools:
            proc = run_tool(script, "--check")
            if proc.returncode == 1:
                res["stale"].append(name)
            elif proc.returncode != 0:
                res["errors"].append(f"{name}: {tail(proc)}")
        return res
    if write:
        for script, name in tools:
            proc = run_tool(script, "--check")
            if proc.returncode == 1:
                proc = run_tool(script, "--write")
            if proc.returncode != 0:
                res["errors"].append(f"{name}: {tail(proc)}")
        res["changed"] = differ(before, snapshot(edition, cards, notebooks, search))
        return res
    # dry run: build into scratch folders from a view of the repository with the new posted.json
    view = shadow(ROOT, scratch / "refresh", {POSTED_REL: posted_after, CARDS_REL: cards})
    ed_out, nb_out, search_out = scratch / "edition", scratch / "notebooks", scratch / "search.json"
    for script, name, extra in (("build_edition.py", "edition", ("--out", ed_out, "--cards", view / CARDS_REL)),
                                ("search_index.py", "search index", ("--write", "--out", search_out)),
                                ("notebook_map.py", "notebook map", ("--out", nb_out))):
        proc = run_tool(script, "--root", view, *extra)
        if proc.returncode != 0:
            res["errors"].append(f"{name}: {tail(proc)}")
    res["changed"] = differ(before, snapshot(ed_out, view / CARDS_REL, nb_out, search_out))
    return res


def step_log(out_root: Path, per_day: int) -> list:
    """Step 4. The posting log's findings (an empty list when it passes)."""
    proc = run_tool("facsimile_post.py", "check", "--out-root", out_root, "--per-day", per_day)
    if proc.returncode == 0:
        return []
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip() and not re.fullmatch(r"\d+ finding\(s\)", ln)]
    return lines or [tail(proc)]


def step_batches(out_root: Path, db: Path | None = None) -> dict:
    """Step 5. {batch folder: problems} for each POSTS/batch-* folder. With db, the check reads the
    author's quoted-<page> decisions (#409); without it a row holding a copied passage fails."""
    out = {}
    if not out_root.is_dir():
        return out
    for d in sorted(p for p in out_root.glob("batch-*") if p.is_dir()):
        proc = run_tool("facsimile_batch.py", "check", d, *(["--db", db] if db is not None else []))
        out[str(d)] = [] if proc.returncode == 0 else (
            [ln for ln in proc.stdout.splitlines() if ln.strip() and not ln.endswith("problem(s)")] or [tail(proc)])
    return out


# ------------------------------------------------------------------ the run

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", help="the release day, YYYY-MM-DD (default: today, America/New_York)")
    ap.add_argument("--per-day", type=int, default=2, help="the author's pace: 1, 2 or 3 (a set of three)")
    ap.add_argument("--db", type=Path, help="Studio export (studio-cf/export_db.py); the lighter gate needs it")
    ap.add_argument("--out-root", type=Path, default=ROOT / "release" / "posts", help="package folders (POSTS)")
    ap.add_argument("--write", action="store_true", help="perform the steps that write files (default: dry run)")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 64 if e.code else 0
    if a.per_day not in posting_log.PACES:
        print("--per-day is 1, 2 or 3 (the author's pace; 3 is one set of three)", file=sys.stderr)
        return 64
    today = a.today or today_ny()
    if not is_day(today):
        print(f"--today {today!r} is not a date written YYYY-MM-DD", file=sys.stderr)
        return 64
    if a.db is not None and not a.db.is_dir():
        print(f"--db {a.db} is not a directory (a Studio export from studio-cf/export_db.py)", file=sys.stderr)
        return 64
    out_root = a.out_root.resolve()
    db = a.db.resolve() if a.db is not None else None
    inp = fp.Inputs(ROOT, None)
    order, vf = inp.order, inp.vf
    would = "" if a.write else "would "

    with tempfile.TemporaryDirectory(prefix="release-day-") as tmp:
        scratch = Path(tmp)
        posted_path = ROOT / POSTED_REL
        posted_before = posted_path.read_bytes() if posted_path.exists() else None
        say(f"release day {today}  pace {a.per_day}  posts {out_root}  "
            + ("WRITE" if a.write else "dry run: nothing is written (add --write)"))

        say("\n1 posted sweep")
        try:
            added = step_sweep(out_root, a.write, order, scratch)
        except ValueError as e:
            print(f"refused: {e}", file=sys.stderr)
            return 64
        for pid, when in added.items():
            say(f"  {would}record  {vf(pid)}  {pid}  {when}")
        if not added:
            say("  nothing new to record")
        posted_after = posted_path if a.write else scratch / "sweep" / POSTED_REL
        posted_changed = (posted_after.read_bytes() if posted_after.exists() else None) != posted_before

        say("\n2 queue")
        q = step_queue(today, a.per_day, db, out_root, a.write, scratch)
        slots_today, held, failing = [], [], []
        if not q["ran"]:
            say(f"  not run: {q['why']}")
            failing.append(f"queue: {q['why']}")
        elif not q["ok"]:
            say(f"  refused: {q['why']}")
            failing.append(f"queue: refused: {q['why']}")
        else:
            for s in q["slots"]:
                say(f"  {would}slate  {s['day']}  {s['id']}  {s['page']}  {s['dir']}")
            for s in q["skipped"]:
                say(f"  skip  {s['id']}  {s['page']}  {s['reason']}")
            for s in q["withdrawn"]:
                say(f"  withdrawn  {s['id']}  {s['page']}  since {s['since']}")
            for r in q["retired"]:
                say(f"  {would}retire  {r['from']} -> {r['to']}")
            if q.get("json"):
                say(f"  summary  {q['json']}")
            slots_today = [s for s in q["slots"] if s["day"] == today]
            held = [(s["id"], s["page"], s["reason"]) for s in q["skipped"]]
            held += [(s["id"], s["page"], f"withdrawn since {s['since']}") for s in q["withdrawn"]]

        say("\n3 edition, search index and notebook map")
        ref = step_refresh(posted_changed, a.write, scratch, posted_after)
        if ref["refreshed"]:
            say(f"  posted.json {'changed' if a.write else 'would change'}: refresh")
            for p in ref["changed"]:
                say(f"  {would}change  {p}")
            if not ref["changed"] and not ref["errors"]:
                say("  no file changes")
        else:
            say("  posted.json unchanged: checked only")
            for name in ref["stale"]:
                say(f"  stale  {name} (not refreshed by this run)")
                failing.append(f"{name}: stale (run its --write)")
            if not ref["stale"] and not ref["errors"]:
                say("  edition, search index and notebook map up to date")
        for e in ref["errors"]:
            say(f"  refused  {e}")
            failing.append(e)

        say("\n4 posting log check")
        findings = step_log(out_root, a.per_day)
        for f in findings:
            say(f"  {f}")
            failing.append(f"posting log: {f}")
        if not findings:
            say("  OK")
        if not a.write and (added or (q.get("ok") and (q["slots"] or q["retired"]))):
            say("  (checked as the folders are now, before this run's changes)")

        say("\n5 hand-off batch check")
        batches = step_batches(out_root, db)
        for d, problems in batches.items():
            say(f"  {d}: " + ("OK" if not problems else f"{len(problems)} problem(s)"))
            for p in problems:
                say(f"    {p}")
                failing.append(f"batch {Path(d).name}: {p}")
        if not batches:
            say("  no batch folder")

    site_changed = [p for p in ref["changed"] if p.startswith("site/")]
    to_add = ([POSTED_REL] if posted_changed else []) + ref["changed"]
    to_add += [f"manifest/{p}.sha256" for p in site_changed]

    say("\nsummary")
    say(f"  recorded       {len(added)}" + "".join(f"\n    {vf(p)}  {p}  {d}" for p, d in added.items()))
    say(f"  slated today   {len(slots_today)}"
        + "".join(f"\n    {s['id']}  {s['page']}  {s['dir']}" for s in slots_today)
        + ("" if q["ran"] else "  (no Studio export: run with --db)"))
    say(f"  held           {len(held)}" + "".join(f"\n    {i}  {p}  {r}" for i, p, r in held))
    say(f"  failing        {len(failing)}" + "".join(f"\n    {f}" for f in failing))
    say("  check.py --write  " + ("needed (files under site/ " + ("changed)" if a.write else "would change)")
                                  if site_changed else "not needed"))
    if a.write:
        if to_add:
            say("\nto commit (nothing was committed):")
            if site_changed:
                say("  python3 tools/check.py --write && python3 tools/check.py")
            say("  git add " + " ".join(to_add))
        else:
            say("\nnothing to commit")
    elif to_add:
        say("\nwith --write, to commit: git add " + " ".join(to_add))
    return 2 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
