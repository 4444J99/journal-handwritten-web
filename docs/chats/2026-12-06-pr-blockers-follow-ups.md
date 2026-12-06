# Pull request blocker report follow-ups

## Produced

- Issue #609, applied as a delta on main after #601 merged: a separate CodeRabbit status line for every pull request (from its latest review of the head).
- Review-state precedence by comment creation time and id, unaffected by later edits.
- Pagination of pull request reviews; main already pages open pulls, check runs and statuses.
- `tools/review_gate.py` orders state markers by creation time too, so the report and the merge gate agree.
- Regression tests for CodeRabbit reporting and creation-time ordering.

## Author decisions

None in this session.

## Plan / next steps

None.

## Status

Complete; `tests.test_pr_blockers` and `tools/check.py` pass. The browser-dependent Node tests were not run in this environment.
