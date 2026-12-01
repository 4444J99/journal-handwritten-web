# Reader on a phone (JHW #315)

Cloud worker session for issue #315: the reader at 360, 390 and 430 px wide, portrait and
landscape, with headless viewport tests in `tools/ci_local.py`.

## Produced

- `site/index.html`:
  - the journal stage `#bstage` is inset by the safe areas, and `pads()` and the hand/font stage
    measure the stage instead of the window, so no journal view draws under the notch, the
    rounded corners or the home bar (found by the new test: the words sheet started under the
    top inset at 360 px);
  - note marks keep their drawing and get a 44 px hit area (`::before`); they were 16 px;
  - the menu's email field is 44 px tall (it was 37 px);
  - the notes drawer (`#notes-panel`) is a bottom sheet above the home bar on screens narrower
    than 760 px or shorter than 541 px, at most 55% of the screen tall, so its Close control is
    in thumb reach; it was anchored to the top;
  - an iOS pinch inside the facsimile view no longer triggers the journal's "pinch closed"
    gesture behind it;
  - read-only test hook `__jc.noteAnchor(page, "block-line")`.
- `site/reader-facsimile.mjs`: the scan opens fitted (whole page in view) and zooms by pinch,
  double tap and ctrl + wheel, never past true size (one scan pixel per CSS pixel, the width in
  `site/data/cards.json`); one finger pans; a double tap at true size returns to the whole page;
  the bar and panels clear the side insets in landscape. Pure parts `zoomLimits`, `clampZoom`,
  `fitSize`, `doubleTapZoom`; `state().zoom`.
- `tools/phone_audit.mjs` (`phoneAudit`: sideways scroll, controls under insets or off screen,
  tap areas by hit testing) and `tests/phone/reader-phone.test.mjs`, run by `tools/ci_local.py`
  as the new `phone-viewports` suite. Six viewports, one tab each, touch and insets emulated.
- Unit tests: zoom functions in `tests/test_reader_facsimile.mjs`; the suite plan in
  `tests/test_ci_local.py`.
- Docs: `docs/integration/reader-phone.md`, a Zoom section in
  `docs/integration/reader-facsimile.md`, README gate section.

Verified: the phone test fails when the stage inset is removed and when the zoom limit is raised
above true size, and passes with the changes.

## Author decisions

None stated in this session. The issue text (#315) set the requirement.

## Plan / next steps

- Suggestion: the search, info and help panels are still anchored to the top on a phone; if the
  author wants them in thumb reach too, they can take the same bottom-sheet rule as the notes
  drawer.
- Suggestion: a check on a physical phone (owner checks, #104) remains the acceptance for real
  notches and real touch; this test emulates both.

## Status

Branch `workforce/315-phone-reader`; pull request closes #315.
