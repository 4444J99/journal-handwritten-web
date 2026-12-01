# The reader on a phone: gestures, safe areas, one-handed use

Date: 2026-12-01 (America/New_York). Cloud worker run for issue #315.

## Produced

- Facsimile view (`site/reader-facsimile.mjs`): zoom on the scan by pinch, double tap, ctrl+wheel
  and the + − 0 keys, from fitted up to true size (one scan pixel per CSS pixel) and never past it;
  the page itself never zooms. Pure functions `maxZoom`, `clampZoom`, `pinchZoom`, `isDoubleTap`,
  `doubleTapZoom`; `attachZoom` wires them to the panel; `state()` reports `zoom` and `zoomMax`.
  The bar and panels now respect the left and right safe-area insets (the close button sat under the
  notch in landscape).
- Coordinates dialog (`site/reader-coords.js`): on a phone (narrower than 768 px, or landscape at most
  500 px high: `PHONE_QUERY`) it fills the screen inside the safe area, its bar (Close, Labels,
  Notes, Copy link) sits at the bottom within thumb reach, the notes drawer opens above it (portrait)
  or as a right-hand column (landscape), and the loupe docks above the bar. Buttons and chips are
  at least 44 px (they were 40).
- Reader (`site/index.html`): a revealed note rises from the bottom edge on a phone; each note mark
  on a text line has a 44 px tap area without changing the line's layout.
- `tests/reader-phone-viewports.test.mjs`: headless Chrome as a touch phone at 360, 390 and 430 px, portrait
  and landscape, with notch and home-bar insets; run by `tools/ci_local.py` as the new
  **phone-viewports** suite (kept out of node-tests). `tests/test_ci_local.py` covers the suite plan.
- Docs: `docs/reader-phone.md` (new), `docs/integration/reader-facsimile.md`,
  `docs/integration/reader-coordinates.md`, README gate section. Checksum shards rewritten.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: confirm on a physical phone (owner checks, #104): pinch and double tap on the
  facsimile scan, a revealed note, and the coordinates dialog's bottom bar.

## Status

- Gate results are in the pull request.
