#!/usr/bin/env python3
"""Short links and the link-in-bio index of the released pieces (journal-handwritten-web #316).

    python3 tools/short_links.py OUT_DIR [--base-url URL] [--root REPO]   # (re)write them into a public build

Each Instagram post needs one short address that opens that exact piece in the reader, and the
account needs one profile link that lists what has been released. tools/build_public.py calls
write() for every non-empty public build, right after tools/feeds.py, so both are rebuilt with
the site they point into and are never older than it. They are made from the same records as the
feed (feeds.entries: the build's own data/j.json and data/cards.json, the registry of permanent
identifiers and the recorded release dates), so nothing appears here that the public build does
not already carry, and nothing unreleased can appear:

  - short link  <base>/<short>/ for every released piece, where <short> is the piece's permanent
                identifier without its "vf-" prefix (vf-p001 -> /p001/). The identifier never
                changes (docs/contracts/permanent-ids.md), so the short link printed under a post
                keeps working. <short>/index.html sends the browser on to the piece's reader
                address, /#piece/<piece>/<version> (the registry's address for the piece, the
                version the reader opens first), with a meta refresh and a plain link;
  - index       <base>/links/ (links/index.html): every released piece, newest release first
                (pieces released the same day, and then the undated ones, keep the build's
                order). Each row is the piece's short link. Its face is the small scan of the
                piece's first page when that scan is already in this build and the page is not
                visibility-flagged (studio/data/review.json); otherwise the permanent identifier.
                The catalogue-card fields (as feed.xml carries them) and the release date sit
                under the identifier and stay closed until tapped.

The pages carry the noindex robots tag (the build's _headers covers them too) and no words that are
not the records' own: identifiers, card fields, dates and addresses. Output is deterministic: the
same inputs give the same bytes. Nothing is written for an empty release.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import feeds  # noqa: E402

INDEX_DIR = "links"
TITLE = "versforms"
NOINDEX_META = '<meta name="robots" content="noindex">'
REVIEW = Path("studio") / "data" / "review.json"
SHORT_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
# top-level names a public build already uses (tools/build_public.py); a short link never takes one
RESERVED = {"index.html", "_headers", "_redirects", "data", "img", "fonts", "feed.xml", "sitemap.xml",
            "icons", "sw.js", "404.html", "manifest.webmanifest", INDEX_DIR, "id"}


class LinkError(ValueError):
    pass


def short_name(vf: str) -> str:
    """The short-link name of a permanent identifier: vf-p001 -> p001."""
    if not isinstance(vf, str) or not vf.startswith("vf-"):
        raise LinkError(f"not a permanent identifier: {vf!r}")
    name = vf[3:]
    if not SHORT_RE.match(name) or name in RESERVED or "." in name:
        raise LinkError(f"{vf}: {name!r} cannot be a short link (it must be lower-case letters, digits and "
                        f"hyphens, and not one of {sorted(RESERVED)})")
    return name


def flagged_pages(root: Path) -> set[str]:
    """Pages listed as visibility-flagged in studio/data/review.json (none when there is no such file)."""
    path = Path(root) / REVIEW
    if not path.is_file():
        return set()
    doc = json.loads(path.read_text(encoding="utf-8"))
    return {f.get("page") for f in doc.get("flagged") or [] if isinstance(f, dict) and f.get("page")}


def first_page(pub: dict, piece: str) -> str | None:
    """The first page of the version the reader opens first, when the build carries it."""
    page_ids = {p["id"] for p in pub.get("pages") or []}
    for pc in pub.get("pieces") or []:
        if pc["id"] == piece:
            for pg, _blocks in (pc["V"][pc["top"]].get("P") or []):
                if pg in page_ids:
                    return pg
    return None


def records(out: Path, pub: dict, items: list[dict], flagged: set[str], cards: dict) -> list[dict]:
    """One row per released piece, newest release first, with its short name and its thumbnail (or None)."""
    rows, seen = [], {}
    for e in items:
        name = short_name(e["vf"])
        if name in seen:
            raise LinkError(f"{e['piece']} and {seen[name]} would share the short link /{name}/")
        seen[name] = e["piece"]
        thumb = None
        pg = first_page(pub, e["piece"])
        if pg and pg not in flagged and (out / "img" / "m" / f"{pg}.jpg").is_file():
            alt = (cards.get(pg) or {}).get("alt") or (cards.get(pg) or {}).get("id") or e["vf"]
            thumb = {"src": f"img/m/{pg}.jpg", "alt": str(alt)}
        rows.append({**e, "short": name, "thumb": thumb})
    dated = sorted((r for r in rows if r["date"]), key=lambda r: r["date"], reverse=True)
    return dated + [r for r in rows if not r["date"]]


def redirect_page(row: dict, base: str) -> str:
    target = row["href"]
    return "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        NOINDEX_META,
        f"<title>{escape(row['vf'])}</title>",
        f'<link rel="canonical" href="{escape(base + target)}">',
        f'<meta http-equiv="refresh" content="0; url={escape(target)}">',
        "</head>",
        "<body>",
        f'<a href="{escape(target)}">{escape(row["vf"])}</a>',
        "</body>",
        "</html>",
    ]) + "\n"


STYLE = """:root{--paper:#fbfaf7;--ink:#1b1b1b;--rule:#d9d6cf;--mute:#5d5a54}
@media (prefers-color-scheme:dark){:root{--paper:#141414;--ink:#ecebe8;--rule:#3a3936;--mute:#a7a49e}}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.45 Georgia,"Times New Roman",serif}
main{max-width:40rem;margin:0 auto;padding:16px}
ol{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(9rem,1fr));gap:16px}
li{min-width:0}
a{color:inherit}
a.face{display:block;text-decoration:none}
a.face img{display:block;width:100%;height:auto;border:1px solid var(--rule)}
a.face span{display:flex;align-items:center;justify-content:center;aspect-ratio:2/3;border:1px solid var(--rule);font-size:13px}
details{margin-top:4px;font-size:12px;color:var(--mute)}
summary{cursor:pointer}
dl{margin:4px 0 0;display:grid;grid-template-columns:auto 1fr;gap:0 8px;overflow-wrap:anywhere}
dt{color:var(--mute)}
dd{margin:0;color:var(--ink)}
h2{font-size:12px;font-weight:normal;margin:8px 0 0}"""


def _card_rows(cards: list[dict]) -> str:
    parts = []
    for c in cards:
        parts.append(f"<h2>{escape(c['id'] or c['page'])}</h2>")
        for dom in c["card"]:
            rows = [(k, v) for k, v in dom["rows"] if k != "domain"]
            parts.append(f'<dl class="{escape(dom["domain"])}"><dt>domain</dt><dd>{escape(dom["domain"])}</dd>'
                         + "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in rows) + "</dl>")
    return "".join(parts)


def index_page(rows: list[dict], base: str) -> str:
    lines = ["<!doctype html>",
             '<html lang="en">',
             "<head>",
             '<meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             NOINDEX_META,
             f"<title>{escape(TITLE)}</title>",
             f'<link rel="canonical" href="{escape(base)}/{INDEX_DIR}/">',
             f"<style>{STYLE}</style>",
             "</head>",
             "<body>",
             "<main>",
             "<ol>"]
    for r in rows:
        href = f"../{r['short']}/"
        if r["thumb"]:
            face = f'<img src="../{escape(r["thumb"]["src"])}" alt="{escape(r["thumb"]["alt"])}" loading="lazy">'
        else:
            face = f"<span>{escape(r['vf'])}</span>"
        facts = [("link", f"{base}/{r['short']}/"), ("released", r["date"] or "null")]
        lines += [f'<li id="{escape(r["short"])}">',
                  f'<a class="face" href="{escape(href)}">{face}</a>',
                  f"<details><summary>{escape(r['vf'])}</summary>",
                  "<dl>" + "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in facts) + "</dl>",
                  _card_rows(r["cards"]),
                  "</details>",
                  "</li>"]
    lines += ["</ol>", "</main>", "</body>", "</html>"]
    return "\n".join(lines) + "\n"


def write(out: Path, root: Path = feeds.ROOT, base: str = feeds.BASE_URL, registry: dict | None = None) -> dict:
    """Write <short>/index.html per released piece and links/index.html into a public build directory.

    root is the private repository the release dates, the registry and the visibility flags are read from."""
    out, root = Path(out), Path(root)
    base = base.rstrip("/")
    pub = json.loads((out / "data" / "j.json").read_text(encoding="utf-8"))
    cards_path = out / "data" / "cards.json"
    cards = (json.loads(cards_path.read_text(encoding="utf-8")).get("pages") or {}) if cards_path.is_file() else {}
    if registry is None:
        reg_path = root / "site" / "data" / "ids.json"
        registry = (json.loads(reg_path.read_text(encoding="utf-8")).get("ids") or {}) if reg_path.is_file() else {}
    items = feeds.entries(pub, cards, feeds.release_dates(root, [p["id"] for p in pub.get("pieces") or []]), registry)
    rows = records(out, pub, items, flagged_pages(root), cards)
    for r in rows:
        (out / r["short"]).mkdir(exist_ok=True)
        (out / r["short"] / "index.html").write_text(redirect_page(r, base), encoding="utf-8")
    (out / INDEX_DIR).mkdir(exist_ok=True)
    (out / INDEX_DIR / "index.html").write_text(index_page(rows, base), encoding="utf-8")
    return {"index": f"{INDEX_DIR}/index.html",
            "links": {r["piece"]: f"{r['short']}/index.html" for r in rows},
            "order": [r["piece"] for r in rows],
            "thumbnails": [r["piece"] for r in rows if r["thumb"]]}


def files(result: dict | None) -> set[str]:
    """The build-relative paths write() produced (for the release packet's expected file list)."""
    if not result:
        return set()
    return {result["index"], *result["links"].values()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path, help="a public build directory (tools/build_public.py OUT_DIR)")
    ap.add_argument("--base-url", default=feeds.BASE_URL)
    ap.add_argument("--root", type=Path, default=feeds.ROOT,
                    help="private repository for release dates, identifiers and flags (default: this one)")
    a = ap.parse_args(argv)
    if not (a.out / "data" / "j.json").is_file():
        print(f"{a.out}: no data/j.json (an empty release builds no links)", file=sys.stderr)
        return 2
    try:
        res = write(a.out, a.root, a.base_url)
    except LinkError as e:
        print(f"short links: {e}", file=sys.stderr)
        return 2
    print(f"short links: {len(res['links'])}; index: {res['index']} ({len(res['thumbnails'])} with a thumbnail)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
