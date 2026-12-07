# Chat record: fresh-build-check

Date: 2026-12-07 (America/New_York).

## Produced

- `tools/fresh_build_check.py`: builds the public site from a clean clone of HEAD (twice) and from the working tree, and fails on differing files or sums or on absolute paths in the output (issue #678).
- `tests/test_fresh_build_check.py` on a fixture repository; the `fresh-build` suite in `tools/ci_local.py` and a job in `.github/workflows/suites.yml`; documented in `docs/check.md`.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: extend the check to a non-empty release list once one exists.

## Status

Done; pull request open for review.
