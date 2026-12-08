# Chat record: sw-update-activate-wait

Date: 2026-12-08 (America/New_York).

## Produced

- Main went red on `suites` / `node-tests` (#734, run 47984820224): `FAIL sw update after the update only jhw-v3-next may remain, found jhw-v3, jhw-v3-next`. A re-run went green; local reproduction failed 1 of 5 runs with the same assertion.
- Root cause: (1) `site/sw.js` only called `skipWaiting()` after every optional precache finished, delaying `activate`; (2) an outgoing worker's in-flight `store()` could recreate A after `activate` deleted it, so both A and B stayed for the whole check window; (3) the verifier treated "B exists + some activated controller" as done too early.
- Fix: resolve install after the atomic core; skip `store()` when this version's cache is gone and another remains; poll in `tools/verify_sw_update.mjs` until only B remains with a settled registration; wait for optional precache to settle in `tools/verify_offline_reader.mjs` before going offline. Unit coverage for early `skipWaiting` and the outgoing-store guard. Documented in `docs/performance.md`. Workforce #735.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: none beyond cross-vendor review of the PR.

## Status

Pull request ready for review.
