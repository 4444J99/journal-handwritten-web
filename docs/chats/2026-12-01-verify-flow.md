# Verify tab: fast line verification in the Studio

Date: 2026-12-01 (America/New_York). Scheduled run. Technical work only; no line was
confirmed or corrected, and no review data, `release/public.json` or `exports/` file was changed.

## Produced

- A **Verify** tab in the Studio (`studio/index.html`, logic in `studio/verify-flow.mjs`):
  a "Next up" list of pieces ordered by fewest lines left to verify, and a one-piece session that
  shows the current line's scan region (line outlined) beside its machine reading and moves only
  through the lines not yet verified. Keys: `C` confirm and advance, `E` correction field
  filled with the reading, `Enter` save and advance, `←`/`→` previous/next, `S` skip, `U` undo,
  `V` whole page, `Esc` back. Counts of lines left in the piece and in the queue are always shown.
- Same documents as the Review tab (`confirmed` / `corrected`), one per keypress; a held key
  never repeats a confirmation; no bulk action in the tab. A line counts as verified by gate (b)
  plus the stale-transcript check of `docs/posting.md`.
- Tests: `tests/test_verify_flow.mjs` (module, source contract with the Review tab) and
  `tests/test_verify_flow_browser.mjs` (real page in headless Chromium, in-memory database);
  both run under `node-tests` in `tools/ci_local.py`. Technical note: `docs/verify-flow.md`.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: verify from the top of "Next up" (the pieces closest to done), then re-export with
  `studio-cf/export_db.py` and re-run the Edition dry run for the pieces finished.
- Suggestion (not done here): the Review tab's "Confirm all remaining" button writes every open
  line of a piece after two taps. It is left as it was; whether to keep it is the author's call.

## Status

- `python3 tools/check.py` OK. `python3 tools/ci_local.py` on the branch merged with `main` (after #254):
  **PASS**, every suite (1043 Python, 243 node, 69 + 154 studio-cf, release gate), 47 skips, none of
  them Verify tests. The 14 Verify tests (8 unit, 6 browser) run and pass. Review: one Codex finding
  (no touch control back from the done screen), fixed with the Last line button.
- Not verified: a session against the deployed Studio and its live database.
