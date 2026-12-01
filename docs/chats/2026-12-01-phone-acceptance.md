# Phone acceptance for the reader

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #14.

## Produced

- `tests/reader-phone.test.mjs`: the reader (`site/index.html`) on four emulated iPhones (SE,
  13, 13 landscape, 15 Pro Max) in headless Chromium. Checks a clean load (no script error, failed
  request or error response), no sideways scroll, a full-screen canvas, the work shown alone at rest
  (only the launcher label visible, menu hidden), a 44 × 44 launcher wholly on screen, and tap to
  open and close the menu with focus returned. Mutation-checked: a 30 px launcher and a menu shown at
  load both fail it. Runs in the `node-tests` suite of `tools/ci_local.py`.
- `docs/phone-acceptance.md`: what the automated layer covers, a twelve-line hands-on checklist for
  a physical iPhone in Safari (safe areas, toolbar collapse, gestures, rotation, reduced motion, dark
  mode, silent switch, home-screen mode), and where to record the result
  (`docs/verification/phone-YYYY-MM-DD.md`). README layout lists the page.

## Author decisions

None stated in this session. Issue #14's items are all Claude suggestions; the newer decisions in
`docs/decisions.md` and #207 govern them (the name `versforms` / `vers.forms`, 2026-11-05; the
Reserve dropped and copyright filing moved to the Edition, 2026-11-29).

## Plan / next steps

- Author: run the hands-on checklist in `docs/phone-acceptance.md` on his iPhone and record it.
- Suggestion: turn any `no` from that pass into an issue against the reader.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` result in the pull request for #14.
