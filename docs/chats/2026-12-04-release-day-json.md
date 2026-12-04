# release_day --json (JHW #521)

Cloud worker session. Issue #521 asked for the daily run's summary as machine-readable JSON.

## Produced

- `tools/release_day.py --json PATH` (`-` for stdout, then the printed text goes to stderr): writes
  recorded (id, page, date), slated_today, held, failing (step, message), runway, check_py_write_needed,
  git_add, exit_code, day, pace and write. Without `--json` the printed output is unchanged. A usage
  error exits 64 before the run and writes no JSON.
- `schemas/release-day-summary.schema.json`, checked with the `check` function of `tools/card_fields.py`.
- `tests/test_release_day.py`: `JsonSummary` cases proving the JSON equals the printed summary for a
  recorded day, a held day and a failing step, plus unchanged text, stdout mode, usage errors, schema.
- `docs/release-daily.md`: a "The summary as JSON" section naming the file, fields and exit codes.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: the daily worker reads `failing` and `exit_code` to decide whether to notify, and
  `git_add` to decide whether to commit `release/facsimile/posted.json`.

## Status

Implemented; gate and tests pass (see the pull request). No presentation text was touched.
