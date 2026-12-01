# Date ranges (JHW #284)

Cloud worker session for issue #284: an honest date range for every piece, with the evidence it rests on.

## Produced

- `tools/date_range.py`: `build [--write]` computes `site/data/dates.json`, one range of writing per
  piece and per version, plus one per notebook page (what the card shows). Evidence: the set's
  written estimate (`release/facsimile/set-C.json`, with a spread's override), `photo_anchored` /
  `interpolated` windows in `source/chronology.json` on the version's own page (notebook order and
  dated neighbours count only there), and confirmed witnesses in `source/witnesses.json`
  (`predates` bounds the start, `shows` the end; an inscribed or author-stated date is a witness).
  Each bound names every item that sets it. No evidence gives an explicit open end (`null`,
  state `open`); contradictory evidence gives state `conflict`, unresolved. The scan time, scan
  witnesses, scan device, folder and file names, notebook order alone and unconfirmed witnesses
  are listed as considered and excluded. Deterministic output.
- `show [--piece P]` prints ranges with their evidence; `report [--strict]` lists pieces whose shown
  date disagrees: card rows in `site/data/cards.json`, local package cards under `release/posts/`,
  a version's own date `d` in `site/data/j.json`, and the set's written estimate where evidence conflicts.
- The card and caption read the computed value: `card_fields.date_estimate` now takes the page's
  range from the dates file (`facsimile_post.Inputs.dates`); the page range is the hull of the
  versions on the page, never narrower than any of them. Precision gains `open`
  (`schemas/card-record.schema.json`). `site/data/cards.json` is byte-identical after the rebuild.
- Reader: `site/dates-layer.mjs`; `site/index.html` adds a **Dates** button to the Versions menu,
  opening a table of the piece's and each version's range with what sets each end.
- `tools/check.py`: a `date ranges` step (file present and in step with its evidence).
- Tests: `tests/test_date_range.py`, `tests/dates-layer.test.mjs`; the card record date tests in
  `tests/test_card_fields.py` now go through the computed value.
- `docs/dates.md`; `docs/facsimile.md` and `README.md` updated.

Current result: every piece and page is 2014-01-01..2015-12-31 from the set estimate (no
chronology file and no confirmed witness in the repository yet); `report` finds 0 disagreements.

## Author decisions

None stated in this session. The issue text (#284) set the requirement; the Two-Clock Rule
(2026-11-25) is applied as recorded in `docs/decisions.md`.

## Plan / next steps

- Suggestion: the origin of the set estimate `2014/2015 est.` (its `written.basis` is null) is not
  recorded; once the author states its basis, record it in `set-C.json` so the evidence names it.
- Suggestion: the public build does not copy `site/data/dates.json`; released pages carry their
  dates on the card. Whether the reader's Dates view ships publicly is left to the author.

## Status

`python3 tools/check.py` OK and `python3 tools/ci_local.py` run in the pull request. No private
data, poem text or local path is committed; nothing is confirmed or sorted by code.
