# site/: zoom cap and upright close views, headless-Chrome verification, 2026-12-01

Technical record. The verifier only observes; nothing under `site/` was changed.

Two items of the "Merged piece v4 changes" list (`docs/plan.md`) answer findings of the author's screen-recording
review (issue #19: "zoom depth too deep with rotated close-ups"). Until this run `tools/verify_site.mjs` reported
both as NOT-EXERCISED. It now exercises them.

## Subject

- `site/index.html`: 308683 bytes, sha256 `50789a7bc00f606830940fe6af4872269f1b9cce1a84d05e987839d35e6a63b4`
- Chrome 158.0.8127.36 headless (the pre-installed Chromium), Node v22.23.5

## Commands

```
node tools/verify_site.mjs --chrome /path/to/chrome --out REPORT.md --json-out REPORT.json
node --test tests/test_site_v4_probes.mjs
```

## What is measured

The probes are in `tools/site_v4_probes.mjs`; they use only the page's own test hooks (`window.__jc`), switch to the
Lines content when the page is showing another, and put the camera and content back afterwards.

- **Zoom cap.** 24 zoom-ins of ×4 through `zoom()`, then a further ×4 and ×10⁶. Pass: the camera scale grows, then
  stops; at the cap the widest line crop measures 0.6 to 1.6 of the screen's longer side. The page sizes its cap from
  the longer side (`maxS()`), so on a portrait phone a full line is wider than the screen; the report gives both ratios.
- **Upright when close, angles kept far away, tap targets follow.** The ten tallest turned line crops at the closest
  zoom (at least 110px tall, the height at which `uprightAt()` turns a line fully upright). For each, a long-press
  through `longPressAt()`, read back with `loupe()`, at the line's centre and at points 0.42 of its length from the
  centre along the upright axis and along the line's own turned axis; then the same far away (the line 45px tall,
  below the 60px at which the page starts turning it). Pass: close, the upright-axis point hits the line and the
  turned-axis point does not; far, the reverse. A line that does not answer at its own centre (a version layer under
  another, or covered) and a probe point where a neighbour lies on top are counted as unclear, not as passes. This
  reads the page's hit test, which uses the same turn as drawing; no pixels are read.

Both checks were run against a copy of the page with `uprightAt()` returning 0 and the cap raised to 6/PAGE_H: both
reported EXERCISED-FAIL (widest line 4.04 of the longer side; 6 of 10 upright samples failed, none passed).

## Result

| item | desktop-light | desktop-dark | mobile-light | mobile-dark |
|---|---|---|---|---|
| Closest zoom capped at about one line across the screen | PASS | PASS | PASS | PASS |
| Close in, pages and lines turn upright; far views keep their angles; tap targets follow | PASS | PASS | PASS | PASS |

- Zoom cap: scale 2.048 (desktop 1280×900) and 1.3504 (phone 390×844), unchanged by further zooming. Widest line 1379px
  and 909px = 1.08 of the longer side in both; on the phone that is 2.33 screen widths, median line 1.38.
- Upright: 4 to 6 passing samples per cell, no failures; the rest unclear (hidden layers or neighbours on top).
- Pages turning upright are not measured; only line crops are.

## Also fixed in the verifier

- Its static server had no MIME type for `.mjs`, so the page's module layers (notes, search, translations,
  witnesses) failed to load with strict-MIME Log errors and console warnings. They now load; the run has no console
  errors or warnings, no Log errors and no failed requests.
- Chrome refuses to start as root with its sandbox; the verifier adds `--no-sandbox` only when running as root
  (containers, CI).

## The menu in place of the v4 bar

The v4 bar's checks (hidden at rest, shown when the pointer rests on its place, 34px above the edge, hidden 2.8s after
use, hidden when a poem opens) tested a design the author replaced on 2026-11-06 (`docs/decisions.md`: "a bold
hamburger launcher with a small handwritten `menu` label"); against today's page three of them failed in every cell.
They are retired and the verifier checks the menu instead, with real taps and key events:

| item | desktop-light | desktop-dark | mobile-light | mobile-dark |
|---|---|---|---|---|
| Menu: closed at rest; only the small launcher shows (launcher under 2% of the screen) | PASS | PASS | PASS | PASS |
| Menu: one tap on the launcher opens it | PASS | PASS | PASS | PASS |
| Menu: Close shuts it and returns focus to the launcher | PASS | PASS | PASS | PASS |
| Menu: Esc shuts it | PASS | PASS | PASS | PASS |
| Menu: a tap outside shuts it without reaching the work | PASS | PASS | PASS | PASS |
| Menu: stays closed when a poem is opened | PASS | PASS | PASS | PASS |

The launcher measured 106×52px (0.48% of the desktop screen). Because a poem is now opened with the menu closed,
"Focus exit: Esc" and "Focus exit: one tap outside" are exercised again and pass in every cell. The whole run passes
(exit 0); the items still NOT-EXERCISED (Unfold dimming, canvas tiles, theme-switch frame, version-stack reading,
version-strip labels, the tap-on-another-poem clause) say why in the report.
