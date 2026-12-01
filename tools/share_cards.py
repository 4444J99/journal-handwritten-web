#!/usr/bin/env python3
"""Share images and link-preview tags for released pieces (journal-handwritten-web #342).

    python3 tools/share_cards.py OUT_DIR [--base-url URL] [--root REPO]   # (re)write OUT_DIR/share/

When a released piece's share address is pasted into a message or a social post it unfurls with an
image and a title. tools/build_public.py calls write() for every non-empty public build, after
data/j.json and data/cards.json and the feed are written, so the files always describe the build
they sit in. For each piece in the build's data/j.json (the release list as the build applied it,
so nothing unreleased can be reached) it writes:

  share/<vf>.png         1200 x 630: the piece's catalogue card in the facsimile look (treatment 9,
                         docs/facsimile.md "Look" and "Colour system"): the object card's black panel,
                         DejaVu Sans Mono, white text and grey row numbers, on the card-set background
                         over the card set's shared colour and card 1's sliver, read from
                         release/facsimile/palette.json. Written only when the build carries a card for
                         one of the piece's pages; the card is the one feeds.entries() gives (the text
                         domain's `piece` and `related` rows narrowed to released work), from the first
                         page of the version the reader opens first, else the first page that has one.
  share/<vf>/index.html  Open Graph and Twitter tags for the piece (title = the permanent identifier,
                         address = this page, image = the PNG above with its size and alt text) and an
                         immediate move to the piece's reader address. It shows nothing itself.

`<vf>` is the piece's permanent identifier (site/data/ids.json; `vf-<piece>` by the scheme's rule
when the registry has none). Every word in the tags is a record value or a fixed machine template:
the identifier, the site name, and the card's own alt-text template. No transcription text is read
or written: the object card carries none. Output is deterministic: the same inputs give the same
bytes (the font is vendored, the PNG carries no metadata chunks).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import facsimile_post  # noqa: E402
import feeds  # noqa: E402

DIR = "share"
W, H = 1200, 630              # the Open Graph / Twitter large-image size
MARGIN = 30                   # around the panel and its offset shadow, at the smallest
DOMAIN = "object"             # card 1 of the card set: the catalogue record of the page
CARD_N = facsimile_post.DOMAINS.index(DOMAIN) + 1
SITE_NAME = feeds.TITLE


def image_alt(vf_page: str) -> str:
    """The alt text: facsimile_post.alt_lines()'s card template, with the catalogue number."""
    return f"catalogue card, {DOMAIN} fields, white text on black. Catalogue {vf_page}."


def _rows(card: list[dict]) -> list[tuple[str, str]] | None:
    for dom in card:
        if dom.get("domain") == DOMAIN:
            return [(str(k), str(v)) for k, v in dom.get("rows") or []]
    return None


def choose_card(pc: dict, item: dict) -> dict | None:
    """The card to show for a piece: the first page of its top version that has one, else the first
    page of any version that has one (feeds.entries() order). None when no page has an object card."""
    top_pages = [pg for pg, _b in (pc["V"][pc["top"]].get("P") or [])]
    by_page = {c["page"]: c for c in item["cards"]}
    order = [pg for pg in top_pages if pg in by_page] + [c["page"] for c in item["cards"] if c["page"] not in top_pages]
    for pg in order:
        rows = _rows(by_page[pg]["card"])
        if rows:
            return {"page": pg, "id": by_page[pg]["id"] or pg, "rows": rows}
    return None


def render(rows: list[tuple[str, str]], pal: dict | None = None):
    """The 1200 x 630 share image of one card's rows, in the card slides' look. The panel is drawn at
    the slides' size and scaled down (never up) only as far as the frame and its shadow need."""
    from PIL import Image
    pal = pal or facsimile_post.load_palette()
    spec = facsimile_post.frame_spec(pal, "card", CARD_N)
    panel = facsimile_post.card_panel(rows)
    room_w, room_h = W - 2 * MARGIN - spec["offset"], H - 2 * MARGIN - spec["offset"]
    scale = min(1.0, room_w / panel.width, room_h / panel.height)
    if scale < 1.0:
        panel = panel.resize((max(1, round(panel.width * scale)), max(1, round(panel.height * scale))), Image.LANCZOS)
    # framed()'s drawing (the shared colour's hard offset shadow, the sliver between it and the panel),
    # with the panel and its shadow centred together, so the margin holds on every side.
    from PIL import ImageDraw
    bg = Image.new("RGB", (W, H), tuple(pal["card"]["background"]))
    o, so = spec["offset"], spec["sliver_offset"]
    x, y = (W - panel.width - o) // 2, (H - panel.height - o) // 2
    d = ImageDraw.Draw(bg)
    d.rectangle((x + o, y + o, x + panel.width + o, y + panel.height + o), fill=tuple(spec["colour"]))
    if spec["sliver"]:
        d.rectangle((x + so, y + so, x + panel.width + so, y + panel.height + so), fill=tuple(spec["sliver"]))
    bg.paste(panel, (x, y))
    return bg


def png_bytes(img) -> bytes:
    import io
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG", optimize=False, compress_level=9)
    return buf.getvalue()


def page_html(vf: str, base: str, href: str, image: dict | None) -> str:
    """The share page: tags for link previews, then an immediate move to the reader address."""
    page_url = f"{base}/{DIR}/{vf}/"
    target = "../.." + href            # /share/<vf>/ -> /#piece/...; relative, so any host serves it
    meta = [('name="robots"', "noindex"),
            ('property="og:type"', "website"),
            ('property="og:site_name"', SITE_NAME),
            ('property="og:title"', vf),
            ('property="og:url"', page_url)]
    if image:
        meta += [('property="og:image"', image["url"]),
                 ('property="og:image:type"', "image/png"),
                 ('property="og:image:width"', str(W)),
                 ('property="og:image:height"', str(H)),
                 ('property="og:image:alt"', image["alt"]),
                 ('name="twitter:card"', "summary_large_image"),
                 ('name="twitter:title"', vf),
                 ('name="twitter:image"', image["url"]),
                 ('name="twitter:image:alt"', image["alt"])]
    else:
        meta += [('name="twitter:card"', "summary"), ('name="twitter:title"', vf)]
    lines = ['<!doctype html>', '<html lang="en">', "<head>", '<meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             f"<title>{escape(vf)}</title>",
             f'<link rel="canonical" href={quoteattr(page_url)}>']
    lines += [f"<meta {attr} content={quoteattr(value)}>" for attr, value in meta]
    lines += [f'<meta http-equiv="refresh" content={quoteattr("0; url=" + target)}>',
              "<style>:root{color-scheme:light dark}html,body{margin:0;height:100%;background:Canvas}</style>",
              "</head>", "<body>",
              f"<script>location.replace({json.dumps(target)})</script>",
              "</body>", "</html>"]
    return "\n".join(lines) + "\n"


def write(out: Path, root: Path = ROOT, base: str = feeds.BASE_URL, registry: dict | None = None,
          pal: dict | None = None) -> dict:
    """(Re)write OUT/share/ from the public build's own data/j.json and data/cards.json.

    Returns {"pieces": [piece ids], "files": [paths relative to OUT], "imageless": [piece ids]}."""
    out, root = Path(out), Path(root)
    base = base.rstrip("/")
    pub = json.loads((out / "data" / "j.json").read_text(encoding="utf-8"))
    cards_path = out / "data" / "cards.json"
    cards = (json.loads(cards_path.read_text(encoding="utf-8")).get("pages") or {}) if cards_path.is_file() else {}
    if registry is None:
        reg_path = root / "site" / "data" / "ids.json"
        registry = (json.loads(reg_path.read_text(encoding="utf-8")).get("ids") or {}) if reg_path.is_file() else {}
    items = feeds.entries(pub, cards, {}, registry)
    by_id = {pc["id"]: pc for pc in pub.get("pieces") or []}
    share = out / DIR
    if share.exists():
        shutil.rmtree(share)          # a piece that left the release list leaves no page or image behind
    files, imageless = [], []
    for item in items:
        vf = item["vf"]
        chosen = choose_card(by_id[item["piece"]], item)
        image = None
        if chosen:
            if pal is None:  # read only when an image is drawn: a build with no card needs no palette
                pal_file = root / "release" / "facsimile" / "palette.json"
                pal = facsimile_post.load_palette(pal_file) if pal_file.is_file() else facsimile_post.default_palette()
            rel = f"{DIR}/{vf}.png"
            (out / rel).parent.mkdir(parents=True, exist_ok=True)
            (out / rel).write_bytes(png_bytes(render(chosen["rows"], pal)))
            files.append(rel)
            image = {"url": f"{base}/{rel}", "alt": image_alt(chosen["id"])}
        else:
            imageless.append(item["piece"])
        rel = f"{DIR}/{vf}/index.html"
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text(page_html(vf, base, item["href"], image), encoding="utf-8")
        files.append(rel)
    return {"pieces": [e["piece"] for e in items], "files": sorted(files), "imageless": imageless}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path, help="a public build directory (tools/build_public.py OUT_DIR)")
    ap.add_argument("--base-url", default=feeds.BASE_URL)
    ap.add_argument("--root", type=Path, default=ROOT, help="private repository for the registry and palette (default: this one)")
    a = ap.parse_args(argv)
    if not (a.out / "data" / "j.json").is_file():
        print(f"{a.out}: no data/j.json (an empty release builds no share pages)", file=sys.stderr)
        return 2
    res = write(a.out, a.root, a.base_url)
    print(f"share: {len(res['pieces'])} pages, {len(res['pieces']) - len(res['imageless'])} images")
    for pid in res["imageless"]:
        print(f"  note: {pid} has no catalogue card in the build; its share page carries no image")
    return 0


if __name__ == "__main__":
    sys.exit(main())
