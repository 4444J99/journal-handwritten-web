# The reader on a phone

Technical document (issue #315). It contains no editorial content.

Most readers arrive from Instagram on a phone, so the reader (`site/index.html` and the dialogs it
opens) is tested as a touch phone at **360, 390 and 430 px wide, each in portrait and landscape**, with
the safe-area insets of a notched phone: 47 px status bar and 34 px home bar in portrait; 47 px notch
on each side and a 21 px home bar in landscape.

## What holds at every one of those viewports

| Requirement | How the reader meets it |
|---|---|
| Nothing clipped under the notch or the home bar | `viewport-fit=cover`; every fixed control is placed with `max(…, env(safe-area-inset-*))`. The facsimile view pads its bar and panels on all four sides; the coordinates dialog pads itself by the insets on a phone. |
| Tap targets at least 44 × 44 px | Reader buttons are 48 px; facsimile and coordinates buttons 44 px. A note mark on a text line keeps its small drawn size but has a 44 px tap area (`.note-mark::after`). The words inside the coordinates dialog are inline text and keep the line's height, as inline targets may (WCAG 2.5.8). The marks drawn over a scan are pointers only (`pointer-events: none`); the same notes are buttons on the text lines. |
| Pinch and double-tap zoom on the facsimile, never past true size | The scan panel of the facsimile view (`site/reader-facsimile.mjs`, `attachZoom`): pinch, double tap, ctrl+wheel and + − 0, from fitted up to one scan pixel per CSS pixel. The page itself never zooms (`touch-action: pan-x pan-y` on the panel). See `docs/integration/reader-facsimile.md`. |
| The notes drawer reachable by thumb | A revealed note (`#notes-panel`) rises from the bottom edge on a phone. In the coordinates dialog the bar with **Notes (n)** sits at the bottom and the drawer opens above it (portrait) or as a right-hand column (landscape); the loupe docks above the bar. |
| No horizontal page scroll | Checked in every state below. |

"Phone" in CSS: the reader's panels switch below 760 px wide; the coordinates dialog and the note
panel also treat a landscape screen at most 500 px high as a phone (`PHONE_QUERY` in
`site/reader-coords.js`).

## The test

`tests/reader-phone-viewports.test.mjs`, run by `tools/ci_local.py` as the **phone-viewports** suite. For each
viewport it opens a fresh tab in headless Chrome with `Emulation.setDeviceMetricsOverride` (mobile,
device scale 3), `Emulation.setTouchEmulationEnabled` and `Emulation.setSafeAreaInsetsOverride`
(Chrome 136 or later), and checks:

1. the journal page as a visitor lands on it, and the open menu;
2. a note mark in the text view (its tap area reaches 20 px from its centre on every side), a tap
   on it, and the revealed note sitting on the bottom edge, in the lower part of the screen in portrait;
3. the facsimile view on the page with the widest scan: each panel, double tap to true size and back,
   a wide pinch stopping at true size, a closing pinch back to fitted, + and 0;
4. the coordinates dialog on the first addressable version with its notes drawer and loupe.

In every state: no horizontal page scroll, the page not zoomed, every visible control (clipped to
its scrolling ancestors) at least 44 px and outside the inset areas. Pages, lines and words come
from `site/data` at run time; the one fixture note served as `data/notes.json` has a fixed
technical label. Chrome is found via `CHROME_BIN`, Playwright's headless shell under
`~/.cache/ms-playwright` or `/opt/pw-browsers`, or the macOS Chrome app; without one the test
skips with that reason.

`tests/reader-phone.test.mjs` (issue #14, `docs/phone-acceptance.md`) is a separate, earlier test of
the landing page under Playwright's iPhone descriptors; it runs in node-tests. Neither replaces a check
on a physical phone (owner checks, #104; the hands-on list in `docs/phone-acceptance.md`).
