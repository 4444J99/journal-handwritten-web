# Chat record: offline-precache-red

Date: 2026-12-07 (America/New_York).

## Produced

- Main red on `suites` / `node-tests` since the offline reader tests landed (#655, #681, #682): the test "the browser check fails when a reader module is missing from the precache" saw the verifier print `PASS offline reader desktop`.
- Root cause, found locally with Playwright 1.57 / Chromium 143: `context.setOffline(true)` does not reach fetches made by the service worker. With `piece-nav.mjs` dropped from `PRECACHE_OPTIONAL`, the worker cache held no copy (cache keys dumped before going offline), yet the worker's network-first fetch still reached the test server during the "offline" reload and returned 200. So no request failed and nothing was logged. The probe page (#673) was working; runtime caching was not the cause.
- `tools/verify_offline_reader.mjs` now also makes the test server drop every request while a reload is offline, so only the worker's cache can answer. The unmutated site still passes at both viewports; both mutations (index.html and piece-nav.mjs out of the precache) fail as the tests expect.
- `CHANGELOG.md` regenerated with `tools/changelog.py --write` for the five merges it lacked.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: `tools/verify_sw_update.mjs` also relies on `context.setOffline`; check whether its offline step has the same gap.

## Status

Pull request open as a draft.
