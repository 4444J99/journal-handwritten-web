# Suites on main (JHW #621)

Worker session. Issue #621 asked for the test suites to run on main and for a red main to be reported.

## Produced

- `.github/workflows/suites.yml`: `push` to `main` and a daily `schedule` triggers; concurrency per ref,
  cancelling only pull-request runs; final job `report-main` (`issues: write` on that job only) that opens or
  edits one issue titled `Main is red: suites` listing failed jobs and the run link, and closes it when green.
- `tests/test_suites_workflow.py`: triggers, concurrency, permissions and report-job assertions.
- `TEST_INFRA.md`: section "Suites on main and the red-main issue".

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: after the first scheduled run, confirm the issue is opened and closed as described.

## Status

Implemented and gated. No presentation interface or corpus content changed.
