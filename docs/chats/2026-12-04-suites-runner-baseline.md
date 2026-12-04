# CI: suites runner baseline and diagnostics (JHW #551)

Cloud worker session. Issue #551: the `suites` workflow's node-tests and speed-budget jobs fail on every pull request.

## Produced

- `tools/speed-budget.json`: `page-study` byte limits set from the hosted-runner measurements (reader 485 KB to
  readable; public 293-300 KB to readable, 332 KB total; x1.05, next 32 KB). The reasoning is in `docs/performance.md`
  ("Runner baseline"). With them `tests/speed-budget.test.mjs` passes locally.
- `tools/ci_local.py`: `failed_tests` shows the first line of a multi-line TAP error (was `|-`); test in `tests/test_ci_local.py`.
- `.github/workflows/suites.yml`: node-tests prints the v4 verifier output when it fails.

## Author decisions

None stated in this session.

## Plan / next steps

- Not resolved: the node-tests failure "the v4 site verifier passes on site/ ..." could not be reproduced (it passes here,
  also with two CPUs). The CI log had no error text; the next run now prints it. Suggestion: fix from that output.
- Suggestion: `tests.test_workflow_pins` fails on main (`suites.yml PIP_PACKAGES` vs requirements); separate issue.

## Status

Speed budget fixed; node-tests diagnosed only. `python3 tools/check.py` passes. No presentation text was touched.
