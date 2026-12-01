# Screen-recording review: checks for the v4 fixes and the menu (JHW #19)

Cloud worker session for issue #19 (the author's 2026-10-26 screen recording of the merged piece, reviewed in
exchange 01 of `2026-10-27-application-feedback-review`).

## Produced

- `tools/site_v4_probes.mjs` and `tests/test_site_v4_probes.mjs`: `tools/verify_site.mjs` now measures two v4 fixes
  that answer the review and had never been exercised: the closest zoom is capped at about one line (widest line
  1.08 of the screen's longer side), and close in, lines turn upright where they lie while far views keep their
  angles (read from the page's hit test). Both fail against a copy of the page with the fixes removed (PR #334).
- The verifier's server serves `.mjs`, so the page's module layers load in the run; Chrome runs as root with
  `--no-sandbox` (PR #334).
- The verifier's v4-bar checks (pointer rest, 34px margin, 2.8 s auto-hide) were retired: the author replaced the
  bar with a menu launcher on 2026-11-06. It now checks the menu with real input: closed at rest with only the small
  launcher, opens on one tap, closes by Close, Esc and a tap outside that does not reach the work, stays closed when
  a poem opens. The whole run passes in all four cells (desktop and phone, light and dark).
- Record of the run: `docs/verification/site-v4-zoom-upright-2026-12-01.md`; a status line under "Merged piece v4
  changes" in `docs/plan.md` and `claude/plan.md`.

## Author decisions

None stated in this session. The record for #19 has none either: the author asked for a review of his interactions.
The menu checks follow his 2026-11-06 decision (docs/decisions.md).

## Plan / next steps

- Author: test the merged piece on a real iPhone (open since 2026-10-27); headless Chromium cannot stand in for it.
- Suggestion: the items the verifier still does not exercise (Unfold dimming, canvas tiles, theme-switch frame,
  version-stack reading, version-strip labels) need pixel or frame capture.

## Status

`python3 tools/check.py` OK; `node tools/verify_site.mjs` exit 0. `site/` unchanged.
