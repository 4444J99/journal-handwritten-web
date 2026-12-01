# Witness model (JHW #268)

Cloud worker session for issue #268: the data structure for Photos, Notes and later notebooks.

## Produced

- `schemas/witness-record.schema.json`: one witness record (source kind, capture date with its
  precision and the source of the date, device, city-level place, link to a piece or version
  with relation `shows` or `predates`, status and author decision). Closed shape.
- `source/witnesses.json`: the register, empty.
- `tools/witnesses.py`: `validate` (shape, privacy guards, links against `site/data/j.json`),
  `chronology` (orders a piece's confirmed witnesses; earliest and latest possible date with the
  evidence for each bound, per piece and per version), `build` (reader sidecar from confirmed
  records only), `template` (a blank `pending_review` record). Scan witnesses never bound a date
  (Two-Clock Rule).
- `site/data/witnesses.json` (generated, empty) and `site/witnesses-layer.mjs`; `site/index.html`
  loads them fail-soft and adds a **Witnesses** button to the Versions menu, shown only when the
  piece in view has a confirmed witness, opening a plain table in date order.
- `tools/check.py`: a `witnesses` step (register valid, sidecar in step).
- Tests with fixtures only: `tests/test_witnesses.py`, `tests/witnesses-layer.test.mjs`.
- `docs/witnesses.md`.

- Follow-up after review of PR #277 (two findings by the Codex reviewer, both reproduced):
  validation now refuses a record missing a required key (a missing `captured.value` had
  passed and then crashed `build` and `chronology`), and a register that is not a JSON object
  (`null` had passed `check` and let `build --write` empty the sidecar). Tests for both.

## Author decisions

None stated in this session. The issue text (#268) set the requirement; it cites the author's
statements in #199 and #207 (multiple sources; witnesses date earlier writing; the author
confirms each link) and the Two-Clock Rule of 2026-11-25.

## Plan / next steps

- Suggestion: `source/witness_links.json` (the matcher's output, `tools/match_witnesses.py`) and
  this register overlap; once the author confirms links, a converter from confirmed links to
  witness records would let one chronology serve both.
- Suggestion: the public build does not ship the witness sidecar until the author answers open
  question 8 (whether device and place appear publicly, and at what level).

## Status

`python3 tools/check.py` OK. `tools/ci_local.py` compared against `main` in the pull request.
Nothing is confirmed; no private data, poem text or local path is committed.
