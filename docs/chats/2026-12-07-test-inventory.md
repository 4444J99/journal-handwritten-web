# Chat record: test-inventory

Date: 2026-12-07 (America/New_York).

## Produced

- `tools/test_inventory.py` and the `test-inventory` check: every tool has a test that imports or runs it, or a reasoned entry in `tools/test-inventory-allow.json`; the list can only shrink (issue #680).
- Allow list started from the real gaps (14 entries: live-browser drivers and scripts over private input).
- Five new tests for gaps: `release_canonical`, `font_rename`, `trace_reader_marks`, `build_t08_combination_fixture`, `backfill_cut_up_method`, plus `tests/test_test_inventory.py`.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: a headless-browser fixture could retire the live-browser entries one at a time.

## Status

Done; pull request open for review.
