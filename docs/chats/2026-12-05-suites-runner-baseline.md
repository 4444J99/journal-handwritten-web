# CI: suites runner baseline and diagnostics (JHW #551)

Cloud worker session. Issue #551: the `suites` workflow's node-tests and speed-budget jobs fail on every pull request.

## Produced

- `tools/speed-budget.json`: `page-study` byte limits set from the hosted-runner measurements (reader 485 KB to
  readable; public 293-300 KB to readable, 332 KB total; x1.05, next 32 KB). The reasoning is in `docs/performance.md`
  ("Runner baseline"). With them `tests/speed-budget.test.mjs` passes locally.
- `tools/ci_local.py`: `failed_tests` shows the first line of a multi-line TAP error (was `|-`); test in `tests/test_ci_local.py`.
- `.github/workflows/suites.yml`: node-tests prints the v4 verifier output when it fails.
- `node-tests` remains serial to limit simultaneous browser and process load. The hosted run proved this is not a
  fix for the v4 verifier failure, and the setting is not recorded as one.

## Author decisions

None stated in this session.

## Plan / next steps

- Not resolved: suites job 145788818246 ran 437 tests successfully and then failed the desktop-light v4 verifier
  with `interaction check(s) failed: stack-reading` even with `--test-concurrency=1`. Suggestion: diagnose that
  interaction failure from a runner where it reproduces; do not attribute it to CPU contention without evidence.
- Suggestion: `tests.test_workflow_pins` fails on main (`suites.yml PIP_PACKAGES` vs requirements); separate issue.

## Status

Speed budget has a measured hosted-runner baseline and its runner test passed. Node-tests remains unresolved. The
stale changelog that made every suite job red was refreshed in this follow-up. No presentation text was touched.
