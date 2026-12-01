# Goal of 100 full poems: progress report and new-poem ingest

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #63.

## Produced

- `tools/hundred_goal.py` and `tests/test_hundred_goal.py`: progress toward 100 full poems from
  `studio/data/review.json` and `source/canonical.json` (54 full, 46 still needed; fragments split
  into those with a later handwritten version over the journal page and those with the journal page
  only; new poems complete and in progress), and a layer check that every journal version still sits
  below the later versions of its piece (exit 2 if not). Ids and counts only, no poem text.
- `tools/source_foundation.py ingest-photo`: a descriptor with `"newPiece": true` and a `kind`
  (`poem` or `song lyric`) now starts a piece of its own from a photo, so new poems can enter the
  canonical source; before, a photo could only add a version to an existing piece. Tests in
  `tests/test_source_foundation.py`; contract in `docs/contracts/canonical-source.md`.
- `docs/plan.md` and `claude/plan.md`: a paragraph on the goal report.

## Author decisions

None stated in this session. Built from the decision recorded in #63 (2026-10-24, restated 2026-11-28
in #200): 100 full poems, journal poems edited and new ones written, every edit kept as a version
behind the newest. Per `docs/decisions.md` (2026-11-25) the 100 is a goal, not a ceiling or a
numbering, so the report numbers nothing.

## Plan / next steps

- Author: write and photograph new poems and revisions; stage each with `ingest-photo` (existing
  piece, or `newPiece` for a new poem), then transcribe.
- Author: which version of a piece is final, and when a fragment or new poem counts as complete
  (the catalog's `complete` is not his confirmation).
- Suggestion (Claude): the Studio could show the goal report's counts beside the Release tab's
  Series count.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` run before each merge.
