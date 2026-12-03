# Review round on pull request #482, after #490 (JHW #471)

Cloud worker session (Claude), started by the scheduled merge sweep. Pull request #482 (branch `codex/471-45e6171c`, issue #471) was held by the cross-vendor gate. The adversarial review of `7bc6538` (`claude-review-state`, unresolved) left five findings. Meanwhile #490 had landed #482's work on `main`, so the branch was first brought up to `main`, and then the findings still open on `main` were fixed on #482's own branch.

## Produced

- Merged `main` into `codex/471-45e6171c`. Every conflict was resolved to `main`'s side because #490 is the reviewed superset of the branch, and after the merge the tree equals `main` (`23a93cc`).
- `tools/asks.py` (review finding 4, and Codex 4761660960 on #418): `same_ask` is back to the #418 thresholds, 0.8 of the smaller set or 0.5 Jaccard. The Jaccard match now needs at least three shared words. `group` is plain single-linkage again.
  - Effect on the committed snapshot: the only pair that changes from #418 is #6's "A handwriting font" and #33's follow-up "extend the handwriting font to new scripts". They now stay apart.
  - A one- or two-word ask matches only the same words, so no third ask can bridge the pair (CodeRabbit 4776557650).
  - The restated asks that #490's all-pairs rule had split merge again: the real-iPhone test (#13, #14, #15, #19, #21, #32), the font fill-in sheet (#8, #9, #14, #15) and the name, handles and domain (#40, #41, #71).
  - `docs/asks.md` was regenerated. New tests: `test_a_restatement_is_the_same_ask` and `test_committed_duplicates_stay_merged`. Four tests fail on the previous code.
- `studio/publish-compiler.mjs` and `studio-cf/lib/publish-browser.js` (review finding 1): `img/i` and `img/m` are required again, as they were before #482. Only the new `p480` and `p800` tiers are optional.
  - Codex 4759885799 asked only for the tiers. Every source page has `p`, `i` and `m`.
  - Tests: `prerender-release.unit.test.mjs` (a missing `p`, `i` or `m` stops the compiler, and an absent tier does not) and `publish-storage.unit.test.mjs` (a catalogue without `i` or `m` is refused with `source_asset_missing`, and one without tiers publishes). Both fail on the previous code.
- `tools/perf_reader.mjs` (review finding 5): the CDP network accounting is now an exported `networkEvent()`, with no change in behaviour. A unit test covers partial bytes while a request is open, the finished total replacing them, failed transfers keeping their bytes, late and duplicate events being ignored, and a 404 being reported as a failure.
- Review findings 2 and 3: the PR body now lists all 23 Codex findings of issue #471 with FIXED and the commit, and each source PR has a reply that names its findings' fixes.

## Author decisions

None stated in this session.

## Plan / next steps

- [automation] #482 merges once a cross-vendor review of its new head is clean. It closes #471.

## Status

All five findings fixed, with tests. `tools/check.py` passes. Pushed to `codex/471-45e6171c`. Waiting for a cross-vendor review of the new head.
