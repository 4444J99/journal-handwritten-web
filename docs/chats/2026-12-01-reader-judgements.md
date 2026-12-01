# Readers' judgements of form and mode

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #421 (from #253
decision 11 and #207).

## Produced

- `tools/reader_judgements.py`: `add` appends one reader assignment (page, field, value, date,
  source); `vocab add` and `threshold set` for the operator to run on the author's word; `tally`
  counts each value per page and field; `apply` carries a value past the threshold into
  `release/facsimile/judgement.json` as `{value, by: "readers", count}`, never over an author value;
  `check` validates the record and that it only appended to `origin/main`'s.
- `release/facsimile/reader-judgements.json`: empty `entries`, `threshold: null`, vocabulary seeded
  with the author's #253 examples. `schemas/reader-judgements.schema.json`.
- `tools/check.py` runs the check (`READERS` lines). `tools/facsimile_post.py` `load_judgement` and
  `schemas/card-record.schema.json` accept `count` on a readers' entry.
- `tests/test_reader_judgements.py`: vocabulary refusal, append-only, an author value surviving
  `apply`, nothing applied while the threshold is null, no name fields and the public guard's line
  rules on a written record.
- `docs/facsimile.md`: the readers' path, next to the judgement section.

## Author decisions

None stated in this session. The threshold and the word for readers stay Left open 10
(`docs/decisions.md`); nothing here sets them.

## Plan / next steps

- Open for the author (Left open 10): the threshold (3, 5, or both with different meanings, #207)
  and the word for readers. Until then `apply` writes nothing.
- Suggestion: if the author wants both 3 and 5 to mean different things, `threshold` could become
  a pair; the record itself would not change.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` run before the pull request; results are
  listed there.
- Merged as #437. A follow-up pull request carries the last review fix, which landed after the
  merge: a base record that cannot be read is a check failure, and `tools/check.py` prints which
  base it compared with.
