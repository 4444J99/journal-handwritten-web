# Share images and link-preview tags

Issue #342. `tools/share_cards.py` writes a share page and a share image per released piece into
the public build, so that a piece's share address unfurls with an image and a title when it is
pasted into a message or a social post.

| File | What |
|---|---|
| `share/<vf>/index.html` | Open Graph and Twitter tags for the piece, then an immediate move to its reader address. It shows nothing itself. |
| `share/<vf>.png` | 1200 x 630, the piece's catalogue card in the facsimile look |

`<vf>` is the piece's permanent identifier (`site/data/ids.json`; `vf-<piece>` by the scheme's
rule when the registry has none). The address to paste is `<base>/share/<vf>/`, for example
`https://versforms.pages.dev/share/vf-p001/`. The reader's own addresses are `#piece/...`
fragments, and a link previewer never sends a fragment to the server, so it only ever sees the
site root. The share page is a real path, so it can carry the piece's own tags.

## When they are written

`tools/build_public.py` calls `share_cards.write()` on every non-empty build, after
`data/j.json`, `data/cards.json` and the feed. It first removes any `share/` folder, so a piece
that left the release list leaves nothing behind. An empty release list builds blank paper and
no `share/`. To rewrite them for an existing build directory:
`python3 tools/share_cards.py OUT_DIR [--base-url URL] [--root REPO]`.
`tools/prepare_release_packet.py` adds the files to the build's exact file whitelist.

## What goes in

Only what the public build already carries. The pieces, their reader addresses and their card
rows come from `feeds.entries()` over the build's own `data/j.json` and `data/cards.json`
([feeds.md](feeds.md)). An unreleased piece is not in that data, so it gets no page, no image and
no tag.

- **Image:** the object card (card 1 of the card set) of one page the piece sits on. That page is
  the first page of the version the reader opens first (the piece's `top`). When that page has no
  card, it is the first page of any version that has one. The object card carries no transcription
  text.
  - Look: treatment 9's card slide ([facsimile.md](facsimile.md#treatment-9-option-tools-only)): the same panel
    (`facsimile_post.card_panel`).
  - Colours: the card-set background, the card set's shared colour as the offset shadow, and card
    1's sliver, all read from `release/facsimile/palette.json`.
  - Placement: the panel is drawn at the slides' size and scaled down, never up, only as far as the
    1200 x 630 frame needs. The panel and its shadow are centred together, with at least 30 px of
    margin on every side.
- **Tags:**
  - `og:title`, `twitter:title` and `<title>`: the permanent identifier.
  - `og:site_name`: `versforms`.
  - `og:url` and `rel=canonical`: the share page itself.
  - `og:image` and `twitter:image`: the PNG's absolute address, with `og:image:type`,
    `og:image:width` and `og:image:height`.
  - `og:image:alt` and `twitter:image:alt`: the slides' card alt template,
    `catalogue card, object fields, white text on black. Catalogue <page vf>.`
  - `twitter:card`: `summary_large_image`.
  - `robots`: `noindex` ([noindex.md](noindex.md)).

  There is no description tag: every word in the tags is a record value or a fixed machine template.
- **No card:** a released piece whose pages have no card in the build gets a share page with
  `twitter:card` `summary` and no image tags. The build prints a note naming it.
- **Move to the reader:** `<meta http-equiv="refresh">` and `location.replace()` to
  `../../#piece/<piece>/<top version>`. This is the reader address the feed and sitemap give. It is
  relative, so the page works on any host.

The base address is `feeds.BASE_URL`, `https://versforms.pages.dev` (`build(..., feed_base=...)` or
`--base-url`).

## Determinism

The same inputs give the same bytes. The font is the vendored DejaVu Sans Mono, the PNG is written
with fixed settings and no metadata chunks, and the HTML has no dates.

Tests: `tests/test_share_cards.py`. They cover:

- sizes and format;
- tags and addresses;
- that the image is the top version page's object card;
- byte-identical rebuilds;
- that nothing from the unreleased, flagged and dated-but-unreleased fixtures is emitted;
- rebuilds that follow the release list;
- an empty release;
- a released piece without a card;
- the CLI;
- escaping;
- every real page's object card rendered inside the frame at no more than true size, in the card
  set's colours.
