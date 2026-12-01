# Verifier: reading a long version stack (issue #390)

Cloud worker session for issue #390 ("Whatever the ledgers say is still missing: build it").

## Produced

- Read the ledger comments on all 55 issues labelled `worked`. Every ask marked partly built or missing was either
  already merged, or is the author's own to do, except one: the #19 ledger lists v4 fixes that
  `tools/verify_site.mjs` still never exercises. Of those, version-stack reading can be checked without pixel capture.
- `tools/verify_site.mjs`: new step `stackReadingRun()` opens the tallest multi-version stack with a real tap and
  scrolls it with a real wheel, the down arrow and a vertical drag, then wheels far past each end.
- `tools/site_v4_probes.mjs`: `judgeStackReading()`, the verdict (first lines, reading size, each input scrolls,
  drag does not peel, clamped at both ends, controls hidden).
- `tests/test_site_v4_probes.mjs`: nine verdict tests on recorded run shapes; `tests/test_verify_site_v4.mjs` now
  requires `stack-reading` to pass in every cell.
- Record of the run, with a mutation check that the step fails on a page without the fix:
  `docs/verification/site-v4-stack-reading-2026-12-01.md`. Status line in `docs/plan.md` and `claude/plan.md`.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: Unfold dimming, canvas tiles and the theme-switch frame still need pixel or frame capture in the verifier.
- Waiting on the author (from the ledgers; nothing built for these): see the list in the pull request for #390.

## Status

`python3 tools/check.py` and `python3 tools/ci_local.py`: see the pull request. `site/` unchanged.
