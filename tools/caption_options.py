#!/usr/bin/env python3
"""Caption opening-line OPTIONS for the next facsimile set (journal-handwritten-web #427).

The author decided (#253) that the caption "opens with one plain line". The record does not give his
wording, so release/facsimile/set-C.json holds a placeholder template of card values
(caption.opening, caption.opening_with_form) that he can restate. He asked to be shown options (#207:
"a bunch of options. For everything."). This tool renders the full caption.txt of each page of the
next set under several opening-line templates, side by side. Nothing is chosen: nothing writes
set-C.json, a package, the queue or the batch.

    python3 tools/caption_options.py --out DIR [--count 3] [--date YYYY-MM-DD] [--out-root POSTS] [--db EXPORT_DIR]

Pages: page 1 of the notebook order (already posted; for comparison), then the next --count pages
the facsimile queue would build, walking the notebook order with the queue's own rule
(tools/facsimile_post.py before_gate: posted, POSTED-marked under --out-root, flagged and
copied-passage pages are passed over). The lighter gate runs on a built package and is not run here,
so a page the gate would fail can appear; its caption would be the same.

Dates: a posted page carries its posting date (release/facsimile/posted.json) in entered/rev.date, as
its package did; the other pages carry --date (default: today in America/New_York).

Templates (OPTIONS below) hold field placeholders and punctuation only, never a word: any wording is
the author's. The fields are facsimile_post.opening_fields(): card values only. The caption is made
by facsimile_post.caption_text() with the template in place of the set's, so everything after the
opening line is the package's caption exactly. An option whose template names a field the page has
no value for is shown as unavailable for that page, never filled with a stand-in.

DIR receives:
    index.html     every option: its template, then each page's caption in full with its character
                   count against the platform limit (facsimile_gate.CAPTION_MAX)
    options.json   the same as data, "chosen": null

--out inside the repository is refused except under release/caption-options/ (git-ignored), and is
never under site/, studio/ or release/posts/. Printed output names ids and counts only.

Exit codes: 0 written, 64 refused (usage, --out).
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_gate as gate  # noqa: E402
import facsimile_post as fp  # noqa: E402

TOOL_VERSION = "caption-options/1"
IGNORED_OUT = ROOT / "release" / "caption-options"
FORBIDDEN_OUT = (ROOT / "site", ROOT / "studio", ROOT / "release" / "posts")

# The one table of templates. template None is the set's own (set-C.json caption.opening /
# caption.opening_with_form); "" is no opening line. Placeholders: facsimile_post.opening_fields().
OPTIONS = (
    {"key": "current", "template": None, "fields": "set-C.json caption.opening / caption.opening_with_form"},
    {"key": "none", "template": "", "fields": "no opening line: the card first"},
    {"key": "id", "template": "{id}", "fields": "object.id"},
    {"key": "place", "template": "{place}", "fields": "object.locus, first part (the notebook-order place)"},
    {"key": "written", "template": "{range}", "fields": "time.earliest, time.latest (site/data/dates.json)"},
    {"key": "class-written", "template": "{class}, {range}.", "fields": "object.class; time.earliest, time.latest"},
)
PLACEHOLDER = re.compile(r"\{([a-z]+)\}")


class Refused(Exception):
    code = 64


def literal_words(template: str) -> list[str]:
    """Letters or digits a template holds outside its placeholders (must be none)."""
    return re.findall(r"[^\W_]+", PLACEHOLDER.sub("", template))


def _inside(p: Path, parent: Path) -> bool:
    try:
        p.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def check_out(out: Path) -> None:
    for bad in FORBIDDEN_OUT:
        if _inside(out, bad):
            raise Refused(f"--out under {bad.relative_to(ROOT)}/ is never allowed")
    if _inside(out, ROOT) and not _inside(out, IGNORED_OUT):
        raise Refused("--out is inside the repository: use a folder outside it, or under release/caption-options/ (git-ignored)")


def today_ny() -> str:
    return dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def next_set(inp: fp.Inputs, count: int, out_root: Path | None = None) -> list[dict]:
    """Page 1 of the notebook order (with its posting date when posted), then the next `count` pages the
    queue would build (facsimile_post.before_gate)."""
    if count < 1:
        raise Refused("--count must be at least 1")
    posted = fp.posted_pages(inp.root)
    first = inp.order[0]
    pages = [{"page": first, "posted": posted.get(first)}]
    for pid in inp.order:
        if len(pages) > count:
            break
        if pid == first:
            continue
        if fp.before_gate(inp, pid, posted, out_root) is None:
            pages.append({"page": pid, "posted": None})
    return pages


def page_card(inp: fp.Inputs, page_id: str, date: str) -> tuple[dict, list[str]]:
    """The card and tags the page's package would carry on `date` (facsimile_post.build_card)."""
    from PIL import Image
    scan = inp.scan_path(page_id)
    if not scan.exists():
        raise Refused(f"no page scan for {page_id}")
    raw = scan.read_bytes()
    with Image.open(scan) as im:
        img = im.convert("RGB")
    card = fp.build_card(inp, page_id, date, raw, img)
    return card, fp.tags_for(inp.set, card)


def render(inp: fp.Inputs, pages: list[dict], date: str) -> dict:
    for o in OPTIONS:
        if o["template"] is not None and literal_words(o["template"]):
            raise AssertionError(f"option {o['key']}: a template holds words: {literal_words(o['template'])}")
    cards = []
    for p in pages:
        d = p["posted"] if fp._iso_day(str(p["posted"] or "")) else date
        card, tags = page_card(inp, p["page"], d)
        cards.append({**p, "id": dict(card["object"])["id"], "date": d, "card": card, "tags": tags})
    options = []
    for o in OPTIONS:
        captions = []
        for c in cards:
            try:
                text = fp.caption_text(c["card"], c["tags"], inp.set, o["template"])
            except fp.MissingField as e:
                captions.append({"page": c["page"], "id": c["id"], "unavailable": str(e)})
                continue
            captions.append({"page": c["page"], "id": c["id"], "text": text, "characters": len(text),
                             "within_limit": len(text) <= gate.CAPTION_MAX})
        template = o["template"]
        if template is None:
            cap = inp.set.get("caption") or {}
            template = {"opening": cap.get("opening"), "opening_with_form": cap.get("opening_with_form")}
        options.append({"key": o["key"], "template": template, "fields": o["fields"], "captions": captions})
    return {"tool": TOOL_VERSION, "issue": 427, "chosen": None, "caption_limit": gate.CAPTION_MAX,
            "pages": [{k: c[k] for k in ("page", "id", "posted", "date")} for c in cards], "options": options}


def sheet(doc: dict) -> str:
    esc = html.escape
    sections = []
    for o in doc["options"]:
        tpl = o["template"]
        shown = " / ".join(f"{k}: {v!r}" for k, v in tpl.items()) if isinstance(tpl, dict) else repr(tpl)
        cells = []
        for c in o["captions"]:
            if "unavailable" in c:
                cells.append(f'<div class="cap"><h3>{esc(c["id"])} {esc(c["page"])}</h3><p>unavailable: {esc(c["unavailable"])}</p></div>')
                continue
            mark = "" if c["within_limit"] else " over the limit"
            cells.append(f'<div class="cap"><h3>{esc(c["id"])} {esc(c["page"])}</h3>'
                         f'<p>{c["characters"]} / {doc["caption_limit"]} characters{mark}</p><pre>{esc(c["text"])}</pre></div>')
        sections.append(f'<section><h2>{esc(o["key"])}</h2><p>template {esc(shown)} &middot; fields {esc(o["fields"])}</p>'
                        f'<div class="caps">{"".join(cells)}</div></section>')
    pages = ", ".join(f'{p["id"]} {p["page"]}' + (f' (posted {p["posted"]})' if p["posted"] else "") for p in doc["pages"])
    return ("<!doctype html><html lang=en><meta charset=utf-8><meta name=robots content=noindex>"
            "<meta name=viewport content='width=device-width,initial-scale=1'><title>caption opening options</title>"
            "<style>body{font:14px/1.4 ui-monospace,monospace;background:#777;color:#fff;margin:16px}"
            "section{margin:0 0 32px}.caps{display:flex;gap:16px;flex-wrap:wrap}.cap{flex:1 1 300px;min-width:0}"
            "pre{white-space:pre-wrap;word-break:break-word;background:#666;padding:8px;margin:0}h3{margin:8px 0 2px}</style>"
            f"<p>Caption opening line: options only, none chosen (#427). Pages: {esc(pages)}. "
            f"Limit {doc['caption_limit']} characters.</p>" + "".join(sections) + "</html>\n")


def write(doc: dict, out: Path) -> None:
    check_out(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "options.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "index.html").write_text(sheet(doc), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True, help="output folder (outside the repository, or under release/caption-options/)")
    ap.add_argument("--count", type=int, default=3, help="pages of the next set after page 1 (default 3)")
    ap.add_argument("--date", default=None, help="date for unposted pages, YYYY-MM-DD (default today, America/New_York)")
    ap.add_argument("--out-root", type=Path, default=None, help="package folder whose POSTED markers count as posted")
    ap.add_argument("--db", type=Path, default=None, help="Studio export (author decisions: copied-passage clearances)")
    args = ap.parse_args(argv)
    try:
        date = args.date or today_ny()
        if fp._iso_day(date) is None:
            raise Refused(f"{date!r} is not a date written YYYY-MM-DD")
        check_out(args.out)
        inp = fp.Inputs(db_dir=args.db)
        doc = render(inp, next_set(inp, args.count, args.out_root), date)
        write(doc, args.out)
    except (Refused, fp.Refused) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    for o in doc["options"]:
        print(o["key"].ljust(14) + "  ".join(f'{c["id"]} ' + (f'{c["characters"]}' if "text" in c else "unavailable")
                                            for c in o["captions"]))
    print(f"wrote {args.out / 'index.html'} and options.json; chosen: none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
