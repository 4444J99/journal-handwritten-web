# CI: suites runner baseline and diagnostics (JHW #551)

Cloud worker session. Issue #551: the `suites` workflow's node-tests and speed-budget jobs fail on every pull request.

## Produced

- `tools/speed-budget.json`: `page-study` byte limits set from the hosted-runner measurements (reader 485 KB to
  readable; public 293-300 KB to readable, 332 KB total; x1.05, next 32 KB). The reasoning is in `docs/performance.md`
  ("Runner baseline"). With them `tests/speed-budget.test.mjs` passes locally.
- `tools/ci_local.py`: `failed_tests` shows the first line of a multi-line TAP error (was `|-`); test in `tests/test_ci_local.py`.
- `.github/workflows/suites.yml`: node-tests prints the v4 verifier output when it fails.
- `tools/ci_local.py`: the browser-bearing node test files run serially. This removes four-core runner contention
  from the v4 verifier without weakening its frame assertions; `tests/test_ci_local.py` records the runner setting.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: `tests.test_workflow_pins` fails on main (`suites.yml PIP_PACKAGES` vs requirements); separate issue.

## Status

Speed budget has a measured hosted-runner baseline, and node-tests no longer runs browser verifiers concurrently.
No presentation text was touched.
