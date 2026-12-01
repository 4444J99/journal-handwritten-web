# Facsimile packages: the computed card in the card layout

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #248.

## Produced

- `tools/facsimile_post.py` (tool version `facsimile-post/2`): the displayed card now carries
  the computed record. There are seven domains, with one card slide each: `object`, `time`, `scan`,
  `text`, `prosody`, `planets` and `state`. Each card has 7 to 12 fields, one fact a line, and
  unknowns are printed as `null`.
  - `time` adds the date estimate: earliest and latest, each with its evidence shortened to one
    field, the precision, and the weather.
  - `scan` shows the scan date, time, zone, precision, basis, device, resolution and embedded
    metadata.
  - `prosody` shows the stanza shape, syllables, per-stanza and total counts, and the metre
    guess, confidence, mode and mean.
  - `planets` shows the chart of the writing when it is dated to the day, otherwise the chart
    of the scan, with nine bodies and the Moon's illuminated share.
  - The same values appear on the slides, in `caption.txt` and in `card.json`. The record keeps
    the full values with their provenance.
- Permanent ID: `object.id` is the page's entry in the registry `site/data/ids.json` (#224,
  landed as #246 during this run; this branch was rebased onto it), and
  `record.card["object.id"]` names the registry as its source.
- Card look: every panel is one width, the text grid plus 60 px on each side, so margins are
  equal and the cards are uniform. Still black with white text, grey row numbers, and no heat
  map. `syllables` is one numbered row, and its continuation has no number. The two extra card
  slivers are placeholders until #249 sets the colour system.
- `queue --rebuild-queue` rebuilds every queued, not-yet-posted package in place, using the page
  and date in its own manifest.
  - It never touches a posted package (a `POSTED` marker, or the page listed in `posted.json`).
  - It skips the `_superseded/` archive.
  - It reports a folder whose manifest names no known page instead of rebuilding it.
  - A rebuild with unchanged inputs gives identical bytes.
- `tools/card_fields.py`: provenance for every new displayed field, and `build_record(provenance=)`
  for the identifier's source.
- `site/edition/p001.html` was regenerated, because its card is `build_card`'s.
- Tests: `tests/test_facsimile_post.py` covers the displayed values against the record, the
  layout, every page fitting the square with its caption within 2,200 characters, the
  registry/fallback identifier, and rebuild-queue. `tests/test_media_options.py` and
  `tests/test_public_audit.py` were updated for the new domains.
- Docs: `docs/facsimile.md` ("Card layout", rebuild-queue, identifier) and `docs/media-options.md`.

## Author decisions

None stated in this session. The work follows #207 ("Card and metadata") as recorded in
`docs/decisions.md`.

## Plan / next steps

- Suggestion: the final field list, the grey and the card-set colour remain the author's
  ("Left open" 4). The keys are in `facsimile_post.CARD_FIELDS`, and #249 covers the colours.
- Suggestion: after any change to the inputs, run `queue --rebuild-queue --db EXPORT` so
  unposted packages carry the current card.

## Status

- `python3 tools/check.py` passes. `python3 tools/ci_local.py` was compared with `main` in the
  same container. The results are in the pull request for #248.
