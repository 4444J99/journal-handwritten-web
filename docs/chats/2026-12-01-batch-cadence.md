# Hand-off batch: posting times from the author's stated cadence

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #411.

## Produced

- `release/facsimile/cadence.json` (`versforms.cadence.v1`): `start`, `times`, `per_set`, `source`,
  `stated`, every value null, with a `_doc` saying it is written only on the author's word.
- `tools/facsimile_batch.py`: `write` reads the record; while it is null the batch is unchanged
  (byte for byte, `time` null); once it is complete each row takes the next slot, set by set and day
  by day from `start`, `day` is re-derived, the manifest carries the record under `cadence` and
  `HANDOFF.md` names its source. `check` rejects a time set while the record is null and a set, day or
  time that differs from the record's slot. New `cadence` subcommand validates the record; `--cadence
  FILE` on every subcommand.
- `tools/check.py`: new step "cadence" (record shape: all null, or all present and valid).
- Tests in `tests/test_facsimile_batch.py` (class `Cadence`): null record gives the current batch byte
  for byte; a fixture cadence (`09:00`, `12:00`, `15:00`) gives the expected day and time per row
  across two days; a disagreeing time or day fails `check`; record shape errors.
- Docs: `docs/facsimile.md` ("Hand-off batch", "Posting times"), `docs/release-daily.md`.

## Author decisions

None stated in this session. The cadence stays null: #253 decision 8 ("Cadence undecided; he floated
one every three hours") is not a confirmed schedule, so the 09:00 / 12:00 / 15:00 times appear only as
a test fixture.

## Plan / next steps

- [author] State the cadence (start day, times, sets). It is then entered in
  `release/facsimile/cadence.json` with the issue or comment that states it.
- Suggestion: a set currently may span two days when the number of daily times is not a multiple of
  `per_set`; if the author wants each set kept within one day, that is a one-line change in `slot()`.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` result recorded in the pull request for #411.
