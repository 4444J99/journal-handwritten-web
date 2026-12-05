# Reader in WebKit on phone viewports (JHW #555)

Run: 2026-12-05, `tools/verify_webkit.mjs`, Playwright 1.57 WebKit 26.6 (Linux build) against Chromium 158, over `site/`.
Reproduce: `npx playwright install webkit`, then `python3 tools/ci_local.py --only webkit`
(or `node tools/verify_webkit.mjs --engine webkit|chromium --json-out FILE`).

## What was run

12 cells: widths 360, 390, 430 px, portrait and landscape, light and dark; touch, 3x, mobile. Per cell:
the reader boots; no console or page errors, failed requests or HTTP 4xx/5xx; `prefers-color-scheme` follows
the context; no sideways page scroll, page scale 1 and no control under 44 px on the journal page, with the
menu open, and in the facsimile view; the launcher opens the menu by tap, Close and Esc shut it.

## Result

| | WebKit 26.6 | Chromium 158 |
|---|---|---|
| cells clean | 12 of 12 | 12 of 12 |
| control counts, scroll widths, page scale, tap and Esc outcomes | identical to Chromium | baseline |

No difference between the engines was found in these checks.

## What this does not cover

- It is a stand-in. It is not Safari on an iPhone and does not replace the author's own device check, which stays listed as the author's in `docs/plan.md`.
- Safe-area insets (notch, home bar): not emulable in WebKit under Playwright; they stay with the Chrome-only `phone-viewports` suite.
- Pinch and double-tap zoom, and the note panel and coordinates dialog: driven through Chrome's touch protocol in `phone-viewports`; not repeated here.
- The v4 verifier (`tools/verify_site.mjs`) is bound to the Chrome DevTools Protocol. This pass repeats its menu checks (open by tap, Close, Esc) and the theme check in WebKit, not the whole v4 list (zoom cap, upright, stack reading).
