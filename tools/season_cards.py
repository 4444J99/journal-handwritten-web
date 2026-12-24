#!/usr/bin/env python3
"""Typeset one season of private proposal cards, one notebook page per 1080 x 1350 card.

    python3 tools/season_cards.py --start 2027-01-10 [--count 93] [--skip vf-0001,vf-0002] [--out DIR]

Every line reads as it does now: the author's current correction (`reviews.current` with status
`corrected`), else the transcription (tools/uncertain_readings.current_text). A correction made
against a transcription that has since changed is not dropped in silence: the run stops and names
the line, so no card prints a reading the author has already corrected.

Pages are taken in vers.forms id order. A page with a line copied from another writer is left out
(the transcription holds only a placeholder there), and so is a page too long to fit one readable
card. Cards go out three a day; the first day holds two, after that day's earlier post.

Struck words are drawn struck, inserted words raised, uncertain words in brackets. The cards carry
the lines and nothing else. Drawing needs Node and Playwright with Chromium (tools/season_cards_draw.cjs). Nothing is posted,
scheduled or added to a queue.

DIR defaults to release/season-cards/ (git-ignored); anywhere else inside the repository is
refused. It receives cards/<id>.png and manifest.json (ids, dates, type sizes and sha256; no line
text). Printed output names ids and counts only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import uncertain_readings as ur  # noqa: E402

IGNORED_OUT = ROOT / "release" / "season-cards"
QUOTED = "[[quoted passage"
TOKEN = re.compile(r"\[\[(struck|ins): |\[\[\? ?|\]\]")  # allow-secret: a markup pattern, not a credential
CSS = """body{margin:0;background:#e9e8e4;color:#222;font:15px/1.45 -apple-system,Helvetica,sans-serif}
.plate{background:#fff;color:#111;width:1080px;height:1350px;box-sizing:border-box;padding:80px 74px;overflow:hidden}
.text{font:44px/1.55 Georgia,serif}.st{margin:0 0 1.1em}.ln{display:block;white-space:pre;min-height:1em}
s{text-decoration-thickness:2px;color:#666}.ins{vertical-align:.3em;font-size:.82em}.q{color:#666}"""
FIT = """() => {const t=document.querySelector('.text'), ls=[...t.querySelectorAll('.ln')];
  const fits=()=>t.scrollHeight<=1190 && ls.every(l=>l.scrollWidth<=932); let n=44;
  while(!fits() && n>24){n--; t.style.fontSize=n+'px'}
  if(!fits()){ls.forEach(l=>l.style.whiteSpace='pre-wrap'); while(!fits() && n>16){n--; t.style.fontSize=n+'px'}}
  return {font:n, fits:fits()}}"""


def reading(reviews: dict, line: dict) -> str:
    """The text a card prints for a line. Raises ValueError on a correction that no longer matches."""
    rv = reviews.get(line["id"])
    if isinstance(rv, dict) and rv.get("status") == "corrected":
        if rv.get("original") != (line.get("originalText") or "") or not isinstance(rv.get("text"), str):
            raise ValueError(f"{line['id']}: the correction does not match the transcription")
    return ur.current_text(reviews, line)


def render(text: str, where: str) -> str:
    """One line's HTML; ValueError (naming `where`, never the text) on unbalanced markup."""
    out, stack, pos = [], [], 0
    for m in TOKEN.finditer(text):
        out.append(html.escape(text[pos:m.start()]))
        pos = m.end()
        if m.group(1) == "struck":
            out.append("<s>")
            stack.append("</s>")
        elif m.group(1) == "ins":
            out.append('<span class="ins">')
            stack.append("</span>")
        elif m.group(0).startswith("[[?"):
            out.append('<span class="q">[')
            stack.append("?]</span>")
        elif stack:
            out.append(stack.pop())
        else:
            raise ValueError(f"{where}: unbalanced markup")
    out.append(html.escape(text[pos:]))
    result = "".join(out).replace("<s>?</s>", "<s>[?]</s>")
    result = result.replace('<span class="ins">?</span>', '<span class="ins">[?]</span>')
    if stack or "[[" in result:
        raise ValueError(f"{where}: unbalanced markup")
    return result


def season_pages(canon: dict, ids: dict, skip: frozenset = frozenset()) -> tuple[list[dict], list[str]]:
    """(pages that can be typeset, in id order; ids left out for quoted lines).

    `ids` is site/data/ids.json's "ids" table. Each page is {"id", "page", "stanzas", "notes"}.
    """
    native = {e["native"]: i for i, e in ids.items() if e.get("kind") == "page" and not e.get("forward")}
    pages = {p["id"]: p for p in canon["pages"]}
    blocks = {b["id"]: b for b in canon["blocks"]}
    lines = {ln["id"]: ln for ln in canon["lines"]}
    reviews = (canon.get("reviews") or {}).get("current") or {}
    out, quoted = [], []
    for pid in sorted((p for p in pages if p in native and native[p] not in skip), key=native.__getitem__):
        stanzas = [[(lid, reading(reviews, lines[lid])) for lid in blocks[b]["lineIds"]]
                   for b in pages[pid]["blockIds"] if blocks[b]["lineIds"]]
        if any(QUOTED in text for s in stanzas for _, text in s):
            quoted.append(native[pid])
            continue
        out.append({"id": native[pid], "page": pid, "notes": len(pages[pid].get("uncertainty") or []),
                    "stanzas": [[render(text, lid) for lid, text in s] for s in stanzas]})
    return out, quoted


def plate(entry: dict) -> str:
    body = "".join('<p class="st">' + "".join(f'<span class="ln">{h}</span>' for h in s) + "</p>"
                   for s in entry["stanzas"])
    return f'<!doctype html><meta charset="utf-8"><style>{CSS}</style><article class="plate"><div class="text">{body}</div></article>'


def slot(start: dt.date, n: int) -> tuple[dt.date, int]:
    """Day and post number (1 to 3) of the n-th card; the first day starts at its second post."""
    return start + dt.timedelta(days=(n + 1) // 3), (n + 1) % 3 + 1


def output_dir(out: str | None) -> Path:
    path = Path(out).resolve() if out else IGNORED_OUT
    if path.is_relative_to(ROOT) and not path.is_relative_to(IGNORED_OUT):
        raise ValueError("cards carry unpublished text: write them to release/season-cards/ or outside the repository")
    return path


def playwright_package(path: str | None) -> str:
    """The Node Playwright package to draw with: `path`, else the one inside the Python `playwright` package."""
    if path:
        return str(Path(path).resolve())  # require() would read a relative path against tools/
    spec = importlib.util.find_spec("playwright")
    if spec is None or spec.origin is None:
        raise ValueError("no Playwright found: pass --playwright PATH to a Node playwright or playwright-core package")
    return str(Path(spec.origin).parent / "driver" / "package")


def draw(entries: list[dict], start: dt.date, count: int, out: Path, package: str) -> tuple[list[dict], list[str]]:
    """Draw up to `count` cards. Returns (manifest rows, ids too long for one card)."""
    cards = out / "cards"
    if cards.is_symlink():
        raise ValueError(f"{cards} is a link: cards are written only into the chosen folder")
    cards.mkdir(parents=True, exist_ok=True)
    # Draw beside the earlier set and move in only a finished batch, so a failed run changes nothing.
    with tempfile.TemporaryDirectory(dir=out) as staging:
        rows, too_long = draw_into(Path(staging), entries, start, count, package)
        for row in rows:
            os.replace(Path(staging) / f"{row['id']}.png", cards / f"{row['id']}.png")
    for stale in drawn_before(out) - {row["id"] for row in rows}:
        (cards / f"{stale}.png").unlink(missing_ok=True)
    return rows, too_long


def drawn_before(out: Path) -> set[str]:
    """The ids the earlier run in `out` drew, by its manifest: the only files this tool ever removes."""
    try:
        rows = json.loads((out / "manifest.json").read_text(encoding="utf-8"))["cards"]
        return {r["id"] for r in rows if re.fullmatch(r"vf-\d+", r["id"])}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def draw_into(folder: Path, entries: list[dict], start: dt.date, count: int,
              package: str) -> tuple[list[dict], list[str]]:
    job = {"playwright": package, "out": str(folder), "count": count, "fit": FIT,
           "plates": [{"id": e["id"], "html": plate(e)} for e in entries]}
    done = subprocess.run(["node", str(ROOT / "tools" / "season_cards_draw.cjs")], input=json.dumps(job),
                          capture_output=True, text=True, timeout=600)
    if done.returncode:
        raise ValueError(done.stderr.strip() or "the cards could not be drawn")
    drawn = json.loads(done.stdout)
    by_id = {e["id"]: e for e in entries}
    rows = []
    for n, card in enumerate(drawn["cards"]):
        day, post = slot(start, n)
        rows.append({"id": card["id"], "page": by_id[card["id"]]["page"], "date": day.isoformat(), "slot": post,
                     "notes": by_id[card["id"]]["notes"], "font": card["font"],
                     "sha256": hashlib.sha256((folder / f"{card['id']}.png").read_bytes()).hexdigest()})
    return rows, drawn["tooLong"]


def positive(text: str) -> int:
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return n


def skipped(text: str) -> frozenset:
    return frozenset(filter(None, (part.strip() for part in text.split(","))))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--start", required=True, type=dt.date.fromisoformat, help="first posting day, YYYY-MM-DD")
    ap.add_argument("--count", type=positive, default=93)
    ap.add_argument("--skip", default="", help="comma-separated vers.forms ids to leave out")
    ap.add_argument("--out")
    ap.add_argument("--playwright", help="Node playwright package to draw with")
    args = ap.parse_args(argv)
    try:
        out = output_dir(args.out)
        raw = (ROOT / "source" / "canonical.json").read_bytes()
        ids = json.loads((ROOT / "site" / "data" / "ids.json").read_text(encoding="utf-8"))["ids"]
        entries, quoted = season_pages(json.loads(raw), ids, skipped(args.skip))
        rows, too_long = draw(entries, args.start, args.count, out, playwright_package(args.playwright))
    except ValueError as exc:
        print(f"season_cards: {exc}", file=sys.stderr)
        return 2
    staged = out / "manifest.json.new"
    staged.unlink(missing_ok=True)
    staged.write_text(json.dumps({
        "canonical_sha256": hashlib.sha256(raw).hexdigest(), "pages_left_out_quoted": quoted,
        "pages_left_out_too_long": too_long, "cards": rows}, indent=1) + "\n", encoding="utf-8")
    os.replace(staged, out / "manifest.json")
    print(f"{len(rows)} cards, {len(quoted)} left out as quoted, {len(too_long)} too long: {out}")
    if len(rows) < args.count:
        print(f"season_cards: only {len(rows)} of {args.count} cards could be made", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
