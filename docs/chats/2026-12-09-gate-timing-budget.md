# Chat record: gate-timing-budget

Date: 2026-12-09 (America/New_York).

## Produced

- Issue #760: `tools/gate_timing.py`, the committed budget file `tools/gate-time-budget.json`, per-step timing and budget comparison in `tools/check.py` (new `--write-timings`) and per-suite comparison in `tools/ci_local.py`, a py-tests shard-weight budget against the 900 s runner limit, `tests/test_gate_timing.py`, and a section in `docs/check.md`.

## Author decisions

None stated in this session (task taken from issue #760).

## Plan / next steps

- Suggestion: after the first full CI runs, fill in `measured_s` for the ci_local suites and lower budgets that sit far above the measured value.

## Status

Issue #760 implemented; pull request awaiting cross-vendor review.
