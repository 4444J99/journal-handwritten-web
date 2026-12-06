# Phone viewports: settled menu count (JHW #620)

Worker session. Issue #620: `phone-viewports` failed once with "the menu at 390 portrait: at least 4
controls checked, found 3" and passed on re-run, because the menu's controls were counted right after
the menu opened.

## Produced

- `tools/settled_count.mjs`: `settledCount(read, {min, intervalMs, timeoutMs, sleep, what})` polls a
  count every 100 ms and returns on two equal reads that meet the minimum; after 5 s it throws with the
  last count and the names of the controls found.
- `tests/reader-phone-viewports.test.mjs`: the in-page audit also returns the names of the controls it
  counted; the menu audit (`min: 4`) waits through `settledCount` before asserting.
- `tests/settled-count.test.mjs`: the helper on injected count sequences (3, 3, 4, 4 passes; always 3
  fails and lists the names; the limit; a count still changing).

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: if other browser suites count controls right after a state change, give them the same helper.

## Status

Implemented and gated. No presentation interface or corpus content changed.
