# Chat record: workforce-771-workflow-audit-assign

Date: 2026-12-09 (America/New_York).

## Produced

- Checked workforce #771 against origin/main `0845d56` (the #764 merge). `FOO=$TOKEN some-command` is not reported as a command-line secret. `FOO="a b" cmd $TOKEN` keeps the quoted value whole and flags `TOKEN` because it is an argument. `workflow.get(True)` is not in `tools/workflow_audit.py`, and the loader comment no longer says PyYAML reads `on` as `True`.
- Added regression tests: a prefix assignment is environment, a quoted value with a space is not cut, and an unquoted `on:` stays a string so `pull_request_target` is still detected.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggested next step: review and merge after the repository check passes.

## Status

Issue #771 regression tests added. `tests/test_workflow_audit.py`: 36 passed. `python3 tools/check.py`: OK. Pull request ready for review.
