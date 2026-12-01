# Readers' judgements of form and mode (JHW #421)

Cloud worker session for issue #421: the readers' path into a page's judgement fields.

## Produced

- `tools/reader_judgements.py`: `add` (one reader assignment: page, field, value, date, source),
  `vocab add` (a new term, on the author's word), `tally [--page P]`, `apply [--dry-run]`, `check`.
  Values outside the vocabulary are refused with exit 2. Entries are append-only (numbered, each
  carrying the sha256 of the entry before it; `check` also compares with the committed version).
- `release/facsimile/reader-judgements.json`: empty `entries`, `threshold: null`, vocabulary seeded
  with the author's examples from #253. No commenter name, handle, comment text or link is stored.
- `schemas/reader-judgements.schema.json`; `tools/check.py` runs the new check
  (`reader judgements: N problem(s)`), including the file against the schema.
- `tools/facsimile_post.py` `load_judgement` and `schemas/card-record.schema.json` accept an
  optional whole-number `count` on a `by: readers` value (refused on an author's value).
- `tests/test_reader_judgements.py`: vocabulary refusal, append-only, an author value surviving
  `apply`, nothing applied while `threshold` is null, ties, the card reading an applied value,
  and the public guard finding nothing in a full record.
- `docs/facsimile.md`: documented next to the judgement section.

## Author decisions

None stated in this session. The issue cites #253 (judgement fields are assigned by the author, by
readers, or stay null) and #207 (the 3 and 5 thresholds, Left open 10).

## Plan / next steps

- Suggestion: a tie between leading values applies nothing; the author may want another rule when
  he sets the threshold.
- The threshold and the word for readers stay with the author (Left open 10); nothing is applied
  until he sets it.

## Status

`python3 tools/check.py` OK; `python3 tools/ci_local.py` results are listed in the pull request.
