# Arrangement-switch measurement harness (JHW #13)

Cloud worker session for issue #13 (exchange 09 of the 2026-10-26 build chat).

## Produced

- `tools/switch_probe.js`: makes every content and arrangement switch on the canvas and records
  apply time, frame gaps, longest main-thread task, main-thread layouts and worker fallbacks. Runs
  in the lab and, pasted into Safari's Web Inspector, on a real iPhone.
- `tools/measure_switches.mjs`: lab harness (headless Chromium, desktop or phone viewport, optional
  CPU slowdown, optional frame-gap limit), JSON report, exit status.
- `site/index.html`: boot no longer crashes after a switch made while the data is still loading
  (empty layouts cached before the items existed are dropped; the early choice is kept). Adds
  `__jc.booted`.
- `tests/test_switch_probe.mjs`: probe logic, option parsing, the PR #178 guard (every switch made by
  the worker) and the early-switch boot regression.
- `docs/switch-stutter.md`: what is measured, lab commands and results, the defect, real-iPhone steps.

## Author decisions

None stated in this session. From the record: all three versions go into the merged piece
(2026-10-25, #13).

## Plan / next steps

- Author: run the probe on a real iPhone (`docs/switch-stutter.md`) and say whether any switch
  feels like a stutter.
- Suggestion (Claude): if the iPhone shows the type-content stall, the next change is to the type
  content's painting during the move; the harness measures before and after.

## Status

`python3 tools/check.py` and `python3 tools/ci_local.py` run before merging. No reading, review or
release record was changed.
