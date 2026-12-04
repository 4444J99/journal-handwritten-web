# site/: Unfold dimming, canvas tiles and the theme-switch frame, headless-Chrome frame capture, 2026-12-04

Technical record (issue #554). The last three items of the "Merged piece v4 changes" list (`docs/plan.md`) were
reported NOT-EXERCISED by `tools/verify_site.mjs`. They are now measured from the page's real drawing.

## Subject

- `site/index.html`: one test hook added to `window.__jc`, `probeEnv()`. It returns live views of the drawing state
  (items, tile cache, camera, `tilePending`, the canvas and its context, the theme) and two helpers: `traceDrawItem(fn)`
  wraps `drawItem` for one call and returns the undo function, `dropSnapshot()` forgets the stand-in frame. It changes
  nothing by itself and no drawing code was altered.
- Chrome (the pre-installed Chromium, headless), Node 22.

## Commands

```
node tools/verify_site.mjs --chrome /path/to/chrome --out REPORT.md --json-out REPORT.json
node --test tests/test_verify_site_v4.mjs
```

## What is measured

The probes are in `tools/site_v4_render_probes.mjs` and run inside the page, like those in `site_v4_probes.mjs`.

- **Unfold: a focused page's own lines are not dimmed** (`unfold-own-lines`). The page nearest the camera is focused in
  Unfold (`focusOn`), the camera steps back until lines of other pages are in view and not drawn from tiles, and the
  arguments of every `drawItem` call of one real `draw()` frame are recorded. Pass: every line of the focused page was
  drawn at alpha 1 and the lines of other pages at less than 1 (the page dims them to 0.22). The alpha is read at the
  call; the pixels of the line were not compared.
- **Canvas: no blank tile after composition** (`canvas-tiles`). At a far zoom (below `tileMaxS()`), every tile is
  composed and the frame is read. Then the tiles and the stand-in frame are dropped and one frame is drawn with every
  clock read costing 2 ms, so the page composes one or two tiles and has to draw the rest straight into the frame.
  Each tile-sized cell of the view is compared by its non-desk pixels in both directions. Pass: no cell with ink in
  the composed frame is short of it (below 60%) in the first frame, and no cell of the composed frame is blank where the
  directly drawn frame has ink.
- **Canvas: the theme switch keeps the last frame** (`canvas-theme-frame`). A real tap on `#b-theme`, with a
  `requestAnimationFrame` sampler armed first. Pass: a `#veil` canvas is there; its pixels equal the frame read just
  before the tap (mean channel difference under 8 of 255; a repeated read differs by 0.5 to 4 as sprites finish loading,
  the finished new frame by about 145); in every sampled frame in which the new frame is incomplete (`tilePending`) the
  veil is at opacity 1; the veil fades (opacity between 0 and 1 seen) and is removed; the finished canvas differs from
  the old frame. The cell puts the theme back afterwards.

## Checks of the checks

Each probe was run against a copy of the page with one defect; the page itself passes:

| defect | result |
|---|---|
| own lines drawn at the dim alpha (`it.pi === kin && it.kind === "s" ? 1 : dim` replaced by `dim`) | `unfold-own-lines` EXERCISED-FAIL (own-line alpha 0.22), desktop and phone |
| tiles not yet composed left undrawn (`if (holes.length)` replaced by `if (false)`) | `canvas-tiles` EXERCISED-FAIL (about 20 cells with 0 px against thousands) |
| `dropVeil()` not called on a theme switch | `canvas-theme-frame` EXERCISED-FAIL (no `#veil`) |

A first version of the tile probe dropped the tiles without forgetting the stand-in frame; the page then used the frame
on screen as the stand-in and the disabled drawing was not detected. That is why `dropSnapshot()` also clears the
previous view.

## Result

| item | desktop-light | desktop-dark | mobile-light | mobile-dark |
|---|---|---|---|---|
| Unfold: a focused page's own lines are not dimmed | PASS | PASS | PASS | PASS |
| Canvas: tiles not yet composed drawn directly (no blank notched shapes) | PASS | PASS | PASS | PASS |
| Canvas: theme switch keeps last frame until the new one completes, then fades | PASS | PASS | PASS | PASS |

The three keys are in the must-pass list of `tests/test_verify_site_v4.mjs`. Limits: the tile check compares ink
counts per cell, not shapes; the Unfold check reads the draw arguments, not pixels; the theme check samples animation
frames of headless Chrome, not a phone's.
