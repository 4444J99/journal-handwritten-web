# Merged remote branch report (JHW #558)

Worker session. Issue #558 requested a deletion-free report of remote branches already merged into
main, for an operator to review and remove outside the worker proxy.

## Produced

- `tools/branches.py`: GitHub REST report through `gh api`, plus a local-Git-only mode. It identifies
  merged pull requests and tips that are ancestors of main, reports pull-request number and age,
  supports JSON output, and prints but never executes deletion commands.
- `tests/test_branches.py`: fake Git history, fake REST response, and JSON-output coverage.
- Review fixes: API ancestry is accepted only for matching local/API tips; merged pull requests
  must match the branch, repository and selected base; deletion commands name `refs/heads/`
  explicitly. Regression tests cover stale refs, unrelated pull requests and same-named tags.
- `docs/merged-branches.md`: operator runbook, including refresh, offline and JSON procedures and a
  separate human-review step before any deletion.
- Regenerated `docs/tools.md` with the new tool.

## Author decisions

None stated in this session.

## Plan / next steps

- The operator may run the report after fetching and independently approve any printed commands.

## Status

Implemented and gated. No branch was deleted and no presentation interface or corpus content changed.
