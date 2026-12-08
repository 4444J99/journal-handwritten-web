# Chat record: reader-test-boot-races

Date: 2026-12-07 (America/New_York).

## Produced

- Issue #728 (main red on `suites` at 55add420, run 47955725946): none of the three failures came from #706, which touched no site or test file the reader uses. All three are races in the tests, and each can be made to fail on demand.
- `tests/reader-phone-viewports.test.mjs` and `tests/reader-search.test.mjs` started working as soon as the page was "complete" and `window.__jc.book` existed, but `boot()` was still loading data. A menu opened early was closed again when boot applied the hash; a query typed early reached a search layer that was not yet listening. Both tests now wait for `window.__jc.booted`, and their test servers answer `data/j.json` (phone viewports) and `data/search.json` (search) 300 ms late, so a test that acts before boot fails on every run instead of now and then.
- `tests/reader-data-failure.test.mjs`: the journal opens on the page nearest the middle of the drifting constellation, which can be the last page (`diary63a`), where one ArrowRight has nowhere to go. The test now steps with ArrowLeft from the last two pages, and a second case opens the journal on the last page by its address.

## Author decisions

None stated in this session.

## Plan / next steps

- `tests/reader-cite.test.mjs`, `reader-coords-dialog.test.mjs`, `reader-facsimile.test.mjs` and `reader-sizes.test.mjs` use the same early "reader boot" wait; move them to `window.__jc.booted` if they ever flake.
- `reader-phone-viewports` has a second race at the coordinates dialog's notes drawer on 360 portrait (the bar's buttons audited 4 px under the home bar, about 4 runs in 10 on a slow local machine, not seen in the failed CI run): wait for the bar to stop moving before the audit.

## Status

Issue #728 fixed on a branch; pull request awaiting checks.
