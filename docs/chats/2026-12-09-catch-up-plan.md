# Chat record: catch-up-plan

Date: 2026-12-09 (America/New_York).

Worker session for issue #759 (posting catch-up plan after a gap).

## Produced

- `tools/catch_up.py`: read-only plan after a posting gap. From `release/facsimile/posted.json`, the `tools/posting_gap.py` threshold and the queue in notebook order it prints (text or `--json`) the days missed, the packages ready that pass the lighter gate and platform limits placed one to two a day over the next 7 days, each package's build and record commands from `docs/release-daily.md`, the packages held with their reasons, and whether the runway is exhausted. It never posts and never writes `posted.json`; a missing or malformed record is refused (exit 64).
- `tools/release_day.py --catch-up`: runs the same plan (cannot be combined with `--write`, `--record` or `--preflight`).
- `docs/release-daily.md`: "After a gap" section. `docs/tools.md` regenerated.
- `tests/test_catch_up.py`: fixtures for no gap, short gap, long gap, a held package, an empty queue, an exhausted runway, a set of three not finished, year boundary, leap day, New York time zone, malformed or missing record, quoted and non-ASCII paths, and determinism; command tests on the real export with temporary copies of the record. Weight added in `tools/py-test-weights.json`.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: at `--per-day 3` the plan holds an unfinished trailing set of three as "set not finished"; if the author means something else by an unfinished set, the rule in `plan()` changes there.

## Status

Implemented and gated; pull request awaiting cross-vendor review.
