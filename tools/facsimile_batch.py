#!/usr/bin/env python3
"""One hand-off folder for a set of facsimile posts (journal-handwritten-web #253, "Hand-off test").

The author asked for the whole first set prepared in one format, so that it can be checked as a
batch and handed to a posting agent (Meta's Muse) to post on a schedule. This tool gathers the
built packages that are ready (tools/facsimile_post.py queue) into one folder:

    python3 tools/facsimile_batch.py write [--out-root POSTS] [--count N] [--out DIR] [--cadence FILE] [--db EXPORT]
    python3 tools/facsimile_batch.py check DIR [--cadence FILE] [--db EXPORT]
    python3 tools/facsimile_batch.py cadence [--cadence FILE]
    python3 tools/facsimile_batch.py season --start YYYY-MM-DD --per-day N --count M --out DIR [--after SEASON_DIR]... [--out-root POSTS] [--fixtures DIR] [--db EXPORT]
    python3 tools/facsimile_batch.py season-check DIR
    python3 tools/facsimile_batch.py shift DIR --start YYYY-MM-DD

`write` takes every live package under --out-root (default release/posts) that is not posted (no
POSTED marker, its page not in release/facsimile/posted.json), passed the lighter gate and the
platform limits, whose files still match its manifest, and whose page is not held (#409: a page
holding a copied passage is held when the author's decision quoted-<page> is not "post"; his
standing ruling, release/facsimile/rulings.json, gives "post" where the Studio, read from --db,
records no choice), in slot order (day, then notebook
order), and writes DIR (default <out-root>/batch-<first day>):

    NN_vf-NNNN.jpg   the post's one image, copied byte for byte from its package
    manifest.json    one entry per post, in order: n, set (the author releases in sets of three),
                     day, time, page, id, image, image_sha256, caption, alt, tags, and the
                     package folder relative to --out-root
    manifest.csv     the same rows, one per post (tags space-separated)
    HANDOFF.md       technical instructions for the posting agent

Posting times come only from the author's cadence, release/facsimile/cadence.json
(versforms.cadence.v1, #411): start (YYYY-MM-DD), times (HH:MM, America/New_York, in order),
per_set, source (where the author stated it) and stated (the date). The record is written only on
the author's word and ships with every value null (#253, open item 1; the 09:00 / 12:00 / 15:00
schedule proposed in the chat is not confirmed). While it is null, `time` is null and the day is
the package's slated day. When it is complete, the posts take its slots in order, set by set and
day by day: post i (from 0) is set i // per_set + 1, posted on start + i // len(times) days at
times[i % len(times)]; HANDOFF.md names the cadence's source. Captions, alt text and tags are the package's own files, unchanged; this
tool writes no text of its own into them.

`check` re-reads a batch folder from its files (and the cadence record) and exits 2 on any problem: an image missing,
changed (sha256), not 1080 x 1350 or carrying file metadata; a caption over 2,200 characters or
not ending with its tags; not exactly five tags, or a tag missing from the caption; alt text empty
or over 100 characters; the CSV disagreeing with the JSON; a set holding more than three posts
(per_set when the cadence is set); a time set while the cadence is null, or a day and time that do
not match the cadence's slot for the row; a row whose page is held for a copied passage (checked
against the repository's transcription, his standing ruling and, with --db, his quoted-<page>
decisions). `cadence` validates the record's shape (exit 2 if not).

`season` (issue #785) writes one season folder outside this repository. It takes the same ready,
unheld, unposted packages as `write` (`--fixtures` is only for a test tree, and refuses a live
package). The folder holds `posts/NN-<id>/` (the package image, caption, alt text and tags, copied
byte for byte), `plan.md` (one date per post), `sheet.html` (those files in order, local assets
only) and `digests.json` (the sha256 of each copied file). No caption or title is written: the
sheet's words are the package files. `shift` moves every scheduled date onto a new start together.
It rewrites `plan.md` and `sheet.html` only. The image, caption, alt text, tags and `digests.json`
stay byte for byte, so a date that appears inside a caption is left as the package wrote it.

The folder is private (it is never written under site/, studio/ or studio-cf/, and a season is
never written inside the repository). Nothing is posted by this tool. Exit codes: 0 done, 2 the
check found problems (or nothing was ready), 64 usage.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import io
import json
import os
import re
import shlex
import shutil
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_gate as gate  # noqa: E402
import posting_log  # noqa: E402

SET_SIZE = 3            # the author releases in sets of three (#253)
TAGS = 5                # five tags are required (#253)
POST_SIZE = (1080, 1350)
CADENCE = ROOT / "release" / "facsimile" / "cadence.json"
CADENCE_SCHEMA = "versforms.cadence.v1"
CADENCE_KEYS = ("start", "times", "per_set", "source", "stated")
FIELDS = ("n", "set", "day", "time", "page", "id", "image", "image_sha256", "caption", "alt", "tags", "package")
HANDOFF = """# Hand-off: facsimile posts

Technical instructions for the agent that posts this batch. Generated by
`tools/facsimile_batch.py`; nothing in this folder is to be rewritten.

- One post per row of `manifest.json` (or `manifest.csv`), in the order of `n`.
- Each post is a single image: `image`. Post it as it is (1080 x 1350, no cropping, no filter).
- The caption is `caption`, exactly, including its line breaks and its tags at the end.
- The alt text is `alt`, exactly.
- Posts come in sets of three (`set`). `day` is the slated day. `time` is null: the author sets
  the times. Do not post a row before the author has given its time.
- Do not add, remove or change hashtags, mentions, links or text.
- Before posting, run `python3 tools/facsimile_batch.py check <this folder> --db <Studio export>`;
  post nothing if it reports a problem.
- After a post goes up, the author records it: `python3 tools/facsimile_post.py posted --page
  <page> --date <day it went up>`.
"""

HANDOFF_NO_TIMES = """- Posts come in sets of three (`set`). `day` is the slated day. `time` is null: the author sets
  the times. Do not post a row before the author has given its time.
"""
HANDOFF_CHECK = "python3 tools/facsimile_batch.py check <this folder> --db <Studio export>"


def handoff_text(cadence: dict | None, cadence_path: Path | None = None, default_cadence: Path = CADENCE) -> str:
    """HANDOFF.md: as before when there is no cadence; with one, its times and where the author stated it."""
    if cadence is None:
        return HANDOFF
    lines = (f"- Posts come in sets of {cadence['per_set']} (`set`). `day` and `time` (America/New_York) are the\n"
             f"  author's cadence: from {cadence['start']}, at {', '.join(cadence['times'])} each day.\n"
             f"  Post each row at its day and time, in the order of `n`.\n"
             f"- Cadence source: {cadence['source']} (stated {cadence['stated']}).\n")
    text = HANDOFF.replace(HANDOFF_NO_TIMES, lines)
    if cadence_path is not None and Path(cadence_path).resolve() != Path(default_cadence).resolve():
        text = text.replace(HANDOFF_CHECK, f"{HANDOFF_CHECK} --cadence {shlex.quote(str(cadence_path))}")
    return text


class Refused(Exception):
    pass


def _iso_date(v) -> bool:
    if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return False
    try:
        dt.date.fromisoformat(v)
    except ValueError:
        return False
    return True


def cadence_problems(doc) -> list[str]:
    """Problems with a cadence record's shape: every value null, or every value present and valid."""
    if not isinstance(doc, dict):
        return ["not a JSON object"]
    out = []
    if doc.get("schema") != CADENCE_SCHEMA:
        out.append(f"schema is not {CADENCE_SCHEMA}")
    if not isinstance(doc.get("_doc"), str) or not doc["_doc"].strip():
        out.append("_doc missing")
    extra = set(doc) - {"_doc", "schema", *CADENCE_KEYS}
    if extra:
        out.append(f"unknown field(s): {', '.join(sorted(extra))}")
    missing = [k for k in CADENCE_KEYS if k not in doc]
    if missing:
        out.append(f"missing field(s): {', '.join(missing)}")
        return out
    nulls = [k for k in CADENCE_KEYS if doc[k] is None]
    if len(nulls) == len(CADENCE_KEYS):
        return out
    if nulls:
        out.append(f"partly set: {', '.join(nulls)} null (every value is null until the author gives the cadence)")
    for k in ("start", "stated"):
        if doc[k] is not None and not _iso_date(doc[k]):
            out.append(f"{k} is not a date (YYYY-MM-DD)")
    t = doc["times"]
    if t is not None:
        if not isinstance(t, list) or not t or not all(
                isinstance(x, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", x) for x in t):
            out.append("times is not a non-empty list of HH:MM")
        elif t != sorted(set(t)):
            out.append("times are not in order, or repeat")
    n = doc["per_set"]
    if n is not None and (not isinstance(n, int) or isinstance(n, bool) or n < 1):
        out.append("per_set is not a positive whole number")
    if doc["source"] is not None and (not isinstance(doc["source"], str) or not doc["source"].strip()):
        out.append("source is empty")
    return out


def load_cadence(path: Path = CADENCE) -> dict | None:
    """The author's cadence, or None while it is null. A malformed record raises ValueError."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"{path}: unreadable: {e}")
    problems = cadence_problems(doc)
    if problems:
        raise ValueError(f"{path}: " + "; ".join(problems))
    if doc["start"] is None:
        return None
    return {k: doc[k] for k in CADENCE_KEYS}


def slot(cadence: dict, i: int) -> tuple[int, str, str]:
    """(set, day, time) of post i (from 0): the cadence's slots in order, set by set, day by day."""
    times = cadence["times"]
    day = dt.date.fromisoformat(cadence["start"]) + dt.timedelta(days=i // len(times))
    return i // cadence["per_set"] + 1, day.isoformat(), times[i % len(times)]


def check_record(root: Path) -> list[str]:
    """tools/check.py step: the cadence record exists and has the right shape."""
    path = Path(root) / "release" / "facsimile" / "cadence.json"
    if not path.is_file():
        return [f"{path.relative_to(root)} missing"]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        return [f"cadence.json unreadable: {e}"]
    return [f"cadence.json: {p}" for p in cadence_problems(doc)]


def ready_packages(root: Path, out_root: Path, db: Path | None = None) -> list[dict]:
    """Live, unposted packages that passed the gate and the limits, are unaltered and whose page is not
    held (#409), in slot order."""
    import facsimile_post as fp
    posted = fp.posted_pages(root)
    inp = fp.Inputs(root, db)
    order = {pid: i for i, pid in enumerate(inp.order)}
    packages = posting_log.packages(out_root)
    marked = {p["page"] for p in packages if p["posted"]}
    out = []
    for p in packages:
        if p["retired"] or p["posted"] or p["page"] in posted or p["page"] in marked:
            continue
        if p["gate"] != "pass" or posting_log.altered_files(p["dir"]):
            continue
        if p["page"] not in order or posting_log._iso_day(p["date"]) is None:
            continue
        if fp.quoted_hold(inp, p["page"]) is not None:
            continue
        out.append(p)
    return sorted(out, key=lambda p: (p["date"], order[p["page"]], p["rel"]))


def _row_csv(row: dict) -> dict:
    return {k: (" ".join(row[k]) if k == "tags" else "" if row[k] is None else row[k]) for k in FIELDS}


def csv_text(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow(_row_csv(r))
    return buf.getvalue()


def write(root: Path, out_root: Path, out: Path | None = None, count: int | None = None,
          cadence_path: Path | None = None, db: Path | None = None) -> dict:
    out_root = Path(out_root)
    default_cadence = Path(root) / "release" / "facsimile" / "cadence.json"
    cadence_path = Path(cadence_path) if cadence_path is not None else default_cadence
    try:
        cadence = load_cadence(cadence_path)
    except ValueError as e:
        raise Refused(f"the cadence record is malformed: {e}")
    pkgs = ready_packages(root, out_root, db)
    if count is not None:
        if count < 1:
            raise Refused("--count must be at least 1")
        pkgs = pkgs[:count]
    if not pkgs:
        raise Refused(f"no package under {out_root} is ready (built, unposted, gate and limits pass, unaltered, "
                      "not held)")
    out = Path(out) if out is not None else out_root / f"batch-{pkgs[0]['date']}"
    try:
        posting_log.refuse_public_path(out, root)
    except ValueError as e:
        raise Refused(str(e).replace("the dashboard is private", "the batch is private"))
    # every package under out_root, not only the --count selection: the folder is removed whole below
    source_dirs = [Path(p["dir"]).resolve() for p in posting_log.packages(out_root)]
    resolved_out = out.resolve()
    if any(resolved_out == d or resolved_out in d.parents or d in resolved_out.parents for d in source_dirs):
        raise Refused(f"{out} overlaps a source package; refusing to overwrite it")
    if out.exists():
        manifest = out / "manifest.json"
        try:
            existing = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Refused(f"{out} exists and is not a batch folder; refusing to overwrite it")
        if not isinstance(existing, dict) or "posts" not in existing or "count" not in existing or "set_size" not in existing:
            raise Refused(f"{out} exists and is not a batch folder; refusing to overwrite it")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    rows = []
    for i, p in enumerate(pkgs):
        d = Path(p["dir"])
        slides = sorted(x for x in d.glob("vf-*_*.jpg"))
        if len(slides) != 1:
            raise Refused(f"{p['rel']}: {len(slides)} slides; a post is one image (#253)")
        image = f"{i + 1:02d}_{p['id']}.jpg"
        shutil.copyfile(slides[0], out / image)
        if cadence is None:
            set_no, day, time = i // SET_SIZE + 1, p["date"], None
        else:
            set_no, day, time = slot(cadence, i)
        rows.append({
            "n": i + 1, "set": set_no, "day": day, "time": time, "page": p["page"], "id": p["id"],
            "image": image, "image_sha256": posting_log.sha256_file(out / image),
            "caption": (d / "caption.txt").read_text(encoding="utf-8"),
            "alt": (d / "alt.txt").read_text(encoding="utf-8").strip().split(": ", 1)[-1],
            "tags": (d / "tags.txt").read_text(encoding="utf-8").split(), "package": p["rel"],
        })
    if cadence is None:
        doc = {"_doc": "Facsimile posts handed off as one batch (tools/facsimile_batch.py, #253). time is null until "
                       "the author sets it.", "count": len(rows), "set_size": SET_SIZE, "posts": rows}
    else:
        doc = {"_doc": "Facsimile posts handed off as one batch (tools/facsimile_batch.py, #253). day and time "
                       "(America/New_York) are the author's cadence (release/facsimile/cadence.json, #411).",
               "count": len(rows), "set_size": cadence["per_set"], "cadence": cadence, "posts": rows}
    (out / "manifest.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "manifest.csv").write_text(csv_text(rows), encoding="utf-8")
    (out / "HANDOFF.md").write_text(handoff_text(cadence, cadence_path, default_cadence), encoding="utf-8")
    return {"dir": str(out), "count": len(rows), "problems": check(out, cadence_path, db, root)}


def held_rows(rows: list, db: Path | None, root: Path) -> list[str]:
    """A problem for each row whose page holds a copied passage the author has not cleared (#409)."""
    import facsimile_post as fp
    inp = fp.Inputs(root, db)
    out = []
    for i, r in enumerate(rows):
        pid = r.get("page") if isinstance(r, dict) else None
        if not isinstance(pid, str) or pid not in inp.pages:
            continue
        held = fp.quoted_hold(inp, pid)
        if held is not None:
            out.append(f"post {i + 1}: {pid}: {fp.quoted_reason(held)}"
                       + ("" if db is not None else "; check with --db to read the author's quoted-<page> decision"))
    return out


def check(out: Path, cadence_path: Path | None = None, db: Path | None = None, root: Path = ROOT) -> list[str]:
    """Problems with a batch folder: its files, the cadence record, and the holds on its pages (#409)
    read from the repository at root and, with db, the author's decisions (an empty list when ready)."""
    out = Path(out)
    problems = []
    try:
        cadence = load_cadence(CADENCE if cadence_path is None else cadence_path)
    except ValueError as e:
        cadence = None
        problems.append(f"the cadence record is malformed: {e}")
    set_size = SET_SIZE if cadence is None else cadence["per_set"]
    try:
        doc = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        rows = doc["posts"]
        assert isinstance(rows, list)
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as e:
        return problems + [f"manifest.json unreadable: {e}"]
    if doc.get("count") != len(rows):
        problems.append("manifest.json: count does not match the posts")
    sets: dict = {}
    for i, r in enumerate(rows):
        where = f"post {i + 1}"
        if not isinstance(r, dict) or tuple(r) != FIELDS:
            problems.append(f"{where}: fields are not {', '.join(FIELDS)}")
            continue
        if r["n"] != i + 1:
            problems.append(f"{where}: n is {r['n']}")
        sets[r["set"]] = sets.get(r["set"], 0) + 1
        if cadence is None:
            if r["time"] is not None:
                problems.append(f"{where}: time is set ({r['time']}); times are the author's")
        else:
            want = slot(cadence, i)
            if (r["set"], r["day"], r["time"]) != want:
                got_time = "null" if r["time"] is None else r["time"]
                problems.append(f"{where}: set {r['set']}, {r['day']} {got_time} does not match the cadence "
                                f"(set {want[0]}, {want[1]} {want[2]})")
        img = out / str(r["image"])
        if not img.is_file():
            problems.append(f"{where}: {r['image']} missing")
        else:
            if posting_log.sha256_file(img) != r["image_sha256"]:
                problems.append(f"{where}: {r['image']} changed (sha256 differs)")
            ok, why = gate.check_slide_size([img], POST_SIZE)
            if not ok:
                problems.append(f"{where}: {why}")
            ok, why = gate.check_metadata([img])
            if not ok:
                problems.append(f"{where}: {why}")
        cap, tags = r["caption"], r["tags"]
        if not isinstance(cap, str) or not isinstance(tags, list):
            problems.append(f"{where}: caption or tags malformed")
            continue
        if len(cap) > gate.CAPTION_MAX:
            problems.append(f"{where}: caption of {len(cap)} characters (at most {gate.CAPTION_MAX})")
        if len(tags) != TAGS:
            problems.append(f"{where}: {len(tags)} tags ({TAGS} are required)")
        ok, why = gate.check_tag_count([], cap)
        if not ok:
            problems.append(f"{where}: {why}")
        if not cap.rstrip().endswith(" ".join(tags)):
            problems.append(f"{where}: the caption does not end with its tags")
        if gate.FORBIDDEN_TAGS & {t.lower() for t in tags}:
            problems.append(f"{where}: a forbidden tag")
        alt = r["alt"]
        if not isinstance(alt, str) or not alt.strip():
            problems.append(f"{where}: no alt text")
        elif len(alt) > gate.ALT_MAX:
            problems.append(f"{where}: alt text of {len(alt)} characters (at most {gate.ALT_MAX})")
    for s, n in sorted(sets.items()):
        if n > set_size:
            problems.append(f"set {s}: {n} posts (a set is at most {set_size})")
    try:
        if (out / "manifest.csv").read_text(encoding="utf-8") != csv_text([r for r in rows if isinstance(r, dict)]):
            problems.append("manifest.csv does not match manifest.json")
    except (OSError, KeyError):
        problems.append("manifest.csv missing or unreadable")
    if not (out / "HANDOFF.md").is_file():
        problems.append("HANDOFF.md missing")
    problems += held_rows(rows, db, root)
    return problems


def _outside_repo(out: Path, root: Path) -> None:
    """A season is private and lives outside the repository."""
    try:
        posting_log.refuse_public_path(out, root)
    except ValueError as e:
        raise Refused(str(e).replace("the dashboard is private", "a season is private"))
    resolved = Path(out).resolve()
    root_r = Path(root).resolve()
    if resolved == root_r or root_r in resolved.parents:
        raise Refused(f"{out} is inside the repository; a season is written outside it")


def _one_slide(d: Path) -> Path:
    slides = [p for p in Path(d).iterdir() if p.is_file() and p.suffix.lower() == ".jpg"]
    if len(slides) != 1:
        raise Refused(f"{d}: {len(slides)} images; a post is one image")
    return slides[0]


def _pkg_id(p: dict, d: Path) -> str:
    pid = p.get("id") or d.name
    if not isinstance(pid, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,40}", pid):
        raise Refused(f"{d}: id is not a package id")
    return pid


# Files only a built package carries (facsimile_post.py writes them; POSTED marks one released).
LIVE_MARKS = ("manifest.json", "card.json", "gate.txt", "limits.txt", "POSTED")


def fixture_packages(root: Path) -> list[dict]:
    """Test packages: a folder with one image and the three text files. Not the live queue."""
    root = Path(root)
    found = []
    if not root.is_dir():
        return found
    for d in sorted(p for p in root.rglob("*") if p.is_dir()):
        if not all((d / name).is_file() for name in ("caption.txt", "alt.txt", "tags.txt")):
            continue
        slides = [p for p in d.iterdir() if p.is_file() and p.suffix.lower() == ".jpg"]
        if len(slides) != 1:
            continue
        if any((d / name).exists() for name in LIVE_MARKS):
            raise Refused("--fixtures refuses a live package")
        found.append({"dir": d, "id": d.name, "page": d.name, "rel": d.relative_to(root).as_posix()})
    return found


def plan_text(posts: list[dict], start: str, per_day: int) -> str:
    lines = [
        f"start: {start}",
        f"per_day: {per_day}",
        "",
        "| Post | Date | Package | Caption |",
        "| --- | --- | --- | --- |",
    ]
    for p in posts:
        lines.append(f"| {p['n']} | {p['day']} | {p['id']} | [Caption]({p['folder']}/caption.txt) |")
    lines.append("")
    return "\n".join(lines)


SHEET_STYLE = """
* { box-sizing: border-box; }
html, body { margin: 0; max-width: 100%; }
body { font-family: system-ui, sans-serif; }
main { width: min(390px, 100%); margin: 0 auto; padding: 12px; }
article, section { min-width: 0; max-width: 100%; }
img { display: block; width: 100%; max-width: 100%; height: auto; }
h2, h3, p, pre { overflow-wrap: anywhere; word-break: break-word; max-width: 100%; }
pre { white-space: pre-wrap; margin: 0; }
"""


def sheet_html(out: Path, posts: list[dict], start: str) -> str:
    """Contact sheet. Every word on a post comes from that post's own files."""
    parts = [
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">",
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">",
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src 'self'; style-src 'unsafe-inline'\">",
        f"<title>{html.escape(start)}</title><style>{SHEET_STYLE}</style></head><body><main>",
    ]
    current = None
    for p in posts:
        if p["day"] != current:
            if current is not None:
                parts.append("</section>")
            current = p["day"]
            parts.append(f"<section class=\"day\"><h2><time datetime=\"{p['day']}\">{p['day']}</time></h2>")
        folder = Path(out) / p["folder"]
        caption = (folder / "caption.txt").read_text(encoding="utf-8")
        alt = (folder / "alt.txt").read_text(encoding="utf-8").strip()
        src = urllib.parse.quote(f"{p['folder']}/{p['image']}")
        parts.append(
            f"<article id=\"{html.escape(p['n'] + '-' + p['id'])}\">"
            f"<h3>{html.escape(p['n'])} · {html.escape(p['id'])}</h3>"
            f"<img src=\"{html.escape(src, quote=True)}\" alt=\"{html.escape(alt, quote=True)}\">"
            f"<pre>{html.escape(caption)}</pre></article>"
        )
    if current is not None:
        parts.append("</section>")
    parts.append("</main></body></html>\n")
    return "".join(parts)


def _season_rows(pkgs: list[dict], start: str, per_day: int) -> list[dict]:
    start_d = dt.date.fromisoformat(start)
    width = max(2, len(str(len(pkgs))))
    rows = []
    for i, p in enumerate(pkgs):
        d = Path(p["dir"])
        slide = _one_slide(d)
        for name in ("caption.txt", "alt.txt", "tags.txt"):
            if not (d / name).is_file():
                raise Refused(f"{d}: {name} missing")
        pid = _pkg_id(p, d)
        n = f"{i + 1:0{width}d}"
        rows.append({
            "n": n, "id": pid, "dir": d, "image_src": slide,
            "day": (start_d + dt.timedelta(days=i // per_day)).isoformat(),
            "folder": f"posts/{n}-{pid}", "image": slide.name,
        })
    return rows


def write_season(pkgs: list[dict], out: Path, start: str, per_day: int, root: Path = ROOT) -> dict:
    """Write a season folder from packages already chosen. Copies four files per post, unchanged."""
    if not _iso_date(start):
        raise Refused("--start is not a date (YYYY-MM-DD)")
    if not isinstance(per_day, int) or isinstance(per_day, bool) or per_day < 1:
        raise Refused("--per-day must be at least 1")
    if not pkgs:
        raise Refused("no package is ready")
    out = Path(out)
    _outside_repo(out, root)
    if out.exists():
        raise Refused(f"{out} exists; refusing to overwrite a season")
    rows = _season_rows(pkgs, start, per_day)
    out.mkdir(parents=True)
    try:
        (out / "posts").mkdir()
        digests = {}
        for row in rows:
            folder = out / row["folder"]
            folder.mkdir()
            shutil.copyfile(row["image_src"], folder / row["image"])
            for name in ("caption.txt", "alt.txt", "tags.txt"):
                shutil.copyfile(row["dir"] / name, folder / name)
            for name in (row["image"], "caption.txt", "alt.txt", "tags.txt"):
                rel = f"{row['folder']}/{name}"
                digests[rel] = posting_log.sha256_file(folder / name)
        (out / "digests.json").write_text(
            json.dumps(digests, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        kept = [{k: row[k] for k in ("n", "id", "day", "folder", "image")} for row in rows]
        (out / "plan.md").write_text(plan_text(kept, start, per_day), encoding="utf-8")
        (out / "sheet.html").write_text(sheet_html(out, kept, start), encoding="utf-8")
    except Exception:
        shutil.rmtree(out, ignore_errors=True)
        raise
    return {"dir": str(out), "count": len(rows)}


def _read_plan(out: Path) -> tuple[str, int, list[dict]]:
    text = (out / "plan.md").read_text(encoding="utf-8")
    start_m = re.search(r"^start: (\d{4}-\d{2}-\d{2})$", text, re.M)
    per_m = re.search(r"^per_day: ([1-9]\d*)$", text, re.M)
    if not start_m or not per_m:
        raise Refused(f"{out}/plan.md is not a season plan")
    posts = []
    row_re = re.compile(
        r"\| (\d+) \| (\d{4}-\d{2}-\d{2}) \| ([A-Za-z0-9][A-Za-z0-9._-]*) \| "
        r"\[Caption\]\((posts/\d+-[A-Za-z0-9][A-Za-z0-9._-]*)/caption\.txt\) \|"
    )
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|") or line.startswith(("| Post |", "| --- |")):
            continue
        m = row_re.fullmatch(line)
        if not m:
            raise Refused(f"{out}/plan.md has a post row that cannot be read")
        n, day, pid, folder = m.groups()
        slides = [p for p in (out / folder).iterdir() if p.is_file() and p.suffix.lower() == ".jpg"]
        if len(slides) != 1:
            raise Refused(f"{folder}: {len(slides)} images")
        posts.append({"n": n, "id": pid, "day": day, "folder": folder, "image": slides[0].name})
    if not posts:
        raise Refused(f"{out}/plan.md has no posts")
    if posts[0]["day"] != start_m.group(1):
        raise Refused("the first post's date is not the season start")
    return start_m.group(1), int(per_m.group(1)), posts


def _verify_digests(out: Path) -> bytes:
    path = out / "digests.json"
    try:
        digests = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"{out} is not a season folder: {e}")
    if not isinstance(digests, dict) or not digests:
        raise Refused(f"{out}/digests.json has no files")
    for rel, digest in digests.items():
        file = out / rel
        if not file.is_file() or posting_log.sha256_file(file) != digest:
            raise Refused(f"{rel} does not match its digest")
    return path.read_bytes()


def _replace_together(files: dict[Path, str]) -> None:
    """Replace every file or none: stage first, and put the old text back if a replace fails."""
    before = {path: path.read_bytes() for path in files}
    staged = {path: path.with_name(path.name + ".new") for path in files}
    done = []
    try:
        for path, text in files.items():
            staged[path].write_text(text, encoding="utf-8")
        for path, tmp in staged.items():
            os.replace(tmp, path)
            done.append(path)
    except OSError as e:
        for path in done:
            path.write_bytes(before[path])
        raise Refused(f"the dates were not moved: {e}")
    finally:
        for tmp in staged.values():
            tmp.unlink(missing_ok=True)


def shift_season(out: Path, start: str) -> dict:
    """Move every scheduled date by the same number of days. Copied files stay byte for byte."""
    if not _iso_date(start):
        raise Refused("--start is not a date (YYYY-MM-DD)")
    out = Path(out)
    for name in ("plan.md", "sheet.html", "digests.json"):
        if not (out / name).is_file():
            raise Refused(f"{out} is not a season folder")
    digest_bytes = _verify_digests(out)
    old, per_day, posts = _read_plan(out)
    planned = sorted(post["folder"] for post in posts)
    stored = sorted({rel.rsplit("/", 1)[0] for rel in json.loads(digest_bytes)})
    if planned != stored:
        raise Refused(f"{out}/plan.md does not list every post once")
    copied = {rel: (out / rel).read_bytes() for rel in json.loads(digest_bytes)}
    delta = dt.date.fromisoformat(start) - dt.date.fromisoformat(old)
    for post in posts:
        post["day"] = (dt.date.fromisoformat(post["day"]) + delta).isoformat()
    _replace_together({
        out / "plan.md": plan_text(posts, start, per_day),
        out / "sheet.html": sheet_html(out, posts, start),
    })
    if (out / "digests.json").read_bytes() != digest_bytes:
        raise Refused("digests.json changed")
    for rel, blob in copied.items():
        if (out / rel).read_bytes() != blob:
            raise Refused(f"{rel} changed")
    return {"dir": str(out), "start": start, "days": delta.days}


def season_check(out: Path) -> list[str]:
    """Read a season folder and list what is wrong with it. Writes nothing; no package text is returned."""
    out = Path(out)
    for name in ("plan.md", "sheet.html", "digests.json"):
        if not (out / name).is_file():
            raise Refused(f"{out} is not a season folder: {name} missing")
    problems: list[str] = []
    try:
        digests = json.loads((out / "digests.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Refused(f"{out}/digests.json cannot be read")
    if not isinstance(digests, dict) or not digests:
        raise Refused(f"{out}/digests.json has no files")
    for rel, digest in sorted(digests.items()):
        file = out / rel
        if not file.is_file():
            problems.append(f"{rel}: missing")
        else:
            try:
                ok = posting_log.sha256_file(file) == digest
            except OSError:
                problems.append(f"{rel}: cannot be read")
                continue
            if not ok:
                problems.append(f"{rel}: does not match its digest")
    for f in sorted((out / "posts").rglob("*")) if (out / "posts").is_dir() else []:
        if f.is_file() and f.relative_to(out).as_posix() not in digests:
            problems.append(f"{f.relative_to(out).as_posix()}: has no digest")
    try:
        start, per_day, posts = _read_plan(out)
    except (Refused, OSError) as e:
        problems.append(f"plan.md: {e}")
        return list(dict.fromkeys(problems))
    except ValueError:
        problems.append("plan.md: cannot be read")
        return list(dict.fromkeys(problems))
    folders = [p["folder"] for p in posts]
    for f in sorted({f for f in folders if folders.count(f) > 1}):
        problems.append(f"plan.md: {f} is listed more than once")
    stored = {rel.rsplit("/", 1)[0] for rel in digests}
    for f in sorted(stored - set(folders)):
        problems.append(f"plan.md: {f} is not listed")
    for f in sorted(set(folders) - stored):
        problems.append(f"plan.md: {f} has no digests")
    post_dirs = (out / "posts")
    if post_dirs.is_dir():
        for d in sorted(post_dirs.iterdir()):
            if d.is_dir() and f"posts/{d.name}" not in folders:
                problems.append(f"posts/{d.name}: folder is not in plan.md")
    for post in posts:
        for name in (post["image"], "caption.txt", "alt.txt", "tags.txt"):
            if f"{post['folder']}/{name}" not in digests:
                problems.append(f"{post['folder']}/{name}: has no digest")
    if not _iso_date(start):
        problems.append("plan.md: start is not a calendar date")
        return list(dict.fromkeys(problems))
    start_d = dt.date.fromisoformat(start)
    for i, post in enumerate(posts):
        want = (start_d + dt.timedelta(days=i // per_day)).isoformat()
        if post["day"] != want:
            problems.append(f"plan.md: post {post['n']} is dated {post['day']}, expected {want}")
    try:
        if (out / "sheet.html").read_text(encoding="utf-8") != sheet_html(out, posts, start):
            problems.append("sheet.html: differs from a fresh render")
    except (OSError, ValueError):
        problems.append("sheet.html: cannot be re-rendered")
    return list(dict.fromkeys(problems))


def season(root: Path, out: Path, start: str, per_day: int, count: int,
           out_root: Path | None = None, fixtures: Path | None = None, db: Path | None = None,
           after: list[Path] | None = None) -> dict:
    """Choose `count` packages and write the season. Fixtures never stand in for a live package.
    Every package id listed in a plan of `after` (an earlier season, approved but not yet posted) is skipped (#794)."""
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise Refused("--count must be at least 1")
    if fixtures is not None:
        pkgs = fixture_packages(fixtures)
    else:
        pkgs = ready_packages(root, Path(out_root) if out_root is not None else Path(root) / "release" / "posts", db)
    skipped: set[str] = set()
    for prev in after or []:
        try:
            skipped.update(post["id"] for post in _read_plan(Path(prev))[2])
        except OSError as e:
            raise Refused(f"{prev} is not a season folder: {e.strerror or e}")
    if skipped:
        pkgs = [p for p in pkgs if _pkg_id(p, Path(p["dir"])) not in skipped]
    note = f" after skipping {len(skipped)} in --after" if after else ""
    if len(pkgs) < count:
        raise Refused(f"{len(pkgs)} package(s) ready{note}; --count asked for {count}")
    return write_season(pkgs[:count], out, start, per_day, root)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write", help="gather the ready packages into one batch folder")
    w.add_argument("--out-root", type=Path, default=ROOT / "release" / "posts")
    w.add_argument("--count", type=int, help="at most this many posts (default: every ready package)")
    w.add_argument("--out", type=Path, help="the batch folder (default <out-root>/batch-<first day>)")
    w.add_argument("--db", type=Path, help="Studio export, for the author's quoted-<page> decisions (#409)")
    w.add_argument("--cadence", type=Path, default=CADENCE, help="the cadence record (default %(default)s)")
    c = sub.add_parser("check", help="re-check a batch folder (exit 2 on a problem)")
    c.add_argument("dir", type=Path)
    c.add_argument("--db", type=Path, help="Studio export, for the author's quoted-<page> decisions (#409)")
    c.add_argument("--cadence", type=Path, default=CADENCE, help="the cadence record (default %(default)s)")
    k = sub.add_parser("cadence", help="validate the cadence record and say whether it is set (exit 2 if malformed)")
    k.add_argument("--cadence", type=Path, default=CADENCE, help="the cadence record (default %(default)s)")
    s = sub.add_parser("season", help="write one season folder outside the repository (#785)")
    s.add_argument("--start", required=True, help="first post's date (YYYY-MM-DD)")
    s.add_argument("--per-day", type=int, required=True, help="posts on each date")
    s.add_argument("--count", type=int, required=True, help="how many posts")
    s.add_argument("--out", type=Path, required=True, help="the season folder, outside the repository")
    s.add_argument("--out-root", type=Path, default=ROOT / "release" / "posts")
    s.add_argument("--after", type=Path, action="append", default=[], metavar="SEASON_DIR",
                   help="an earlier season folder; its packages are skipped (repeatable) (#794)")
    s.add_argument("--fixtures", type=Path, help="a test tree of packages; refuses a live package")
    s.add_argument("--db", type=Path, help="Studio export, for the author's quoted-<page> decisions (#409)")
    sh = sub.add_parser("shift", help="move every season date onto a new start, together (#785)")
    sh.add_argument("dir", type=Path)
    sh.add_argument("--start", required=True, help="the new first date (YYYY-MM-DD)")
    sc = sub.add_parser("season-check", help="verify a season folder's digests, plan and sheet; reads only (exit 2 on a problem)")
    sc.add_argument("dir", type=Path)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    if args.cmd == "cadence":
        try:
            cad = load_cadence(args.cadence)
        except ValueError as e:
            print(str(e))
            return 2
        if cad is None:
            print("cadence: null (no posting times until the author gives them)")
        else:
            print(f"cadence: from {cad['start']}, {', '.join(cad['times'])}, sets of {cad['per_set']}; "
                  f"source {cad['source']} (stated {cad['stated']})")
        return 0
    if args.cmd == "check":
        problems = check(args.dir, args.cadence, args.db)
        for p in problems:
            print(p)
        print("OK" if not problems else f"{len(problems)} problem(s)")
        return 2 if problems else 0
    if args.cmd == "season-check":
        try:
            problems = season_check(args.dir)
        except Refused as e:
            print(f"refused: {e}", file=sys.stderr)
            return 64
        for p in problems:
            print(p)
        return 2 if problems else 0
    if args.cmd == "shift":
        try:
            res = shift_season(args.dir, args.start)
        except Refused as e:
            print(f"refused: {e}", file=sys.stderr)
            return 64
        print(f"shifted to {res['start']} ({res['days']:+d} days) in {res['dir']}")
        return 0
    if args.cmd == "season":
        try:
            res = season(ROOT, args.out, args.start, args.per_day, args.count, args.out_root, args.fixtures, args.db, args.after)
        except Refused as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2 if "ready" in str(e) else 64
        print(f"{res['count']} post(s) in {res['dir']}")
        return 0
    try:
        res = write(ROOT, args.out_root, args.out, args.count, args.cadence, args.db)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2 if str(e).startswith("no package") else 64
    print(f"{res['count']} post(s) in {res['dir']}")
    for p in res["problems"]:
        print(p)
    return 2 if res["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
