# Catalogue card: computed record

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #222.

## Produced

- `tools/card_fields.py`, called by `facsimile_post.build_card` (the builder is extended, not
  forked): each package's `card.json` now carries `record` after the four displayed domains, with
  `prosody` (syllables per line and stanza, line and stanza counts, stanza shape, a metre guess with
  numeric confidence), `scan` (from the scan provenance in #207), `planets` (offline, P. Schlyter's
  method; checked against astropy, Moon within 5′, others within 3′, 1990–2026), `weather` (only from
  `release/facsimile/weather-cache.json` when the writing has a day and a city; otherwise `unknown`
  with the reason), `date_estimate` (earliest and latest with the evidence for each; the scan time is
  excluded under the Two-Clock Rule) and `card` (the provenance of every displayed field). Every field
  is `{value, provenance}`.
- `schemas/card-record.schema.json`; `release/facsimile/set-C.json` gains `scan_provenance`;
  `release/facsimile/weather-cache.json` (source named, no entries yet); `tools/public_audit.py`
  checks each package's record against the schema.
- Tests: `tests/test_card_fields.py`, additions to `tests/test_facsimile_post.py` and
  `tests/test_public_audit.py`. Docs: `docs/facsimile.md`, "The card record".
- The visual treatment is unchanged: slides, caption, alt text, tags and gate report for diary1,
  diary2 and diary3 are byte-identical to those built from `main`.

## Author decisions

None stated in this session. The work follows the decisions recorded in #207 ("Card and metadata").

## Plan / next steps

- Suggestion: once a page has a date of writing to the day and a city, run
  `card_fields.py weather-add` for that day so the record carries the weather.
- Suggestion: whether any record value (metre guess, chart) is shown on the displayed card is the
  author's call; the displayed `meter`, `prosody`, `weather` and `sky` rows stay `null` until then.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` result in the pull request for #222.
