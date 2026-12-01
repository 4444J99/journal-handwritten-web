# Phone acceptance: the reader on an iPhone

Technical note for issue #14 ("Real-iPhone test of the merged piece"). The reader has two layers of
phone checking: an automated one that runs with the other tests, and a short hands-on pass that only a
physical iPhone can give. Neither layer changes the work or decides anything about it.

## 1. Automated: emulated iPhones

`tests/reader-phone.test.mjs` serves `site/` from the checkout and opens it in headless Chromium under
Playwright's iPhone descriptors (viewport, pixel ratio, touch, coarse pointer, mobile user agent):

| Device descriptor | Viewport (CSS px) |
|---|---|
| iPhone SE | 320 × 568 |
| iPhone 13 | 390 × 664 |
| iPhone 13 landscape | 750 × 342 |
| iPhone 15 Pro Max | 430 × 739 |

On each it checks that:

- the page loads with no script error, failed request or error response;
- nothing scrolls sideways and the canvas fills the screen;
- the work is shown alone: the only visible text at rest is the launcher's `menu` label, and the
  menu dialog is hidden until tapped (the standing presentation rule in `CLAUDE.md`);
- the menu launcher lies wholly on screen and is at least 44 × 44 CSS pixels;
- a tap opens the menu wholly on screen without sideways scroll; a tap on its close button hides it
  and returns focus to the launcher.

Run it alone with `node --test tests/reader-phone.test.mjs`; `python3 tools/ci_local.py` runs it in the
`node-tests` suite. It is skipped, with the reason printed, when Playwright or its Chromium is missing.
It reads no poem text and prints none.

## 2. By hand: a physical iPhone

Emulation runs Chromium's engine, not Safari's WebKit, and has no notch, home indicator, collapsing
address bar, real multi-touch or silent switch. These are the checks that need the author's own phone.
Open the live reader (`versforms.pages.dev`) in Safari and go down the list; each line is yes or no.

| # | Check | Why emulation cannot answer it |
|---|---|---|
| 1 | At rest, only the work and the `menu` launcher are on screen, in portrait and landscape. | Safari's toolbars and safe-area insets are real only on the device. |
| 2 | The launcher clears the home indicator; in landscape nothing sits under the notch or Dynamic Island. | `env(safe-area-inset-*)` is zero in emulation. |
| 3 | Scrolling the Safari address bar away and back does not cut off the menu or the canvas. | `svh`/`dvh` change only with the real toolbar. |
| 4 | One-finger drag moves the constellation; pinch zooms it; the page itself never zooms or bounces. | Real multi-touch and Safari's own gesture events. |
| 5 | Long-press on a line opens the magnifier, and no text-selection callout or image menu appears. | iOS callouts are native. |
| 6 | Tap a focused line to open it in the journal; swipe turns pages; pinch inward returns to the constellation. | Same. |
| 7 | Open the menu, change a setting, close it; the canvas behind it does not move. | Touch passing through overlays is engine-specific. |
| 8 | Rotate the phone with the menu open and with a page open; the layout follows without reload. | Real rotation events. |
| 9 | With Settings → Accessibility → Motion → Reduce Motion on, the menu opens without animation. | Device setting. |
| 10 | With Dark Mode on, the reader switches to its dark colours. | Device setting. |
| 11 | With the silent switch on, any sound the reader offers stays silent until asked for. | Hardware switch. |
| 12 | Share → Add to Home Screen, open from the icon: the reader fills the screen and works offline after one online visit. | Standalone mode and the service worker under WebKit. |

## Recording the result

Write the result as `docs/verification/phone-YYYY-MM-DD.md`: the iPhone model, iOS version, Safari
version, and for each numbered check `yes`, `no` or `not tried`, with a short note for each `no`
(a screenshot may go beside it if it shows no poem text the site does not already show). A `no`
becomes an issue against the reader. Until such a file exists, physical-iPhone acceptance has not
been established, whatever the automated layer reports.
