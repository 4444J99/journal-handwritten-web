#!/usr/bin/env python3
"""Build the typeset edition: a publication page beside the facsimile (journal-handwritten-web #220).

    python3 tools/build_edition.py                # dry run: which pieces get an edition, and why not
    python3 tools/build_edition.py --write        # write site/edition/<piece>.html, remove stale ones
    python3 tools/build_edition.py --check        # exit 1 when site/edition/ differs from a fresh build
    python3 tools/build_edition.py --out DIR      # write the edition pages to DIR instead
    python3 tools/build_edition.py --cards FILE   # write the reader's facsimile index to FILE instead

--write and --check also cover the reader's facsimile index, site/data/cards.json (#251): every
notebook page with a facsimile package (the lighter gate's record checks that need no Studio
export), its scan, the editions on it and its catalogue card rows, as text.

A piece gets an edition only when every line of its top version (the version the reader opens
first, `top` in site/data/j.json) carries an author review in source/canonical.json that still
matches the line it was made against: 'confirmed' (the line stands as read) or 'corrected' with
the author's text. One unreviewed, stale or unresolved line (an illegible mark, a guess, a
quotation placeholder) and the piece gets no edition at all. A piece the reader withholds
(any pool other than 'series' or unsorted in site/data/pools.json) gets none either.

The page is generated only from those readings: one line of the manuscript is one line of the
edition, one block (stanza) is one stanza, leading spaces and struck or inserted words are kept
as the author's reading has them. Nothing is added to the text. Beneath it, hidden until tapped,
sit the facsimile (the page scan, and a link to that page in the reader) and the catalogue card
of each page, built by tools/facsimile_post.py's build_card from the same record. The card's
`entered` and `rev.date` are the page's current posting day in release/facsimile/posted.json
(as corrected, or the day of its re-post; tools/release_list.py), or null when the page has not
been posted or is withdrawn. A withdrawn page is left out of the reader's facsimile index. Every label is a plain functional word.

Deterministic: the same inputs give the same bytes (no clock, no environment). A print
stylesheet prints the text alone. See docs/edition.md.

Exit codes: 0 done (or --check matched), 1 --check found a difference, 2 the inputs disagree
(the reader's accepted reading for a line is not the author's reviewed reading), 64 usage error.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402
import release_list  # noqa: E402

TOOL_VERSION = "build-edition/1"
OUT_DIR = ROOT / "site" / "edition"


class Disagree(Exception):
    pass


# ------------------------------------------------------------------ the transcript markup (site/index.html parse())

def parse(s: str) -> list[dict]:
    """The reader's own markup parser, line for line: [[struck: ..]], [[ins: ..]], [[?]], [[? guess]],
    [[quoted passage: ..]]; an unclosed [[ stays literal text."""
    out, i, buf = [], 0, ""
    while i < len(s):
        if s.startswith("[[", i):
            j, d = i + 2, 1
            while j < len(s) and d > 0:
                if s.startswith("[[", j):
                    d += 1
                    j += 2
                elif s.startswith("]]", j):
                    d -= 1
                    if d == 0:
                        break
                    j += 2
                else:
                    j += 1
            if d != 0:
                buf += s[i:]
                break
            if buf:
                out.append({"t": "x", "s": buf})
                buf = ""
            inner = s[i + 2:j]
            m = re.match(r"^struck:\s?([\s\S]*)$", inner)
            # [[struck: ?]] / [[ins: ?]]: an illegible struck or inserted passage (docs/uncertain-readings.md)
            if m:
                out.append({"t": "st", "c": [{"t": "ill"}] if m.group(1) == "?" else parse(m.group(1))})
            elif (m := re.match(r"^ins:\s?([\s\S]*)$", inner)):
                out.append({"t": "in", "c": [{"t": "ill"}] if m.group(1) == "?" else parse(m.group(1))})
            elif inner.strip() == "?":
                out.append({"t": "ill"})
            elif (m := re.match(r"^\?\s+([\s\S]*)$", inner)):
                out.append({"t": "gs", "c": parse(m.group(1))})
            elif re.match(r"^quoted passage:", inner):
                out.append({"t": "q"})
            else:
                out.append({"t": "x", "s": inner})
            i = j + 2
        else:
            buf += s[i]
            i += 1
    if buf:
        out.append({"t": "x", "s": buf})
    return out


def unresolved(nodes: list[dict]) -> str | None:
    """The first mark an edition cannot print as a settled reading, or None."""
    for n in nodes:
        if n["t"] == "ill":
            return "an illegible mark"
        if n["t"] == "gs":
            return "an uncertain reading"
        if n["t"] == "q":
            return "a quotation placeholder"
        if "c" in n:
            r = unresolved(n["c"])
            if r:
                return r
    return None


def render_nodes(nodes: list[dict]) -> str:
    h = ""
    for n in nodes:
        if n["t"] == "x":
            h += html.escape(n["s"], quote=False)
        elif n["t"] == "st":
            h += "<del>" + render_nodes(n["c"]) + "</del>"
        elif n["t"] == "in":
            h += "<ins>" + render_nodes(n["c"]) + "</ins>"
    return h


# ------------------------------------------------------------------ inputs

class Data:
    def __init__(self, root: Path = ROOT):
        self.root = Path(root)
        self.j = json.loads((self.root / "site" / "data" / "j.json").read_text(encoding="utf-8"))
        self.pages = {p["id"]: p for p in self.j["pages"]}
        self.accepted = self.j.get("acceptedReadings") or {}
        pools_path = self.root / "site" / "data" / "pools.json"
        self.pools = (json.loads(pools_path.read_text(encoding="utf-8")).get("pools") or {}) if pools_path.exists() else {}
        # the release list as it stands: pages up now with their current posting day, and pages withdrawn
        listed = release_list.load(self.root)
        self.posted = release_list.current(listed)
        self.withdrawn = release_list.withdrawn(listed)
        self.inp = fp.Inputs(self.root)  # canonical source, review list, set values: the card's inputs
        self.reviews = self.inp.reviews
        self.cards: dict[str, dict] = {}

    def pool(self, pid: str) -> str:
        e = self.pools.get(pid)
        if e is None:
            return "unsorted"
        return e["pool"] if isinstance(e.get("pool"), str) else "unknown"


def line_id(page: dict, bi: int, li: int) -> str:
    ids = page["B"][bi].get("lineIds")
    return ids[li] if isinstance(ids, list) and li < len(ids) and ids[li] else f"{page['id']}-{bi}-{li}"


def reading(data: Data, page: dict, bi: int, li: int) -> tuple[str | None, str]:
    """(text, why) — the author's reading of one line, or (None, the reason there is none)."""
    lid = line_id(page, bi, li)
    raw = page["B"][bi]["L"][li]
    rv = data.reviews.get(lid)
    if not isinstance(rv, dict):
        return None, f"{lid} has no author review"
    if rv.get("original") != raw:
        return None, f"{lid} was reviewed against another reading of the line"
    if rv.get("status") == "corrected" and isinstance(rv.get("text"), str):
        text = rv["text"]
    elif rv.get("status") == "confirmed":
        text = raw
    else:
        return None, f"{lid} review is neither confirmed nor corrected"
    acc = data.accepted.get(lid)
    if isinstance(acc, str) and acc != text:
        raise Disagree(f"{lid}: the reader's accepted reading is not the author's reviewed reading")
    why = unresolved(parse(text))
    if why:
        return None, f"{lid} holds {why}"
    return text, ""


def edition_of(data: Data, piece: dict) -> tuple[dict | None, str]:
    """(edition, '') or (None, the first reason the piece gets none)."""
    pid = piece["id"]
    pool = data.pool(pid)
    if pool not in ("series", "unsorted"):
        return None, f"withheld by the reader (pool {pool})"
    top = piece.get("top")
    if not isinstance(top, int) or not 0 <= top < len(piece.get("V", [])):
        return None, "no top version"
    v = piece["V"][top]
    if v.get("s") != "j" or not v.get("P"):
        return None, "the top version is not on a notebook page"
    stanzas, pages = [], []
    for page_id, blocks in v["P"]:
        page = data.pages.get(page_id)
        if page is None:
            return None, f"page {page_id} is not in the reader data"
        pages.append(page_id)
        for bi in blocks:
            if not 0 <= bi < len(page["B"]):
                return None, f"{page_id} has no block {bi}"
            b = page["B"][bi]
            if b.get("t") == 4:
                return None, f"{page_id} block {bi} is a quotation block (withheld)"
            lines = []
            for li in range(len(b["L"])):
                text, why = reading(data, page, bi, li)
                if text is None:
                    return None, why
                lines.append({"id": line_id(page, bi, li), "text": text})
            if lines:
                stanzas.append(lines)
    if not stanzas:
        return None, "the top version has no lines"
    return {"piece": pid, "version": v["id"], "pages": pages, "stanzas": stanzas}, ""


def page_card(data: Data, page_id: str) -> dict:
    """The displayed catalogue card of a page: {domain: [(key, value), ...]}, exactly build_card's rows."""
    if page_id not in data.cards:
        scan = data.root / "site" / "img" / "p" / f"{page_id}.jpg"
        raw = scan.read_bytes()
        with Image.open(scan) as img:
            img.load()
            card = fp.build_card(data.inp, page_id, data.posted.get(page_id), raw, img)
        data.cards[page_id] = {d: card[d] for d in fp.DOMAINS}
    return data.cards[page_id]


def card_text(data: Data, page_id: str) -> str:
    card = page_card(data, page_id)
    return "\n\n".join("\n".join(f"{k}  {val}" for k, val in card[d]) for d in fp.DOMAINS)


# ------------------------------------------------------------------ the page

CSS = """
:root{--paper:#fbfaf7;--ink:#1b1b1b;--mute:#6b6862;--rule:#dedbd3;--card-bg:#0e0e0e;--card-ink:#f0f0f0}
@media (prefers-color-scheme:dark){:root{--paper:#141413;--ink:#e9e7e1;--mute:#86837c;--rule:#33322f}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font-family:"Iowan Old Style","Palatino Linotype",Palatino,"Book Antiqua",Georgia,"Times New Roman",serif;font-size:clamp(17px,2.4vw,20px);line-height:1.5}
main{max-width:34em;margin:0 auto;padding:12vh 16px 10vh}
.text{margin:0 auto;width:fit-content;max-width:100%}
.stanza{margin:0 0 1.5em}
.line{white-space:pre-wrap;padding-left:2em;text-indent:-2em;overflow-wrap:anywhere}
del{text-decoration:line-through;text-decoration-thickness:1px}
ins{text-decoration:none;vertical-align:.35em;font-size:.82em}
.more{margin-top:14vh;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:13px;color:var(--mute)}
details{border-top:1px solid var(--rule);padding:.6em 0}
summary{cursor:pointer;list-style:none;padding:.4em 0;width:fit-content}
summary::-webkit-details-marker{display:none}
summary:focus-visible{outline:1px solid var(--mute);outline-offset:3px}
.scan{display:block;max-width:100%;height:auto;margin:1em 0}
.more a{color:var(--mute)}
.card{background:var(--card-bg);color:var(--card-ink);padding:24px;margin:1em 0;white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;line-height:1.6}
@media print{
 @page{margin:22mm 20mm}
 :root{--paper:#fff;--ink:#000}
 body{font-size:11.5pt;line-height:1.45}
 main{padding:0;max-width:none}
 .stanza{break-inside:avoid}
 .more{display:none}
}
""".strip()


def render(data: Data, ed: dict) -> str:
    pid = ed["piece"]
    out = ["<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           '<meta name="robots" content="noindex">',
           f'<meta name="generator" content="{TOOL_VERSION}">',
           f"<title>{html.escape(pid)} edition</title>",
           f"<style>\n{CSS}\n</style>", "</head>", "<body>", "<main>",
           f'<article class="text" data-piece="{html.escape(pid)}" data-version="{html.escape(ed["version"])}">']
    for st in ed["stanzas"]:
        out.append('<div class="stanza">')
        for ln in st:
            out.append(f'<div class="line" id="{html.escape(ln["id"])}">{render_nodes(parse(ln["text"]))}</div>')
        out.append("</div>")
    out.append("</article>")
    out.append('<div class="more">')
    out.append("<details><summary>facsimile</summary>")
    for page_id in ed["pages"]:
        page = data.pages[page_id]
        img_rel = f"../img/i/{page_id}.jpg"
        with Image.open(data.root / "site" / "img" / "i" / f"{page_id}.jpg") as im:
            w, h = im.size
        alt = f"scan of a handwritten notebook page, {data.inp.vf(page_id)}"
        out.append(f'<img class="scan" src="{img_rel}" width="{w}" height="{h}" loading="lazy" alt="{html.escape(alt)}">')
        out.append(f'<a href="../index.html#read-{html.escape(page["id"])}">reader</a>')
    out.append("</details>")
    out.append("<details><summary>card</summary>")
    for page_id in ed["pages"]:
        out.append(f'<pre class="card">{html.escape(card_text(data, page_id), quote=False)}</pre>')
    out.append("</details>")
    out.append("</div>")
    out += ["</main>", "</body>", "</html>"]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ build

def build(root: Path = ROOT) -> tuple[dict[str, str], dict[str, str]]:
    """-> ({file name: html} for every piece with an edition, {piece id: reason} for every piece without)."""
    files, skipped, _ = build_all(root)
    return files, skipped


def build_all(root: Path = ROOT) -> tuple[dict[str, str], dict[str, str], str]:
    """build(), plus the reader's facsimile index (site/data/cards.json) as text."""
    data = Data(root)
    files, skipped, editions = {}, {}, {}
    for piece in data.j["pieces"]:
        ed, why = edition_of(data, piece)
        if ed is None:
            skipped[piece["id"]] = why
        else:
            files[f"{piece['id']}.html"] = render(data, ed)
            editions[piece["id"]] = ed
    return files, skipped, cards_text(facsimile_index(data, editions))


# ------------------------------------------------------------------ the reader's facsimile index (#251)

def facsimile_pages(data: Data) -> list[str]:
    """Notebook pages, in notebook order, that have a facsimile package on the repository record: the
    lighter gate's checks that need no Studio export (tools/facsimile_gate.py check_exposure and
    check_people, with the reader's pools and no author decisions, so a flagged page stays held unless
    it is up now: the author posted it, so its scan is already public and its card is shown with it). A page
    the author withdrew (tools/release_list.py) is left out until its re-post is recorded."""
    out = []
    digests = {}
    for page_id in data.inp.order:
        scan = data.inp.scan_path(page_id)
        if scan.exists():
            digests.setdefault(fp.sha256_bytes(scan.read_bytes()), []).append(page_id)
    for page_id in data.inp.order:
        if page_id not in data.pages or not (data.root / "site" / "img" / "i" / f"{page_id}.jpg").exists():
            continue
        if page_id in data.withdrawn:
            continue
        scan = data.inp.scan_path(page_id)
        if not scan.exists():
            continue
        same = [p for p in digests[fp.sha256_bytes(scan.read_bytes())] if p != page_id]
        pools = {it["id"]: data.pool(it["id"]) for it in data.inp.items_on(page_id)}
        if not fp.gate.check_exposure(data.inp.pages[page_id], same, pools)[0]:
            continue
        if page_id not in data.posted and not fp.gate.check_people(page_id, data.inp.flagged, {})[0]:
            continue
        out.append(page_id)
    return out


def facsimile_index(data: Data, editions: dict[str, dict]) -> dict:
    """{page id: entry} in notebook order. An entry holds the page's permanent id, its reader scan, the
    machine alt text, the editions whose top version sits on the page, and the displayed card rows."""
    on_page: dict[str, list[str]] = {}
    for pid, ed in editions.items():
        for page_id in ed["pages"]:
            on_page.setdefault(page_id, []).append(pid)
    pages = {}
    for page_id in facsimile_pages(data):
        with Image.open(data.root / "site" / "img" / "i" / f"{page_id}.jpg") as im:
            w, h = im.size
        vf = data.inp.vf(page_id)
        card = page_card(data, page_id)
        pages[page_id] = {
            "id": vf,
            "scan": {"src": f"img/i/{page_id}.jpg", "width": w, "height": h},
            "alt": f"scan of a handwritten notebook page, {vf}",
            "editions": [{"piece": pid, "href": f"edition/{pid}.html"} for pid in sorted(on_page.get(page_id, []))],
            "card": [{"domain": d, "rows": [[k, v] for k, v in card[d]]} for d in fp.DOMAINS],
        }
    return pages


CARDS_DOC = ("The reader's facsimile view (issue #251): for every notebook page with a facsimile package, its scan, "
             "the typeset editions on it and its catalogue card as text. Built by tools/build_edition.py --write; "
             "do not edit by hand.")


def cards_text(pages: dict) -> str:
    head = json.dumps({"_doc": CARDS_DOC, "generator": TOOL_VERSION}, ensure_ascii=False)[:-1]
    body = ",\n".join(json.dumps(k, ensure_ascii=False) + ":" + json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                      for k, v in pages.items())
    return head + ',"pages":{\n' + body + "\n}}\n"


def on_disk(out: Path) -> dict[str, str]:
    if not out.is_dir():
        return {}
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(out.iterdir()) if p.is_file() and p.suffix == ".html"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true", help="write the edition pages and remove stale ones")
    g.add_argument("--check", action="store_true", help="exit 1 when the edition pages on disk differ from a fresh build")
    ap.add_argument("--root", type=Path, default=ROOT, help="repository root to read (default: this checkout)")
    ap.add_argument("--out", type=Path, help="edition directory (default: <root>/site/edition)")
    ap.add_argument("--cards", type=Path, help="facsimile index for the reader (default: <root>/site/data/cards.json; "
                                               "with --out and no --cards it is not written)")
    ap.add_argument("--verbose", action="store_true", help="list every piece without an edition and why")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 64 if e.code else 0
    out = a.out or (a.root / "site" / "edition")
    cards = a.cards or (None if a.out else a.root / "site" / "data" / "cards.json")
    try:
        files, skipped, cards_body = build_all(a.root)
    except Disagree as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(f"editions: {len(files)} ({', '.join(sorted(n[:-5] for n in files)) or 'none'}); "
          f"no edition: {len(skipped)} pieces; facsimile pages: {cards_body.count(chr(10)) - 2}")
    if a.verbose:
        for pid, why in skipped.items():
            print(f"  {pid}: {why}")
    if a.check:
        have = on_disk(out)
        diff = sorted(set(have) ^ set(files)) + sorted(n for n in files if n in have and have[n] != files[n])
        if cards is not None and (not cards.is_file() or cards.read_text(encoding="utf-8") != cards_body):
            diff.append(str(cards.relative_to(a.root)) if cards.is_relative_to(a.root) else str(cards))
        for n in diff:
            print(f"DIFFERS  {n}")
        print("edition: up to date" if not diff else f"edition: {len(diff)} file(s) differ (run --write)")
        return 1 if diff else 0
    if a.write or a.out:
        out.mkdir(parents=True, exist_ok=True)
        for n in sorted(set(on_disk(out)) - set(files)):
            (out / n).unlink()
            print(f"removed  {n}")
        for n, text in files.items():
            (out / n).write_text(text, encoding="utf-8")
            print(f"wrote    {n}")
        if cards is not None:
            cards.parent.mkdir(parents=True, exist_ok=True)
            cards.write_text(cards_body, encoding="utf-8")
            print(f"wrote    {cards.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
