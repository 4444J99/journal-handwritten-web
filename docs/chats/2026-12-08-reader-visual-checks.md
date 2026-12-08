# Chat record: reader-visual-checks

Date: 2026-12-08 (America/New_York).

## Produced

- `tools/verify_reader_visuals.mjs` — headless reader checks for the visual states docs/asks.md #19 still leaves unverified: unfold dimming, theme-switch frame, version-strip labels and version-stack peel. Launches only through `tools/silent_browser.cjs` (no visible window, no sound). Runs a synthetic placeholder fixture with zero poem text, served over loopback from the checkout.
- `tests/fixtures/reader-visuals-data.json` — synthetic two-block, two-version fixture (`pv`, versions v0/v1) whose only text is `Line one token`, `Line two token`, `Line three token`.
- `tests/reader-visuals.test.mjs` — node test spawning the verifier in headless Chromium; skipped with a reason when Playwright/Chromium is absent.
- Regenerated `docs/tools.md` (tools index).
- `python3 tools/check.py` passes; `python3 tools/check.py --write` ran after the change (manifest shards are git-ignored; no site/ or studio/ file was added).

## Author decisions

None stated in this session.

## Plan / next steps

- Push branch `opencode/721-reader-visual-checks`, open a pull request with `Closes #721` and the verification summary, request cross-vendor review. Do not merge.

## Status

Verified working (gate green; node test skips cleanly where no browser is installed, as the other optional browser suites do). Ready for review.
