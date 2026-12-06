# Workforce queue: release_day --preflight end-to-end fixture and per-day slots (#602)

## Produced

- Issue #602 claimed (`taken` label, comment).
- `tools/release_day.py` `preflight`: checks every one of today's `--per-day` slots (output folder of each), and reports when fewer ready pages exist than slots.
- `tests/test_release_day_preflight.py`: `PreflightEndToEnd` runs the real `Inputs`, `queue_runway.classify` and `fp.build` over the repository's page data (a held page ahead of a ready page; a caption over the limit via the real gate; an existing output folder; too few ready pages), with the checkout and posting log in a temporary repository. Plus two mock tests for `--per-day` above 1.

## Author decisions

None in this session.

## Plan / next steps

- Suggestion: after cross-vendor review of the head commit, merge.

## Status

Complete on the branch; not merged by me. `tests.test_release_day_preflight` and `tests.test_release_day` pass.
