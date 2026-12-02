#!/usr/bin/env python3
"""Atom feed and sitemap of the released pieces (journal-handwritten-web #281).

    python3 tools/feeds.py OUT_DIR [--base-url URL]      # (re)write OUT_DIR/feed.xml and OUT_DIR/sitemap.xml

tools/build_public.py calls write() for every non-empty public build, so the two files are
rebuilt with the site they describe and are never older than it. Both are made from the public
build's own data/j.json and data/cards.json (what the build has already decided may leave this
repository), plus the release dates the release tools record. Nothing is read that a reader of
the public site cannot already see, and nothing unreleased can appear:

  - pieces      exactly the pieces in the build's data/j.json, in its order (the release list,
                release/public.json, as tools/build_public.py applied it);
  - address     each piece's reader address on the public site, /#piece/<piece>/<version>, for
                the version the reader opens first (the piece's `top`). That is the address the
                registry (site/data/ids.json, tools/permanent_ids.py) gives the piece; the entry's
                Atom id is the piece's permanent identifier under /id/ (docs/contracts/permanent-ids.md),
                which never changes even if the reader address does;
  - release date the earliest of: release/schedule-log.json `published_on` (tools/schedule_publish.py)
                and the date of a production exposure in studio/data/poem-records.json (the Studio
                release record, tools/poem_record.py). Dates are calendar dates in the zone named by
                release/schedule.json `_timezone` (America/New_York when it names none);
  - card        the catalogue-card rows of the pages the piece's published versions sit on, as
                data/cards.json carries them, with two narrowings: the text domain's `piece` row
                keeps only released piece ids and its `related` row only identifiers of published
                pages, so a page shared with an unreleased piece never names it.

A released piece with no recorded release date is listed in the sitemap without <lastmod> and
left out of the feed (an Atom entry must carry a date); write() returns it under "undated" and
tools/build_public.py prints it. A feed with no dated entry gives 1970-01-01T00:00:00+00:00 as
its <updated> (Atom requires one; a fixed value keeps the bytes stable). Titles are the permanent identifiers: the feed carries no
words that are not the record's own. Output is deterministic: the same inputs give the same bytes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

BASE_URL = "https://versforms.pages.dev"  # the public site (docs/noindex.md)
DEFAULT_TZ = "America/New_York"
FEED = "feed.xml"
SITEMAP = "sitemap.xml"
TITLE = "versforms"
AUTHOR = "Anthony James Padavano"
RIGHTS = "© Anthony James Padavano. All rights reserved."  # README.md, "Rights"
SCHEDULE = Path("release") / "schedule.json"
POEM_RECORDS = Path("studio") / "data" / "poem-records.json"


class FeedError(ValueError):
    pass


def _date(value, where: str) -> dt.date:
    if isinstance(value, str) and len(value) == 10:
        try:
            return dt.date.fromisoformat(value)
        except ValueError:
            pass
    raise FeedError(f"{where}: not a calendar date (YYYY-MM-DD): {value!r}")


def timezone_of(root: Path) -> str:
    path = Path(root) / SCHEDULE
    if not path.is_file():
        return DEFAULT_TZ
    tz = json.loads(path.read_text(encoding="utf-8")).get("_timezone") or DEFAULT_TZ
    ZoneInfo(tz)  # refuse an unknown zone here rather than write wrong offsets
    return tz


def release_dates(root: Path, pieces) -> dict[str, str]:
    """{piece id: 'YYYY-MM-DD'} for the given pieces that have a recorded release date (earliest wins)."""
    import schedule_publish  # the ledger's own reader and its validation
    root, wanted = Path(root), set(pieces)
    found: dict[str, dt.date] = {}
    pending_piece = os.environ.get("VERSFORMS_PUBLICATION_PIECE")
    pending_date = os.environ.get("VERSFORMS_PUBLICATION_DATE")
    if pending_piece in wanted and pending_date:
        found[pending_piece] = _date(pending_date, "current publication date")

    def note(pid, value, where):
        if pid in wanted:
            d = _date(value, where)
            if pid not in found or d < found[pid]:
                found[pid] = d

    for pid, entry in schedule_publish.read_ledger(root).items():
        note(pid, entry["published_on"], f"{schedule_publish.LEDGER}: {pid}")
    path = root / POEM_RECORDS
    if path.is_file():
        doc = json.loads(path.read_text(encoding="utf-8"))
        for rec in doc.get("pieces") or []:
            if not isinstance(rec, dict):
                continue
            for ex in rec.get("exposures") or []:
                if isinstance(ex, dict) and ex.get("target") == "production" and ex.get("date"):
                    note(rec.get("id"), ex["date"], f"{POEM_RECORDS}: {rec.get('id')}")
    return {pid: d.isoformat() for pid, d in sorted(found.items())}


def _stamp(day: str, tz: str) -> str:
    """Midnight of a calendar date in the zone, as an RFC 3339 time with its offset."""
    t = dt.datetime.combine(dt.date.fromisoformat(day), dt.time(0, 0), ZoneInfo(tz))
    return t.isoformat()


def _vf(registry: dict, native: str, kind: str) -> str:
    """The permanent identifier of a page or piece: from the registry when it has one, else the scheme's rule."""
    for ident, entry in registry.items():
        if entry.get("kind") == kind and entry.get("native") == native:
            return ident
    if kind == "piece":
        return "vf-" + native
    return None


def entries(pub: dict, cards: dict, dates: dict, registry: dict) -> list[dict]:
    """One record per published piece, in the build's order: identifiers, address, date, cards."""
    released = {p["id"] for p in pub.get("pieces") or []}
    page_ids = {p["id"] for p in pub.get("pages") or []}
    cards = cards or {}
    published_vf = {(cards.get(pg) or {}).get("id") or _vf(registry, pg, "page") for pg in page_ids}
    published_vf.discard(None)
    out = []
    for pc in pub.get("pieces") or []:
        top = pc["V"][pc["top"]]
        pages = []
        for v in pc["V"]:
            for pg, _blocks in (v.get("P") or []):
                if pg in page_ids and pg not in pages:
                    pages.append(pg)
        piece_cards = []
        for pg in pages:
            entry = cards.get(pg)
            if not entry:
                continue
            domains = []
            for dom in entry.get("card") or []:
                rows = []
                for key, value in dom.get("rows") or []:
                    if dom.get("domain") == "text" and key == "piece":
                        value = " ".join(t for t in str(value).split() if t in released) or "null"
                    elif dom.get("domain") == "text" and key == "related":
                        value = " ".join(t for t in str(value).split() if t in published_vf) or "null"
                    rows.append([str(key), str(value)])
                domains.append({"domain": str(dom.get("domain")), "rows": rows})
            piece_cards.append({"page": pg, "id": entry.get("id"), "card": domains})
        out.append({
            "piece": pc["id"],
            "vf": _vf(registry, pc["id"], "piece"),
            "href": f"/#piece/{pc['id']}/{top['id']}",
            "date": dates.get(pc["id"]),
            "cards": piece_cards,
        })
    return out


def _card_xhtml(cards: list[dict]) -> str:
    parts = []
    for c in cards:
        parts.append(f"<section><h2>{escape(c['id'] or c['page'])}</h2>")
        for dom in c["card"]:
            rows = [(k, v) for k, v in dom["rows"] if k != "domain"]
            parts.append(f"<dl class={quoteattr(dom['domain'])}><dt>domain</dt><dd>{escape(dom['domain'])}</dd>"
                         + "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in rows) + "</dl>")
        parts.append("</section>")
    return "".join(parts)


def atom(items: list[dict], base: str, tz: str) -> str:
    dated = [e for e in items if e["date"]]
    lines = ['<?xml version="1.0" encoding="utf-8"?>',
             '<feed xmlns="http://www.w3.org/2005/Atom">',
             f"  <id>{escape(base)}/</id>",
             f"  <title>{escape(TITLE)}</title>",
             f"  <updated>{_stamp(max(e['date'] for e in dated), tz) if dated else _stamp('1970-01-01', 'UTC')}</updated>",
             f'  <link rel="self" type="application/atom+xml" href={quoteattr(base + "/" + FEED)}/>',
             f'  <link rel="alternate" type="text/html" href={quoteattr(base + "/")}/>',
             f"  <author><name>{escape(AUTHOR)}</name></author>",
             f"  <rights>{escape(RIGHTS)}</rights>"]
    # newest release first; pieces released the same day keep the build's order
    order = sorted(dated, key=lambda e: e["date"], reverse=True)
    for e in order:
        stamp = _stamp(e["date"], tz)
        lines += ["  <entry>",
                  f"    <id>{escape(base)}/id/{escape(e['vf'])}</id>",
                  f"    <title>{escape(e['vf'])}</title>",
                  f'    <link rel="alternate" type="text/html" href={quoteattr(base + e["href"])}/>',
                  f"    <published>{stamp}</published>",
                  f"    <updated>{stamp}</updated>"]
        if e["cards"]:
            lines.append('    <content type="xhtml"><div xmlns="http://www.w3.org/1999/xhtml">'
                         + _card_xhtml(e["cards"]) + "</div></content>")
        lines.append("  </entry>")
    lines.append("</feed>")
    return "\n".join(lines) + "\n"


def sitemap(items: list[dict], base: str) -> str:
    lines = ['<?xml version="1.0" encoding="utf-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for e in items:
        lines.append("  <url><loc>" + escape(base + e["href"]) + "</loc>"
                     + (f"<lastmod>{e['date']}</lastmod>" if e["date"] else "") + "</url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def write(out: Path, root: Path = ROOT, base: str = BASE_URL, registry: dict | None = None) -> dict:
    """Write feed.xml and sitemap.xml into a public build directory from its own data files.

    root is the private repository the release dates and the registry are read from."""
    out, root = Path(out), Path(root)
    base = base.rstrip("/")
    pub = json.loads((out / "data" / "j.json").read_text(encoding="utf-8"))
    cards_path = out / "data" / "cards.json"
    cards = json.loads(cards_path.read_text(encoding="utf-8")).get("pages") or {} if cards_path.is_file() else {}
    if registry is None:
        reg_path = root / "site" / "data" / "ids.json"
        registry = json.loads(reg_path.read_text(encoding="utf-8")).get("ids") or {} if reg_path.is_file() else {}
    tz = timezone_of(root)
    items = entries(pub, cards, release_dates(root, [p["id"] for p in pub.get("pieces") or []]), registry)
    (out / FEED).write_text(atom(items, base, tz), encoding="utf-8")
    (out / SITEMAP).write_text(sitemap(items, base), encoding="utf-8")
    return {"pieces": [e["piece"] for e in items], "dated": sum(1 for e in items if e["date"]),
            "undated": [e["piece"] for e in items if not e["date"]]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path, help="a public build directory (tools/build_public.py OUT_DIR)")
    ap.add_argument("--base-url", default=BASE_URL)
    ap.add_argument("--root", type=Path, default=ROOT, help="private repository for release dates (default: this one)")
    a = ap.parse_args(argv)
    if not (a.out / "data" / "j.json").is_file():
        print(f"{a.out}: no data/j.json (an empty release builds no feed)", file=sys.stderr)
        return 2
    res = write(a.out, a.root, a.base_url)
    print(f"feed: {res['dated']} entries; sitemap: {len(res['pieces'])} addresses")
    for pid in res["undated"]:
        print(f"  note: {pid} has no recorded release date; in the sitemap, not in the feed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
