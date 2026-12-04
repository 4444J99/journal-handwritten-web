# Tests that survive Dependabot (JHW #553)

Cloud worker session. Issue #553 asked that tests stop asserting literal GitHub Action major versions.

## Produced

- `tests/test_check_workflows.py`: `action_use()` matches an action used with any pinned major tag (`@vN`); the
  external-links workflow assertions and the cache-save ordering use it instead of `@v6`.
- `tests/test_live_check_workflow.py`: the upload-artifact assertion matches `@v\d+` instead of `@v7`.
- A test rewrites the version of a fixture (`v4`, `v6`, `v99`) and shows the match holds, while an unpinned
  reference (`@main`, none) is not matched. `tests/test_workflow_pins.py` stays the single place that enforces pinning.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: `tests/test_workflow_pins.py::test_repository_workflows_are_pinned_and_synchronized` fails on main because `suites.yml` PIP_PACKAGES differs from `requirements.txt`; that is a separate fix.

## Status

Done on the issue branch; gate: `python3 tools/check.py`, the three workflow tests.
