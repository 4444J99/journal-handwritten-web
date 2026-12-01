# Arrangement-switch stutter: measuring it (issue #13)

The reader's canvas switches between four contents (lines, pages, unfold, type) and three
arrangements (poem, scatter, spiral). Issue #13 asks that switching be measured and fixed on real
phones. This page says how to measure it in the lab and on a phone, and what the lab shows today.

## What is measured

`tools/switch_probe.js` makes every switch a reader can make, twice, and records for each one:

| Field | Meaning |
|---|---|
| `applyMs` | from the switch request to the new layout being applied |
| `maxFrameGapMs` | the longest gap between painted frames, from the request until the move animation ends |
| `slowFrames` | frame gaps over 50 ms in that window |
| `longestTaskMs` | the longest main-thread task (Chromium only; `null` in Safari) |
| `syncLayouts` | layouts computed on the main thread during the switch (must be 0) |
| `workerFallbacks` | layout-worker failures that fell back to the main thread (must be 0) |

The summary fails a run on any main-thread layout, any worker fallback, a switch that never
applied, a page error (lab only), or, when `--max-stall-ms` / `maxStallMs` is given, any frame gap
above it. Frame gaps are reported but do not fail a run by default: what counts as a stutter on a
phone is judged from the real-phone numbers.

## Lab

```
node tools/measure_switches.mjs                      # desktop 1280x800
node tools/measure_switches.mjs --phone --cpu 4      # 390x844 touch phone, CPU slowed 4x
node tools/measure_switches.mjs --max-stall-ms 100   # also fail on long frame gaps
node tools/measure_switches.mjs --out report.json    # keep the JSON report
```

It serves this checkout on loopback, opens `site/index.html` in headless Chromium (`CHROME_BIN`,
`--chrome`, or Playwright's headless shell), waits until the reader has booted
(`__jc.booted`), injects the probe and prints the report. Exit 0 pass, 1 a switch failed,
2 refused. `tests/test_switch_probe.mjs` runs one pass as a regression guard for PR #178:
every switch must be made by the layout worker.

Headless Chromium paints the canvas in software (no GPU), so its frame gaps are an upper bound
for a phone that draws on the GPU. They are useful for comparing before and after, not as a
phone's numbers.

### Results, 2026-12-01 (main after PR #302 plus this change)

| Run | switches | main-thread layouts | worker fallbacks | worst frame gap |
|---|---|---|---|---|
| desktop, 2 passes | 30 | 0 | 0 | 583 ms (into type, spiral) |
| phone, CPU 4x, 1 pass | 14 | 0 | 0 | 1,100 ms (type, spiral) |

The long gaps belong to the **type** content. On the desktop, switches that do not touch it stay
at or under 67 ms, and those that do reach 583 ms. On the throttled phone the figures are 233 ms
(into the pages content) and 617 to 1,100 ms. A CPU profile of the unfold to type switch puts the
time in canvas painting (`drawImage` and `setTransform` inside `draw`), not in layout.

What would reduce the type-content stall (for example caching the typeface atlas tiles before the
switch, or drawing fewer items per frame while the move runs) depends on whether a real phone shows
it at all. The real-phone numbers below decide that.

### Defect found and fixed by this harness

On a slow load, a switch made before the reader's data had arrived (a tap on an arrangement, or a
hash change) ran on no items. It cached an empty layout under its key and wrote the key into the
address. When the data arrived, `boot()` read that address, reused the empty layout and threw in
`applyLayout`. The rest of boot never ran: the camera was not placed and the layouts were not
pre-rolled, so the next switch was computed on the main thread. `boot()` now drops layouts cached
before the items existed (and keeps the reader's early choice from the address). It also sets
`__jc.booted`, which the harness and the probe wait for. The test
`a switch made while the data is still loading ...` holds the data back and switches before boot.
It fails on the old reader and passes now.

## On a real iPhone (author)

This needs the iPhone, a Mac with Safari, and a cable. It changes nothing on the phone or the site.

1. iPhone: Settings, Apps, Safari, Advanced: turn on **Web Inspector**.
2. Connect the iPhone to the Mac. On the Mac, in Safari Settings, Advanced, turn on
   "Show features for web developers".
3. On the iPhone, open the reader in Safari and wait until the pages are on screen.
4. On the Mac: Safari, Develop menu, the iPhone's name, the reader's page. Open the Console.
5. Paste the whole of `tools/switch_probe.js` into the console and press Return. Then run:

   ```
   __switchProbe.run().then(r => console.log(JSON.stringify(r, null, 1)))
   ```

   Leave the phone untouched while it runs (about a minute: 30 switches, each about 1.5 s).
6. Copy the printed JSON (the `env`, `summary` and `records`) into issue #13 or into
   `docs/verification/` as `switch-stutter-<date>-iphone.json`.
7. While it runs, watch the screen. Say whether any switch looks like it stutters, and which
   content it was. The numbers measure the frames; only you can say what feels wrong.

The probe reads the reader's own test hooks (`window.__jc`) and switches the arrangement exactly
as the buttons do. It refuses to run while the reader is still loading or while a book page is
open.
