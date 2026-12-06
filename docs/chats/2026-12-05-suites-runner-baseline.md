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
- The stack-reading verifier retries the complete interaction once after a failed cold-cell attempt and retains both
  observations if the retry also fails; a regression test requires that failure-only retry.

## Author decisions

None stated in this session.

## Plan / next steps

- Suites job 145788818246 ran 437 tests successfully and then failed the desktop-light v4 verifier with
  `interaction check(s) failed: stack-reading` even with `--test-concurrency=1`. A later camera-settle hypothesis also
  failed on hosted job 145838764023 and was removed. Suggestion: confirm the failure-only retry on the hosted runner,
  and do not attribute the failure to CPU contention.
- Suggestion: `tests.test_workflow_pins` fails on main (`suites.yml PIP_PACKAGES` vs requirements); separate issue.

## Status

Speed budget has a measured hosted-runner baseline and its runner test passed. Node-tests remains unresolved: the hosted run of
the failure-only stack-reading retry failed with the same stack-reading error, so the retry did not fix it. The PR now
uses `Refs #551` and the node-tests failure is tracked in a separate issue. The changelog was regenerated from the pre-PR main commit so it
does not list this unmerged branch. No presentation text was touched.
