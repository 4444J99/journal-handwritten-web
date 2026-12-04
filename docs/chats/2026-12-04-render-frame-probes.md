# Frame capture for Unfold dimming, canvas tiles and the theme-switch frame (JHW #554)

Cloud worker session. Issue #554 asked the site verifier to prove the three v4 items that were still NOT-EXERCISED.

## Produced

- `tools/site_v4_render_probes.mjs`: three in-page probes and their verdicts (Unfold own-line alpha read from one real
  `draw()` frame; tile cells compared by ink between a composed frame and a frame drawn with no tile composed; a
  frame sampler across a real tap on the theme button, checking the held `#veil` frame).
- `tools/verify_site.mjs`: runs them in place of the three NOT-EXERCISED entries.
- `site/index.html`: one test hook, `window.__jc.probeEnv()`; no drawing code changed. Manifest shard regenerated.
- `tests/test_verify_site_v4.mjs`: the three keys are in the must-pass list.
- `docs/verification/site-v4-render-frames-2026-12-04.md`: result and the three negative runs; `docs/plan.md` and
  `claude/plan.md` updated.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: the tile and Unfold checks read counts and draw arguments, not shapes; a pixel comparison against a
  reference render would be stricter if a regression slips past them.
- PR #510 (docs link checker) was left open by this run: Codex keeps finding new CommonMark edge cases in
  its hand-written Markdown scanner after five fix rounds. Suggestion: scope the checker to the link forms the docs use, or use a
  Markdown parser, rather than another round.

## Status

Done on the issue branch; gate: `python3 tools/check.py`, `python3 -m unittest discover -s tests`, the v4 verifier test.
