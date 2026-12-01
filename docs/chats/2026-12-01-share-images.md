# Share images: a released piece's link unfurls with its catalogue card

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #342.

## Produced

- `tools/share_cards.py` writes two files per released piece into the public build:
  - `share/<vf>.png`: a 1200 x 630 image of the piece's object card in the card slides' look.
  - `share/<vf>/index.html`: the Open Graph and Twitter tags for the piece, then an immediate
    move to its reader address.

  Both are made from the build's own `data/j.json` and `data/cards.json` through
  `feeds.entries()`, so an unreleased piece gets no page, no image and no tag.
  - The image is the object card of the first page of the piece's `top` version, else the first
    page with a card.
  - The tags carry the permanent identifier, the site name, the share page's address, the image
    with its size, and the slides' card alt template.
  - A released piece without a card gets `summary` tags and no image.
- `tools/build_public.py` calls it on every non-empty build and prints the note for a piece without
  a card. `tools/prepare_release_packet.py` adds the files to the exact file whitelist.
- Tests: `tests/test_share_cards.py`. They cover sizes, tags, the chosen card, determinism, nothing
  unreleased emitted, rebuild and empty release, the CLI, escaping, and every real page's object
  card rendered inside the frame in the card set's colours.
- Docs: `docs/share.md`, plus a README entry.

## Author decisions

None stated in this session. The issue asks that the share image be the catalogue card in the
settled look. The tool takes that look from treatment 9 and `release/facsimile/palette.json`
unchanged.

## Plan / next steps

- Suggestion: the address to post is `<base>/share/<vf>/`. When the short links of #316 land,
  they can point at these pages, so that one link both unfurls and opens the piece.
- Suggestion: the image shows the object card (card 1). Using a different domain's card is a
  one-line change (`share_cards.DOMAIN`) if the author prefers another.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` results are in the pull request for #342.
- `release/public.json` is still empty, so the current public build writes no share files.
