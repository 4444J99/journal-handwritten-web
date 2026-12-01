# Studio Verify tab

Date: 2026-12-01 (America/New_York). Agent lane: make line verification in the Studio fast.

## Produced

- Studio tab "Verify" (`studio/index.html`): a Next up list of pieces ordered by fewest lines
  left, and a one-line view (scan region of the line beside its machine reading) that walks only
  the piece's unverified lines. Keys: `c` confirm and advance, `e` correction field with the
  reading, `Enter` save and advance, `j`/`k` next/previous, `s` skip, `u` undo, `n` next piece,
  `z` whole page, `Esc` list. Counts of lines left in the piece and in the queue.
- `studio/verify-flow.mjs` (pure logic) and the review-doc helpers `confirmDoc` / `editDoc` in the
  page, now used by both Review and Verify; the documents written are unchanged.
- Tests: `tests/test_verify_flow.mjs`, `studio-cf/tests/verify-flow.browser.test.mjs`.
- Technical note: `docs/studio-verify.md`.
- No review data, `release/public.json` or `exports/` touched; no line confirmed or corrected
  except in the tests' disposable local D1.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: the author verifies pieces from the top of Next up (`c` / `e` per line).
- Suggestion: the author decides whether the Review tab's existing "Confirm all remaining"
  button should stay; it is a bulk path, and Verify does not use it.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` run before the pull request (result in
  the PR).
