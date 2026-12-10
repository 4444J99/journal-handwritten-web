# Chat record: suites-red-main-report

Date: 2026-12-10 (America/New_York).

## Produced

- `tools/suites_report.py`: the `Main is red: suites` issue now lists, per failed job, the failing test names (node `not ok`, pytest `FAILED`, unittest `FAIL:`/`ERROR:`), the last 40 lines of the failing step, the commit author and merged PR number, and whether the job failed on the previous push; redaction, body cap, one issue only.
- `report-main` in `suites.yml` runs it (adds `actions: read` and a checkout); allow-list entry for its issues grant.
- `tests/test_suites_report.py` with fixtures in `tests/fixtures/suites_report/`; TEST_INFRA.md updated (issue #761).

## Author decisions

None stated in this session. Worker task from issue #761.

## Plan / next steps

- Suggestion: watch the first real red-main issue to confirm log parsing on live logs.

## Status

Done, pull request open.
