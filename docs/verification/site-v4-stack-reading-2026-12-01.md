# site/: reading a long version stack, headless-Chrome verification, 2026-12-01

Technical record. The verifier only observes; nothing under `site/` was changed.

The "Merged piece v4 changes" list in `docs/plan.md` includes: "Reading a version stack: a poem too long to read whole
opens at reading size on its first lines; wheel, drag or arrows scroll it (clamped to the poem). On a tall poem a
vertical drag scrolls instead of peeling; versions stay on the strip and [ ] keys." Until this run
`tools/verify_site.mjs` reported it as NOT-EXERCISED (the #19 ledger listed it among the items still unchecked).
It now exercises it (issue #390).

## Subject

- `site/index.html`: 328272 bytes, sha256 `f297c2d89155afc71701e17b1677af38f06fd4c1963c6f191d7ebb6beca9cce3`
- Chrome for Testing 158.0.8127.36 headless (the pre-installed Chromium), Node v22.23.5

## Commands

```
node tools/verify_site.mjs --chrome /path/to/chrome --out REPORT.md --json-out REPORT.json
node --test tests/test_site_v4_probes.mjs tests/test_verify_site_v4.mjs
```

## What is measured

`stackReadingRun()` in `tools/verify_site.mjs` collects; `judgeStackReading()` in `tools/site_v4_probes.mjs` judges.

1. The tallest stack the page knows (`tallest("s")`, else `tallest("f")`) is opened with a real tap, in the content
   that draws it (Lines for stanzas, Type for typeface blocks). The prior content is restored afterwards.
2. Read through the page's hooks: `stack()` (versions, front version, peel target), `stackBounds()` (sheet size,
   scroll range, whether it is too tall to read whole) and the camera.
3. From the opened view, each with real CDP input and the camera put back on the first lines in between:
   one wheel notch (`mouseWheel`, deltaY 120); the down arrow; an upward drag of a third of the screen (touch on the
   phone cells, mouse on desktop); then 60 wheel events of +400 and 60 of -400.

Pass needs all of:

- the stack has at least two versions and is too tall to read whole (else NOT-EXERCISED);
- it opened within 1 screen pixel of its first lines (`stackBounds().top`);
- its scale is above the whole-sheet fit (`frameStack()`'s fit scale) and the sheet is no wider than the screen;
- the wheel notch, the arrow and the drag each moved the poem down at least 8 screen pixels;
- after the drag the front version and the peel target are unchanged (the drag scrolled, it did not peel);
- wheeling far down stops within 1 pixel of the end of the scroll range, far up within 1 pixel of the first lines;
- the controls stayed hidden throughout.

## Results

`node tools/verify_site.mjs`: exit 0, PASS; stack-reading EXERCISED-PASS in all four cells.

| cell | stack | opened | wheel notch | down arrow | drag | clamp (end / start) |
|---|---|---|---|---|---|---|
| desktop-light | s385, p020, 2 versions | 597x1403px at 0.9119 (fit 0.4503), on its first lines | 120px | 162px | 508px, no peel | 0px / 0px of a 665px range |
| desktop-dark | same | same | 120px | 162px | 554px, no peel | 0px / 0px |
| mobile-light | s385, p020, 2 versions | 338x794px at 0.5161 (fit 0.4223), on its first lines | 40px | 70px | 102px, no peel | 0px / 0px of a 102px range |
| mobile-dark | same | same | 40px | 70px | 102px, no peel | 0px / 0px |

Drag distances differ between runs because of the page's release momentum; on the phone the drag reaches the end of
the short range. The wheel notch is 40px on the phone cells because Chrome scales the emulated wheel by the device
pixel ratio (3).

## Does the check catch a regression?

`site/index.html` was changed in a working copy, the verifier run, and the file restored (`git checkout`):

- the peel guard `!stkTall() &&` removed from the vertical-drag gesture, and
- `frameStack()` made to centre the stack instead of opening it on its first lines.

Result: exit 1, stack-reading EXERCISED-FAIL in all four cells ("opened 333px from its first lines; an upward drag
moved the poem 0px down" on desktop, 51px on the phone).

## NOT verified

- A real iPhone, Safari or Firefox.
- The `[` `]` keys and the strip during reading (the strip labels are checked separately in the journal view).
- Unfold dimming, canvas tiles and the theme-switch frame: still NOT-EXERCISED; they need pixel or frame capture.
