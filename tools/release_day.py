#!/usr/bin/env python3
"""One command for the operator's daily facsimile run (journal-handwritten-web #415).

    python3 tools/release_day.py [--today D] [--per-day N] [--db EXPORT] [--out-root POSTS] [--preflight] [--write] [--record] [--json PATH]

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
  6. queue runway     tools/queue_runway.py's count of ready pages and the days they cover (report only;
                      a LOW runway does not change the exit code)

Dry run by default: nothing in the repository or under POSTS is written. Step 1 runs on a
scratch copy of posted.json, step 2 builds into a scratch copy of POSTS, step 3 builds into
scratch folders and compares them with the files on disk; each step prints what it would change.
With --write the steps that write files do so, and the run ends with the exact `git add` list. It
never commits, and never runs tools/check.py --write; the summary says whether that is needed
(when a file under site/ changed, its manifest shard must be rewritten).

No step posts anything, edits a package by hand, changes release/public.json or exports/, or
confirms a line. `--per-day` is the author's pace: 1, 2 or 3 (3 is one set of three, #253); any
other value exits 64. `--today` defaults to the date in America/New_York.

--record (#501) also writes the day's session record, docs/chats/D-release-day-run.md (Produced,
Author decisions: none stated, Plan / next steps, Status), from the run's summary, and its row in
docs/chats/README.md, and adds both to the `git add` list; without --write it prints them. A rerun
on the same day rewrites that one record and row (never a second), keeping the pages and files an
earlier run that day recorded (a carried line in the record) and any lines the operator
put between `<!-- operator lines -->` and `<!-- /operator lines -->`; a rerun with the same result
writes nothing. A record for the day not written by --record is left as it is. The record names
ids, pages, dates, repository paths and folders under POSTS only: no local path, no poem text.

The run ends with a summary: recorded, slated today (ids and folders), held (with reasons),
failing, and whether tools/check.py --write is needed. Output names ids, pages, dates, folders and
reasons only; it carries no poem text.

--json PATH (#521) also writes the summary as JSON, for the unattended worker (schema:
schemas/release-day-summary.schema.json; docs/release-daily.md names the fields): recorded (id, page,
date), slated_today (id, page, dir), held (id, page, reason), failing (step, message; the printed line is
"step: message"), runway (the printed line, or null), check_py_write_needed, git_add (the printed `git add`
list, in order), exit_code, and the day, pace and whether --write was given. PATH `-` writes the JSON to
stdout and then the printed text goes to stderr instead; the printed text is otherwise unchanged. A usage
error (exit 64 before the run starts) writes no JSON; a file that cannot be written after the run
finished exits 64 with the run done (with --write, its files are written).

--catch-up (#759) runs tools/catch_up.py instead of the steps: after a posting gap it prints the days
missed, the ready packages placed in the next 7 days at --per-day a day, each package's operator
commands and the packages held with their reasons. It needs --db, reads posted.json and writes nothing
(it cannot be combined with --preflight, --write or --record); --json PATH writes the plan as JSON
('-': stdout, the text then goes to stderr).

Exit codes: 0 every step passed; 2 a step failed or the run had no Studio export (so nothing
was slated); 64 usage. --preflight (#590) is a read-only run before step 1. It checks the clean
checkout, posted.json and POSTED markers, the gate and platform limits of the first page, the posting
runway, and the output folder of every one of today's --per-day slots (and that enough pages are ready
to fill them, #602); it prints one line for every unmet condition.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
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
import catch_up  # noqa: E402
import facsimile_post as fp  # noqa: E402
import posting_log  # noqa: E402
import queue_runway  # noqa: E402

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


_OUT = None      # where the printed text goes: stdout, or stderr when --json - takes stdout


def say(line: str = "") -> None:
    print(line, file=_OUT or sys.stdout, flush=True)


SUMMARY_SCHEMA = "versforms.release-day-summary.v1"


def summary_doc(run: dict) -> dict:
    """The summary the run prints, as the document --json writes (#521)."""
    return {"schema": SUMMARY_SCHEMA, "day": run["today"], "pace": run["per_day"], "write": run["write"],
            "recorded": [{"id": run["vf"](p), "page": p, "date": d} for p, d in run["added"].items()],
            "slated_today": [{"id": s["id"], "page": s["page"], "dir": s["dir"]} for s in run["slots_today"]],
            "held": [{"id": i, "page": p, "reason": r} for i, p, r in run["held"]],
            "failing": [{"step": st, "message": m} for st, m in run["failing"]],
            "runway": run["runway"],
            "check_py_write_needed": run["site_changed"],
            "git_add": list(run["to_add"]),
            "exit_code": run["exit_code"]}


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
    author's Studio quoted-<page> decisions (#409); without it only his standing ruling is read."""
    out = {}
    if not out_root.is_dir():
        return out
    for d in sorted(p for p in out_root.glob("batch-*") if p.is_dir()):
        proc = run_tool("facsimile_batch.py", "check", d, *(["--db", db] if db is not None else []))
        out[str(d)] = [] if proc.returncode == 0 else (
            [ln for ln in proc.stdout.splitlines() if ln.strip() and not ln.endswith("problem(s)")] or [tail(proc)])
    return out


def preflight(today: str, per_day: int, db: Path, out_root: Path, order, vf) -> int:
    """Check every prerequisite for a daily run, without changing the checkout or POSTS."""
    problems = []
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT,
                            capture_output=True, text=True)
    if status.returncode != 0:
        problems.append("clean checkout: git status could not inspect this checkout")
    elif status.stdout:
        problems.append("clean checkout: tracked or untracked changes are present")

    posted_path = ROOT / POSTED_REL
    bad = posting_log.file_problems(posted_path, order, today)
    problems.extend(f"posted.json integrity: {message}" for message in bad)
    inp = fp.Inputs(ROOT, db)
    posted = fp.posted_pages(ROOT) if not bad else {}
    with tempfile.TemporaryDirectory(prefix="release-preflight-") as tmp:
        scratch = Path(tmp)
        if not bad:
            view = shadow(ROOT, scratch / "posted", {POSTED_REL: posted_path})
            try:
                missing = fp.record_posted(view, out_root, order=order)
            except (ValueError, OSError) as e:
                problems.append(f"posted.json current: POSTED markers could not be checked ({e})")
            else:
                for page in missing:
                    problems.append(f"posted.json current: {vf(page)} {page} has an unrecorded POSTED marker")

        # Today's slots are the first per_day pages the real queue would slate: those classify calls ready.
        slots, first_block = [], None
        for page in order:
            if len(slots) >= per_day:
                break
            state, blocked = queue_runway.classify(inp, page, today, out_root, posted, scratch / "next-page")
            if state == "ready":
                slots.append(page)
            elif state == "blocked" and first_block is None:
                first_block = (page, blocked)
        if not slots:
            if first_block is None:
                problems.append("next page: no unposted page remains")
            else:
                page, blocked = first_block
                problems.append(f"next page gate: {vf(page)} {page}: no page is ready; first block: {blocked['reason']}")
                # The caption limit is checked on its own, as classify stops at the first failing check.
                try:
                    res = fp.build(inp, page, today, scratch / "caption")
                    ok, detail = res["limits"]["caption"]
                except (fp.Refused, ValueError, OSError, KeyError):
                    ok, detail = True, ""
                if not ok:
                    problems.append(f"caption limits: {vf(page)} {page}: caption: {detail}")
        else:
            if len(slots) < per_day:
                problems.append(f"slots: only {len(slots)} ready page(s) for today's {per_day} slots")
            for page in slots:
                target = out_root / today / vf(page)
                if target.exists():
                    problems.append(f"output location: {target} already exists")

        try:
            runway = queue_runway.runway(inp, out_root, today, per_day,
                                         queue_runway.DEFAULT_WARN_DAYS, scratch / "runway")
        except (fp.Refused, ValueError, OSError) as e:
            problems.append(f"posting runway: could not be checked ({e})")
        else:
            if runway["low"]:
                problems.append("posting runway: " + queue_runway.line(runway))

    if problems:
        for problem in problems:
            print("preflight: " + problem)
        return 2
    print("preflight OK")
    return 0


# ------------------------------------------------------------------ the session record (#501)

CHATS_REL = "docs/chats"
RECORD_MARK = "<!-- written by tools/release_day.py --record; a rerun on the same day rewrites it -->"
KEEP_OPEN, KEEP_CLOSE = "<!-- operator lines -->", "<!-- /operator lines -->"
ROW_RX = re.compile(r"^\| (\d{4}-\d{2}-\d{2}) \|")
CARRY_RX = re.compile(r"^<!-- carried: (\{.*\}) -->$", re.M)


def record_name(today: str) -> str:
    return f"{today}-release-day-run.md"


def plain(s: str, out_root: Path) -> str:
    """A line fit for the public repository: the posts folder and the repository become names."""
    s = str(s).replace(str(out_root), "POSTS").replace(str(ROOT) + os.sep, "").replace(str(ROOT), ".")
    return s.replace("|", "/")


ABS_RX = re.compile(r"(?<![\w./:-])(?:[A-Za-z]:)?(?:/[^\s/'\"()]+)+/?")


def diag(s, out_root: Path) -> str:
    """A step's failure text for the public record: `plain`, a copied passage by kind only (the source
    stays in the Studio), and any absolute path left over (an export outside the repository, a temp
    folder) reduced to its file name."""
    s = re.sub(r"(copied passage[^(]*?)\s*\([^)]*\)", r"\1", str(s))
    s = plain(s, out_root)
    return ABS_RX.sub(lambda m: Path(m.group(0).rstrip("/")).name or "path", s)


def stale_site_files(files: list) -> list:
    """The `site/` files among `files` whose manifest shard does not match the file now (a carried
    change not yet followed by `check.py --write`)."""
    out = []
    for f in files:
        if not f.startswith("site/") or not (ROOT / f).is_file():
            continue
        shard = ROOT / "manifest" / f"{f}.sha256"
        try:
            have = shard.read_text().split()[0]
        except (OSError, IndexError):
            have = ""
        if hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != have:
            out.append(f)
    return out


def pending_in_git(paths: list) -> list:
    """The `paths` git shows as modified or untracked: an earlier run's record and README row that
    were written but not yet committed, so a rerun that changes nothing still stages them."""
    try:
        p = subprocess.run(["git", "status", "--porcelain", "--", *paths], capture_output=True, text=True,
                           cwd=str(ROOT), timeout=60)
    except (OSError, subprocess.SubprocessError):
        return []
    if p.returncode != 0:
        return []
    dirty = {ln[3:].strip().strip('"') for ln in p.stdout.splitlines() if len(ln) > 3}
    return [f for f in paths if f in dirty]


def under(p, out_root: Path) -> str:
    """A package folder named relative to POSTS (never an absolute path)."""
    try:
        return Path(p).resolve().relative_to(out_root).as_posix()
    except ValueError:
        return plain(p, out_root)


def held_reason(reason: str, out_root: Path) -> str:
    """A held page's reason for the public record: a copied passage by kind only (its source stays in
    the Studio); every other reason, a failed gate check included, in full."""
    if reason.startswith("copied passage"):
        reason = reason.split(" (", 1)[0]
    return plain(reason, out_root)


def carried(text: str) -> dict:
    """What an earlier record of the same day already holds: {"recorded": {page: date}, "files": [..]}.
    A same-day rerun finds nothing new to record (posted.json already holds it), so without this
    it would rewrite the record as if the earlier run had recorded nothing."""
    m = CARRY_RX.search(text or "")
    try:
        got = json.loads(m.group(1)) if m else {}
    except ValueError:
        got = {}
    rec, files = got.get("recorded"), got.get("files")
    return {"recorded": rec if isinstance(rec, dict) else {},
            "files": [f for f in files if isinstance(f, str)] if isinstance(files, list) else []}


def kept_lines(text: str) -> str:
    """The operator's hand-written block of an earlier record, markers included ("" if none)."""
    i, j = text.find(KEEP_OPEN), text.find(KEEP_CLOSE)
    return text[i:j + len(KEEP_CLOSE)] if 0 <= i < j else ""


def render_record(run: dict, out_root: Path, keep: str = "", prior: dict | None = None) -> tuple:
    """(record text, README row) for one day's run. `run` holds the summary main() prints; the text
    names ids, pages, dates, repository paths and folders under POSTS only, so it is the same bytes
    for the same run and carries no poem text and no local path."""
    today, q = run["today"], run["queue"]
    prior = prior or {"recorded": {}, "files": []}
    added = {**prior["recorded"], **run["added"]}          # an earlier run today still counts
    files = list(dict.fromkeys(prior["files"] + run["to_add"]))
    db = " --db EXPORT" if q["ran"] else ""
    carry = json.dumps({"recorded": dict(sorted(added.items())), "files": files}, sort_keys=True)
    out = [f"# Daily facsimile run, {today}", "", RECORD_MARK, f"<!-- carried: {carry} -->", "",
           f"Date: {today} (America/New_York). Operator page `docs/release-daily.md`; written by",
           f"`tools/release_day.py --today {today} --per-day {run['per_day']}{db} --write --record`.", "",
           "## Produced", "",
           "The packages are local state outside the repository (POSTS below). In the repository: "
           + ", ".join(["this record"] + [f"`{p}`" for p in files]) + ".", ""]
    if added:
        out.append("- Posted sweep: recorded "
                   + ", ".join(f"`{run['vf'](p)}` (`{p}`, {d})" for p, d in sorted(added.items()))
                   + " in `release/facsimile/posted.json`.")
    else:
        out.append("- Posted sweep: no new `POSTED` marker; `release/facsimile/posted.json` unchanged.")
    if not q["ran"] or not q["ok"]:
        out.append(f"- Queue: not built ({diag(q['why'], out_root)}).")
    else:
        today_slots = [s for s in q["slots"] if s["day"] == today]
        ahead = len(q["slots"]) - len(today_slots)
        out.append(f"- Queue: {len(q['slots'])} package(s) slated, {ahead} after today. Today: "
                   + (", ".join(f"`{s['id']}` (`{s['page']}`) in `POSTS/{under(s['dir'], out_root)}`"
                                for s in today_slots) or "none") + ".")
        for s in q["skipped"]:
            out.append(f"- Held: `{s['id']}` (`{s['page']}`), {held_reason(s['reason'], out_root)}.")
        for s in q["withdrawn"]:
            out.append(f"- Withdrawn: `{s['id']}` (`{s['page']}`) since {s['since']}.")
        if q["retired"]:
            out.append(f"- Retired to `_superseded` (nothing deleted): {len(q['retired'])} folder(s), "
                       + ", ".join(f"`POSTS/{under(r['from'], out_root)}`" for r in q["retired"]) + ".")
    ref = run["refresh"]
    if ref["refreshed"]:
        out.append("- Edition, search index and notebook map refreshed: "
                   + (", ".join(f"`{p}`" for p in ref["changed"]) or "no file changed") + ".")
    elif ref["stale"]:
        out.append("- Edition, search index and notebook map: stale, not refreshed by this run: "
                   + ", ".join(ref["stale"]) + ".")
    else:
        out.append("- Edition, search index and notebook map up to date.")
    out.append("- Posting log: " + ("OK." if not run["log"] else f"{len(run['log'])} finding(s)."))
    batches = run["batches"]
    out.append("- Hand-off batch: " + ("no batch folder." if not batches else ", ".join(
        f"`{Path(d).name}` " + ("OK" if not p else f"{len(p)} problem(s)") for d, p in batches.items()) + "."))
    if keep:
        out += ["", keep]
    out += ["", "## Author decisions", "", "None stated in this session.", "",
            "## Plan / next steps", ""]
    if q["ran"] and q["ok"]:
        out.append("- A built queue does not show that anything is posted. A `POSTED` file in a package folder "
                   "(or the author's word, `facsimile_post.py posted`) is recorded by the next run, which moves "
                   "the queue.")
    else:
        out.append("- Rerun with a current Studio export (`--db`) so the lighter gate can pass and the queue is slated.")
    out += ["", "## Status", "",
            "Nothing posted, no line confirmed, no piece sorted. "
            + (f"Failing steps: {len(run['failing'])}: " + "; ".join(diag(f, out_root) for f in run["failing"]) + "."
               if run["failing"] else "Every step passed.")
            + (" `python3 tools/check.py --write` is needed (files under `site/` changed)." if run["site_changed"] else ""),
            ""]
    today_ids = [s["id"] for s in q["slots"] if s["day"] == today] if q["ran"] and q["ok"] else []
    summary = (f"`tools/release_day.py --record`: recorded {len(added)}; today "
               + (", ".join(f"`{i}`" for i in today_ids) or "none")
               + (f"; {len(q['slots']) - len(today_ids)} slated after today" if q["ran"] and q["ok"] else "")
               + f"; held {len(run['held'])}; failing {len(run['failing'])}.")
    row = f"| {today} | [Daily facsimile run]({record_name(today)}) | {summary} |"
    return "\n".join(out), row


def place_row(readme: str, today: str, row: str) -> str:
    """README text with `row` as the only row linking to today's record, in the date-ordered table
    (newest first; a new row goes above every row of its own date). Raises ValueError without a table."""
    lines = readme.split("\n")
    own = re.compile(r"^\| [^|]* \| \[[^\]]*\]\(" + re.escape(record_name(today)) + r"\) \|")
    lines = [ln for ln in lines if not own.match(ln)]
    try:
        sep = next(i for i, ln in enumerate(lines) if ln.startswith("|---"))
    except StopIteration:
        raise ValueError(f"{CHATS_REL}/README.md has no table to add the row to")
    at = sep + 1
    while at < len(lines) and lines[at].startswith("|"):
        m = ROW_RX.match(lines[at])
        if m and m.group(1) <= today:
            break
        at += 1
    lines.insert(at, row)
    return "\n".join(lines)


def save_record(chats: Path, run: dict, out_root: Path, write: bool) -> dict:
    """Write (or, without write, only work out) today's record and its README row.
    Returns {"changed": [repo paths], "text": .., "row": .., "skipped": reason or None}."""
    path, readme = chats / record_name(run["today"]), chats / "README.md"
    rel = f"{CHATS_REL}/{path.name}"
    old = path.read_text() if path.is_file() else None
    if old is not None and RECORD_MARK not in old:
        return {"changed": [], "text": None, "row": None,
                "skipped": f"{rel} exists and was not written by --record; left as it is"}
    prior = carried(old or "")
    text, row = render_record(run, out_root, kept_lines(old or ""), prior)
    readme_old = readme.read_text() if readme.is_file() else ""
    readme_new = place_row(readme_old, run["today"], row)
    changed = ([rel] if old != text else []) + ([f"{CHATS_REL}/README.md"] if readme_new != readme_old else [])
    if write:
        if old != text:
            path.write_text(text)
        if readme_new != readme_old:
            readme.write_text(readme_new)
    return {"changed": changed, "text": text, "row": row, "skipped": None,
            "carried": [f for f in prior["files"] if f not in run["to_add"]]}


# ------------------------------------------------------------------ the catch-up plan (#759)

def catch_up_command(a, today: str) -> int:
    """--catch-up: tools/catch_up.py's plan for the next days. Read only: it cannot be combined with
    a flag that writes. --json PATH writes the plan as JSON ('-': stdout, then the text goes to stderr)."""
    if a.write or a.record or a.preflight:
        print("--catch-up cannot be combined with --preflight, --write or --record", file=sys.stderr)
        return 64
    if a.db is None:
        print("--catch-up requires --db: without the Studio export the lighter gate cannot pass", file=sys.stderr)
        return 64
    to_stdout = a.json is not None and str(a.json) == "-"
    inputs = (ROOT / POSTED_REL, catch_up.posting_gap.THRESHOLD)
    if a.json is not None and not to_stdout and any(a.json.resolve() == i.resolve() for i in inputs):
        print("--json must not be an input of the plan (posted.json or the gap threshold)", file=sys.stderr)
        return 64
    out_root = None if a.out_root.resolve() == (ROOT / "release" / "posts").resolve() else a.out_root
    p, code = catch_up.try_plan(a.db, out_root, ROOT / POSTED_REL, catch_up.posting_gap.THRESHOLD, today,
                                a.per_day, catch_up.DEFAULT_DAYS)
    if p is None:
        return code
    if a.json is not None and not to_stdout:
        a.json.write_text(catch_up.plan_text(p, True), encoding="utf-8")
    if to_stdout:
        catch_up.emit(p, True, sys.stdout)
        catch_up.emit(p, False, sys.stderr)
    else:
        catch_up.emit(p, False, sys.stdout)
    return 0


# ------------------------------------------------------------------ the run

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", help="the release day, YYYY-MM-DD (default: today, America/New_York)")
    ap.add_argument("--per-day", type=int, default=2, help="the author's pace: 1, 2 or 3 (a set of three)")
    ap.add_argument("--db", type=Path, help="Studio export (studio-cf/export_db.py); the lighter gate needs it")
    ap.add_argument("--out-root", type=Path, default=ROOT / "release" / "posts", help="package folders (POSTS)")
    ap.add_argument("--preflight", action="store_true", help="check all prerequisites, write nothing, then exit")
    ap.add_argument("--write", action="store_true", help="perform the steps that write files (default: dry run)")
    ap.add_argument("--record", action="store_true",
                    help=f"also write the day's session record {CHATS_REL}/D-release-day-run.md and its README row")
    ap.add_argument("--json", type=Path, metavar="PATH",
                    help="also write the summary as JSON to PATH ('-': stdout, the printed text then goes to stderr)")
    ap.add_argument("--catch-up", action="store_true",
                    help="print the catch-up plan after a posting gap (tools/catch_up.py); posts and writes nothing")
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
    if a.json is not None and str(a.json) != "-" and not a.json.resolve().parent.is_dir():
        print(f"--json {a.json}: its folder does not exist", file=sys.stderr)
        return 64
    if a.preflight and (a.write or a.record or a.json is not None):
        print("--preflight cannot be combined with --write, --record or --json", file=sys.stderr)
        return 64
    if a.catch_up:
        return catch_up_command(a, today)
    global _OUT
    _OUT = sys.stderr if a.json is not None and str(a.json) == "-" else None
    out_root = a.out_root.resolve()
    db = a.db.resolve() if a.db is not None else None
    inp = fp.Inputs(ROOT, None)
    order, vf = inp.order, inp.vf
    if a.preflight:
        if db is None:
            print("--preflight requires --db: the facsimile gate and runway need a Studio export", file=sys.stderr)
            return 64
        return preflight(today, a.per_day, db, out_root, order, vf)
    would = "" if a.write else "would "

    with tempfile.TemporaryDirectory(prefix="release-day-") as tmp:
        scratch = Path(tmp)
        posted_path = ROOT / POSTED_REL
        posted_before = posted_path.read_bytes() if posted_path.exists() else None
        say(f"release day {today}  pace {a.per_day}  posts {out_root}  "
            + ("WRITE" if a.write else "dry run: nothing is written (add --write)"))

        bad = posting_log.file_problems(posted_path, order)
        if bad:
            print(f"refused: {POSTED_REL} is not sound; nothing was run or written:", file=sys.stderr)
            for b in bad:
                print(f"  {b}", file=sys.stderr)
            return 64

        say("\n1 posted sweep")
        try:
            added = step_sweep(out_root, a.write, order, scratch)
        except ValueError as e:
            print(f"refused: {e}", file=sys.stderr)
            return 64
        after = (posted_path if a.write else scratch / "sweep" / POSTED_REL)
        bad = posting_log.file_problems(after, order)
        if bad:
            if a.write:  # put the record back as it was
                if posted_before is None:
                    posted_path.unlink(missing_ok=True)
                else:
                    keep = posted_path.with_name(posted_path.name + ".restore")
                    keep.write_bytes(posted_before)
                    os.replace(keep, posted_path)
            print(f"refused: the sweep would leave {POSTED_REL} unsound; it was not kept:", file=sys.stderr)
            for b in bad:
                print(f"  {b}", file=sys.stderr)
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
            failing.append(("queue", q["why"]))
        elif not q["ok"]:
            say(f"  refused: {q['why']}")
            failing.append(("queue", f"refused: {q['why']}"))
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
                failing.append((name, "stale (run its --write)"))
            if not ref["stale"] and not ref["errors"]:
                say("  edition, search index and notebook map up to date")
        for e in ref["errors"]:
            say(f"  refused  {e}")
            failing.append(tuple(e.split(": ", 1)))

        say("\n4 posting log check")
        findings = step_log(out_root, a.per_day)
        for f in findings:
            say(f"  {f}")
            failing.append(("posting log", f))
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
                failing.append((f"batch {Path(d).name}", p))
        if not batches:
            say("  no batch folder")

        say("\n6 queue runway")
        runway, why = None, "no Studio export: run with --db"
        if db is not None:
            try:
                runway = queue_runway.runway(fp.Inputs(ROOT, db), out_root, today, a.per_day,
                                             queue_runway.DEFAULT_WARN_DAYS, scratch / "runway")
            except (fp.Refused, ValueError, OSError) as e:
                why = f"refused: {e}"
        say("  " + (queue_runway.line(runway) if runway else f"not computed: {why}"))

    site_changed = [p for p in ref["changed"] if p.startswith("site/")]
    to_add = ([POSTED_REL] if posted_changed else []) + ref["changed"]
    to_add += [f"manifest/{p}.sha256" for p in site_changed]

    rec = None
    if a.record:
        # a site change an earlier run of the day carried, whose shard is still old, is still pending
        if not site_changed and out_root is not None:
            old_rec = ROOT / CHATS_REL / record_name(today)
            if old_rec.is_file():
                site_changed = stale_site_files(carried(old_rec.read_text())["files"])
        run = {"today": today, "per_day": a.per_day, "queue": q, "added": added, "vf": vf, "refresh": ref,
               "log": findings, "batches": batches, "held": held, "failing": [f"{st}: {m}" for st, m in failing],
               "site_changed": bool(site_changed), "to_add": list(to_add)}
        try:
            rec = save_record(ROOT / CHATS_REL, run, out_root, a.write)
        except ValueError as e:
            rec = {"changed": [], "text": None, "row": None, "skipped": None, "error": str(e)}
            failing.append(("record", str(e)))

    say("\nsummary")
    say(f"  recorded       {len(added)}" + "".join(f"\n    {vf(p)}  {p}  {d}" for p, d in added.items()))
    say(f"  slated today   {len(slots_today)}"
        + "".join(f"\n    {s['id']}  {s['page']}  {s['dir']}" for s in slots_today)
        + ("" if q["ran"] else "  (no Studio export: run with --db)"))
    say(f"  held           {len(held)}" + "".join(f"\n    {i}  {p}  {r}" for i, p, r in held))
    say("  runway         " + (queue_runway.line(runway) if runway else f"not computed ({why})"))
    say(f"  failing        {len(failing)}" + "".join(f"\n    {st}: {m}" for st, m in failing))
    say("  check.py --write  " + ("needed (files under site/ " + ("changed)" if a.write else "would change)")
                                  if site_changed else "not needed"))
    if rec is not None:
        say(f"\nsession record ({CHATS_REL}/{record_name(today)})")
        if rec.get("error"):
            say(f"  refused  {rec['error']}")
        elif rec["skipped"]:
            say(f"  {rec['skipped']}")
        elif not rec["changed"]:
            say("  up to date: nothing written")
        else:
            for p in rec["changed"]:
                say(f"  {'write' if a.write else 'would write'}  {p}")
            if not a.write:
                say("  " + "\n  ".join(rec["text"].rstrip("\n").split("\n")))
                say(f"  README row: {rec['row']}")
        mine = [f"{CHATS_REL}/{record_name(today)}", f"{CHATS_REL}/README.md"]
        pend = [] if rec.get("error") or rec["skipped"] else pending_in_git(mine)
        to_add += rec.get("carried", []) + rec["changed"]
        to_add += [f for f in pend if f not in to_add]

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
    code = 2 if failing else 0
    if a.json is not None:
        doc = summary_doc({"today": today, "per_day": a.per_day, "write": a.write, "added": added, "vf": vf,
                           "slots_today": slots_today, "held": held, "failing": failing,
                           "runway": queue_runway.line(runway) if runway else None,
                           "site_changed": bool(site_changed), "to_add": to_add, "exit_code": code})
        text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
        if str(a.json) == "-":
            sys.stdout.write(text)
            sys.stdout.flush()
        else:
            try:
                a.json.write_text(text, encoding="utf-8")
            except OSError as e:
                print(f"--json {a.json}: {e.strerror or e}", file=sys.stderr)
                return 64
    return code


if __name__ == "__main__":
    sys.exit(main())
