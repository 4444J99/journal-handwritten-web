# CI: ci_local suites on pull requests (JHW #503)

Cloud worker session. Issue #503 asked for the other `tools/ci_local.py` suites to run on pull requests.

## Produced

- `.github/workflows/suites.yml`: one job per suite (py-tests, node-tests, studio-cf-py, studio-cf-node,
  release-gate, phone-viewports, speed-budget), each `python3 tools/ci_local.py --only <suite>`;
  Chromium installed for the two browser suites. `check.yml` is unchanged.
- `tests/test_suites_workflow.py`: every ci_local suite name appears as a job; setup steps per job.
- `TEST_INFRA.md`: the jobs, and what does not run on the runner and why.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: if a job proves flaky on the runner, record the cause in `TEST_INFRA.md` rather than disabling it.

## Status

Implemented; `python3 tools/check.py` passes. No presentation text was touched.
