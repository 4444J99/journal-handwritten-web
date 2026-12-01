# Catalogue cards: a uniformity test measured on the pixels

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #292.

## Produced

- `tests/test_card_uniformity.py`: renders the card panel for every domain of every page in the
  notebook (123 pages) and full card slides for the shortest, longest and most-null cards, plus
  synthetic cards per domain (short values, every field `null`, and long, very long, unbreakable
  and bracketed values filling the most lines a slide holds). It measures the pixels and fails on
  any deviation:
  - panel size: one width for every card; height = 60 px + 46 px per line + one line box + 60 px;
  - margins: no ink within 60 px of any edge; the grid's top and bottom margins are both 60 px;
  - lines: every line slot carries ink and nothing lies between slots (the 46 px spacing);
  - fields: each line's row-number and key columns equal the expected number and key drawn alone,
    so the fields read in `CARD_FIELDS` order, numbered 1..n once each, and a wrapped value
    continues with no number and no key (`syllables` stays one numbered row);
  - values: ink stays inside the value column;
  - slide: the panel, found by its colour, has the same position on every slide, is centred both
    ways, sits inside the 90 px margin of the square and is unaltered;
  - the settled constants (1080 square, margin 90, pad 60, DejaVu Sans Mono 29 px, step 46,
    columns 3/19/25, the three colours) and same input, same bytes.
- Fixes in `tools/facsimile_post.py` (tool version `facsimile-post/4`), found by the test:
  - 31 pages had a stanza of syllable counts wider than the 25-character value column, drawn past
    the right margin and off the panel. A bracketed group wider than the column now starts its own
    line and is cut after a comma; groups that fit stay whole. Nothing is dropped: a value that is
    not purely bracketed groups now wraps as plain text instead of losing its unbracketed part.
  - The panel height used a fixed 36 px for the last line, leaving 62 px below the last line box
    and 60 px above the first. It now uses the font's line box (ascent + descent, 34 px), so both
    are 60 px. Cards are 2 px shorter; nothing else in the look changes.
- `docs/facsimile.md` (Look) describes the line box, the wide-group wrapping and the test.

## Author decisions

None stated in this session. The work follows #207 ("Card and metadata") as recorded in
`docs/decisions.md`.

## Plan / next steps

- Suggestion: rebuild any unposted packages (`queue --rebuild-queue --db EXPORT`) so they carry
  the corrected card slides; nothing has been posted yet (`release/facsimile/posted.json` is empty).

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` pass; details in the pull request for #292.
