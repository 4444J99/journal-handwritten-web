#!/usr/bin/env python3
"""Build the reader's search index (journal-handwritten-web #258).

    python3 tools/search_index.py            # dry run: what the index would hold, by kind
    python3 tools/search_index.py --write    # write site/data/search.json
    python3 tools/search_index.py --check    # exit 1 when site/data/search.json differs from a fresh build;
                                             # exit 2 when a posted page's card cannot be built (refused)

The reader searches this small prebuilt index in the browser; it never searches its own
line data. The index is generated from the same data the reader is served, and holds only:

  * lines: a line of a block the reader data publishes (the block has lines and a link to a
    version of a piece the data carries; the piece is not withheld by site/data/pools.json; not
    a quotation block) whose shown text is the author's verified reading. Verified means an
    author review in source/canonical.json that was made against this very machine reading
    (`original` is the line as transcribed) and is `confirmed` (the line stands as read) or
    `corrected` (the author's text), with no illegible mark, guess or quotation placeholder
    left in it. The shown text is the reader's accepted reading where the data has one, else
    the line itself; when it is not exactly the verified reading the line is left out. Machine
    readings that no author review settles are never indexed.
  * cards: the displayed fields of the catalogue card of every page in the data that has been
    posted and is up now (release/facsimile/posted.json, read through tools/release_list.py:
    a withdrawn page is left out), as tools/facsimile_post.py builds it with its current
    posting day: the card that went out with the post.

Each entry carries the address it opens: a line opens `#study-<page>-<block>-<line>` and a card
opens `#read-<page>`. Both are addresses the redirect map (site/data/redirects.json) keeps
leading to the same object (docs/contracts/permanent-ids.md). A card entry also names the
page's permanent identifier.

tools/build_public.py calls build() on the public reader data it writes (released pieces only,
unpublished blocks emptied), so the public index can hold nothing the public data does not.

Deterministic: no clock, no environment; the same inputs give the same bytes.
Exit codes: 0 done (or --check matched), 1 --check found a difference, 64 usage error.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

OUT = Path("site") / "data" / "search.json"
FORMAT = "versforms-search-index"
VERSION = 1
MIN_QUERY = 2   # the reader's search ignores a query shorter than this (site/search-layer.mjs)
SHOWN_POOLS = ("series", "unsorted")
DOC = ("Search index for the reader (tools/search_index.py, issue #258): verified readings of published "
       "lines and the fields of posted catalogue cards only. Generated; do not edit.")


# ------------------------------------------------------------------ readings

def plain(nodes: list[dict]) -> str:
    """The text of a parsed reading: struck and inserted words kept as words, marks dropped."""
    out = ""
    for n in nodes:
        if n["t"] == "x":
            out += n["s"]
        elif "c" in n:
            out += " " + plain(n["c"]) + " "
    return out


def search_text(reading: str) -> str:
    import build_edition as be
    return " ".join(plain(be.parse(reading)).split())


def line_id(page: dict, bi: int, li: int) -> str:
    ids = page["B"][bi].get("lineIds")
    return ids[li] if isinstance(ids, list) and li < len(ids) and ids[li] else f"{page['id']}-{bi}-{li}"


def verified_reading(review, original: str) -> str | None:
    """The author's reading of a line from its review, or None when the review does not settle it."""
    if not isinstance(review, dict) or review.get("original") != original:
        return None
    if review.get("status") == "corrected" and isinstance(review.get("text"), str):
        return review["text"]
    if review.get("status") == "confirmed":
        return original
    return None


def pool_of(pools: dict | None, piece_id: str) -> str:
    if pools is None:
        return "unsorted"
    e = pools.get(piece_id)
    if e is None:
        return "unsorted"
    return e["pool"] if isinstance(e, dict) and isinstance(e.get("pool"), str) else "unknown"


def published_blocks(data: dict, pools: dict | None) -> dict:
    """{(page, block): piece id} for every block a version of a shown piece carries."""
    pages = {p["id"]: p for p in data.get("pages", [])}
    out = {}
    for pc in data.get("pieces", []):
        if pool_of(pools, pc["id"]) not in SHOWN_POOLS:
            continue
        for v in pc.get("V", []):
            if v.get("s") != "j":
                continue
            for page_id, blocks in v.get("P") or []:
                page = pages.get(page_id)
                if page is None:
                    continue
                for bi in blocks:
                    if isinstance(bi, int) and 0 <= bi < len(page["B"]):
                        out.setdefault((page_id, bi), pc["id"])
    return out


def line_entries(data: dict, reviews: dict, source_pages: dict | None = None, pools: dict | None = None) -> list[dict]:
    """Index entries for the verified lines of the blocks `data` publishes.

    data          reader data as served (site/data/j.json, or the public build's data/j.json)
    reviews       author reviews by line id (source/canonical.json reviews.current)
    source_pages  {page id: page} of the full reader data, holding the machine readings the
                  reviews were made against; the public build replaces published lines with the
                  author's corrections, so it passes its source here. Default: data's own pages.
    pools         site/data/pools.json "pools"; None when the data is already a release
    """
    import build_edition as be
    accepted = data.get("acceptedReadings") or {}
    source_pages = source_pages if source_pages is not None else {p["id"]: p for p in data.get("pages", [])}
    owned = published_blocks(data, pools)
    out = []
    for page in data.get("pages", []):
        for bi, block in enumerate(page.get("B", [])):
            if (page["id"], bi) not in owned or block.get("t") == 4 or not block.get("L"):
                continue
            src = source_pages.get(page["id"])
            if src is None or bi >= len(src["B"]):
                continue
            for li, shown_raw in enumerate(block["L"]):
                if li >= len(src["B"][bi]["L"]):
                    continue
                lid = line_id(page, bi, li)
                original = src["B"][bi]["L"][li]
                reading = verified_reading(reviews.get(lid), original)
                if reading is None or be.unresolved(be.parse(reading)):
                    continue
                acc = accepted.get(lid)
                shown = acc if isinstance(acc, str) else shown_raw
                if shown != reading:
                    continue
                text = search_text(reading)
                if not text:
                    continue
                out.append({"k": "line", "page": page["id"], "b": bi, "l": li, "piece": owned[(page["id"], bi)],
                            "t": text, "a": f"#study-{page['id']}-{bi}-{li}"})
    return out


# ------------------------------------------------------------------ cards

def card_entries(data: dict, posted: dict, root: Path = ROOT) -> list[dict]:
    """Index entries for the displayed fields of the posted cards of the pages in `data`."""
    pages = [p["id"] for p in data.get("pages", []) if p["id"] in posted]
    if not pages:
        return []
    from PIL import Image
    import facsimile_post as fp
    inp = fp.Inputs(Path(root))
    out = []
    for page_id in pages:
        if page_id not in inp.pages:
            continue
        scan = inp.scan_path(page_id)
        if not scan.is_file():
            continue
        raw = scan.read_bytes()
        with Image.open(scan) as im:
            img = im.convert("RGB")
        card = fp.build_card(inp, page_id, posted[page_id], raw, img)
        ident = dict(card["object"])["id"]
        for d in fp.DOMAINS:
            for key, value in card[d]:
                # Short values remain searchable together with their field name (for example a
                # query for "stanzas 6"), so only absent values are omitted.
                if key == "domain" or value == "null" or not value.strip():
                    continue
                out.append({"k": "card", "page": page_id, "id": ident, "f": f"{d}.{key}", "t": value,
                            "a": f"#read-{page_id}"})
    return out


# ------------------------------------------------------------------ the index

def build(data: dict, reviews: dict, posted: dict, *, source_pages: dict | None = None,
          pools: dict | None = None, root: Path = ROOT) -> dict:
    entries = line_entries(data, reviews, source_pages, pools) + card_entries(data, posted, root)
    return {"_doc": DOC, "format": FORMAT, "version": VERSION, "entries": entries}


def text(index: dict) -> str:
    return json.dumps(index, ensure_ascii=False, indent=None, separators=(",", ":")) + "\n"


def load_inputs(root: Path = ROOT) -> dict:
    root = Path(root)
    data = json.loads((root / "site" / "data" / "j.json").read_text(encoding="utf-8"))
    canon = json.loads((root / "source" / "canonical.json").read_text(encoding="utf-8"))
    pools_path = root / "site" / "data" / "pools.json"
    pools = (json.loads(pools_path.read_text(encoding="utf-8")).get("pools") or {}) if pools_path.is_file() else {}
    import release_list
    posted = release_list.current(release_list.load(root))
    return {"data": data, "reviews": dict((canon.get("reviews") or {}).get("current") or {}), "pools": pools,
            "posted": posted}


def site_index(root: Path = ROOT) -> dict:
    i = load_inputs(root)
    return build(i["data"], i["reviews"], i["posted"], pools=i["pools"], root=root)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true", help=f"write {OUT}")
    g.add_argument("--check", action="store_true", help=f"exit 1 when {OUT} differs from a fresh build")
    ap.add_argument("--root", default=str(ROOT), help="repository to read (default: this checkout)")
    ap.add_argument("--out", help=f"write or check this file instead of ROOT/{OUT} (tools/release_day.py's dry run)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    root = Path(args.root).resolve()
    import facsimile_post as fp
    try:
        body = text(site_index(root))
    except fp.Refused as e:
        # exit 2, not 1: a card that cannot be built is an error, never a stale index
        print(f"refused: {e}", file=sys.stderr)
        return 2
    path = Path(args.out) if args.out else root / OUT
    if args.check:
        same = path.is_file() and path.read_text(encoding="utf-8") == body
        print(f"{OUT}: {'current' if same else 'differs from a fresh build: run tools/search_index.py --write'}")
        return 0 if same else 1
    index = json.loads(body)
    kinds = {}
    for e in index["entries"]:
        kinds[e["k"]] = kinds.get(e["k"], 0) + 1
    print("entries: " + (", ".join(f"{k} {n}" for k, n in sorted(kinds.items())) or "none"))
    if args.write:
        path.write_text(body, encoding="utf-8")
        print(f"wrote    {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
