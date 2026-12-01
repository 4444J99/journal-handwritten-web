# Facsimile colour system as data

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run, issue #249.

## Produced

- `release/facsimile/palette.json` (`versforms.facsimile-palette.v1`): the colour system as data.
  Page set: red around the full page, a smaller sliver per half (amber top, pink bottom). Card set:
  one shared colour (cyan) around every card, a smaller sliver per card, on a grey background.
  `sliver_rule: by_position` derives each subset slide's sliver from its position in slide order.
  `card_set.options` lists alternatives for the two open choices (grey; the card-set colour).
- `tools/facsimile_post.py`: `load_palette` (checks and refuses a malformed file), `sliver_for`,
  `frame_spec`, `framed_by`, `card_slide`; page and card slides draw from the palette; the palette's
  sha256 is a manifest input. With the default palette every slide is byte-identical to `main`
  (checked for diary1, diary2, diary4). `RED`, `CYAN`, `CARD_BG`, `HALF_SLIVERS`, `CARD_SLIVERS`
  remain, derived from the palette, for `media_options.py` and `sharpness_options.py`.
- `tools/palette_options.py`: renders a page's card slides with the defaults and once per
  alternative (one axis at a time), labelled with the option name and rgb value, as JPEGs, a
  contact sheet and an `index.html`; `"chosen": null`; output only outside the repository.
  Rendered for diary1 outside the repository (7 rows: default, grey 96/160/192, red, white, blue; one slide per card domain).
- `tests/test_facsimile_palette.py`; `docs/facsimile.md`, "Colour system".

## Author decisions

None stated in this session. The work applies #207 (Look, Card) as recorded in `docs/decisions.md`.

## Plan / next steps

- [author] Choose the card-set background grey and the card-set colour from the samples (Left open 4),
  or name other values to add to `card_set.options`.
- Suggestion: when chosen, set `card_set.background` / `card_set.frame` and rebuild the queue.

## Status

- `python3 tools/check.py` OK. `python3 tools/ci_local.py` PASS on the branch (py-tests 1068, 16 new) and on
  `main` (1052) in the same container; no new failure.
- Slides byte-identical to `main` with the default palette (diary1, diary2, diary4); only `manifest.json`
  changes (the palette is a new input).
