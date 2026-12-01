# Merged piece v4: site verifier brought up to the current reader

Date: 2026-12-01 (America/New_York). Scheduled run on issue #21. Technical work only; no poem text,
review data, `release/public.json` or `site/` file was changed.

## Produced

- `tools/verify_site.mjs` (the headless-Chrome check of the v4 fixes) ran and failed on `main`:
  it served `.mjs` with a wrong MIME type, so the reader's layers did not load, and its Controls
  checks still tested the v4 toolbar (hover reveal, 34px margin, 2.8s timer) that the 2026-11-06
  reader-menu decision replaced.
- Fixed: `.mjs` served as JavaScript; `--no-sandbox` when run as root; `CHROME_BIN` honoured.
  The five toolbar items are reported SUPERSEDED (never a failure). New menu checks: closed at
  rest with the launcher shown, opens from the launcher and stays open, Escape closes it, a tap
  outside closes it without reaching the work beneath. Newly measured v4 items: zoom cap (a line
  spans about 0.97 of the screen at the cap, scale stops growing) and version strip labels
  (date, else n/N in order).
- `tests/test_verify_site_v4.mjs`: runs the verifier against `site/` and requires every
  exercised check to pass (skips only when no Chrome is installed).
- `docs/plan.md` and `claude/plan.md`: a verification line under "Merged piece v4 changes".

## Author decisions

None stated in this session. From the record (issue #21): he accepted all seven suggested fixes.

## Plan / next steps

- Author: confirm on a real iPhone whether the dropped Spiral click is gone (open on #21).
- Suggestion: the five v4 items the verifier does not measure (Unfold dimming, canvas tiles,
  theme cross-fade frames, upright-when-close, long-poem scrolling) need pixel or frame capture.

## Status

- Verifier on `site/`: PASS in all four cells. Gate results are on the pull request.
