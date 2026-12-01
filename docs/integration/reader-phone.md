# The reader on a phone (JHW #315)

Most readers arrive from Instagram on a phone. This page records what the reader guarantees at phone
sizes and how the guarantee is tested.

## What holds

At 360, 390 and 430 px wide, in portrait and in landscape (800, 844 and 932 px wide on their side),
on a phone with a notch, rounded corners and a home bar:

- **Nothing under the notch or the home bar.** The journal (`#bstage`) is laid out inside the
  safe area (`env(safe-area-inset-*)`); `pads()` and the hand/font stage measure the stage, not the
  window, so every journal view (scan, words, study, revisions, hand/font) stays clear of the insets
  while the desk colour still fills the whole screen. The menu button, the menu, the panels and the
  facsimile view (its bar and its panels, on all four sides) keep their controls inside the safe
  area. The constellation canvas is a full-screen pan-and-zoom surface whose fitted view is cropped
  at every edge by design; it is not a control and is not held to the insets.
- **Tap areas of at least 44 x 44 CSS px.** Measured by hit testing, so an enlarged invisible hit
  area counts and a neighbour drawn on top does not. Note marks keep their small drawn circle and
  get a 44 px hit area from a `::before`; the email field in the menu is 44 px tall. Inline links
  inside running text are exempt (WCAG 2.5.8).
- **No sideways page scroll** in any state tested.
- **The notes drawer is in thumb reach.** On a screen narrower than 760 px or shorter than 541 px,
  the note panel (`#notes-panel`) is a sheet on the bottom edge, above the home bar, at most 55% of
  the screen tall (its text scrolls inside it), so its Close control is in the lower part of the
  screen. On larger screens it stays where the other panels are.
- **Pinch and double-tap zoom on the facsimile scan, never past true size.** See
  [reader-facsimile.md](reader-facsimile.md#zoom). The page itself never zooms; a pinch inside the
  facsimile no longer counts as the "pinch closed" gesture that returns from the journal (iOS
  `gesturechange`).

## Test

`tests/phone/reader-phone.test.mjs`, run by `tools/ci_local.py` as the `phone-viewports` suite (or
directly: `node --test tests/phone/`). Headless Chrome, offline, the reader served from this
checkout. For each of the six viewports, in a fresh tab, with touch input and safe-area insets
emulated (`Emulation.setSafeAreaInsetsOverride`; portrait top 47 / bottom 34 px, landscape left and
right 47 / bottom 21 px):

1. first screen; the menu, opened and closed by taps and audited a screenful at a time;
2. the journal (words view of `diary1`) with one note mark;
3. the notes drawer, opened by a tap on the mark: audited, bottom edge within 16 px of the safe
   bottom, close control centred in the lower two thirds, clear of the side insets; closed by a tap;
4. the facsimile view, opened from the menu by taps: opens fitted (whole page in view, scale 1);
   the zoom limit equals the scan's width in `site/data/cards.json` over the fitted width (and the
   scan file's own width equals that value); two pinches far outward stop exactly at true size and
   leave the page unzoomed; two pinches inward return to the fitted size and no smaller; a double
   tap goes to true size and a second one back to the fitted page; the card panel audited and the
   view closed by a tap.

Each audit is `tools/phone_audit.mjs` `phoneAudit` (rules `hscroll`, `inset`, `offscreen`,
`target`). When the audit walks a scrolling container, every control in it must have been measured
at one of the scroll positions, so a control cannot pass by never being in view.

The public notes sidecar ships empty, so the test serves a one-record technical fixture in place of
`data/notes.json`, anchored to the first line of `diary1` through the read-only test hook
`__jc.noteAnchor(page, "block-line")`. The fixture exists only in the test file.

Without Chrome (`CHROME_BIN`, else the Playwright headless shell, else macOS Chrome) the test skips
and `ci_local.py` lists the reason.
