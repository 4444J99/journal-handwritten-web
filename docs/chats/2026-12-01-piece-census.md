# Piece census: how many complete poems

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #10. Technical work only;
no piece was sorted or reclassified, no line was confirmed or corrected, and no catalog data changed.

## Produced

- `tools/piece_census.py`: counts the piece catalog (`studio/data/review.json`, `items`) by kind and
  status into fixed groups (complete poems, complete song lyrics, drafts and fragments, prose and
  letters, note pieces, non-piece items on pages, and any unrecognised kind). Drafts of one piece
  count once; pieces with several versions are counted beside the groups. `--json` writes the
  counts, `--list GROUP` prints the ids of one group. It never reads the catalog's opening-words
  field, so no poem text appears in any output.
- Result today: 158 entries, 126 pieces: 54 complete poems, 4 complete song lyrics, 42 drafts and
  fragments, 7 prose and letters, 19 note pieces; 32 non-piece items; 22 pieces with several versions.
- Tests: `tests/test_piece_census.py` (the real catalog's counts, every entry in one group, the
  pieces equal the reader's 126, no opening words in any output, grouping rules, exit codes).
- Docs: `docs/plan.md` and `claude/plan.md` (catalog row and a plan line).

## Author decisions

None stated in this session. The decisions recorded in #10 (no AI-written creative or interpretive
text; the work alone on screen with menus hidden until tapped) were already standing rules.

## Plan / next steps

- Author: settle the borderline calls named in #10 (a final version against its drafts, two possible
  pairs, lines that may echo other sources); the census counts the catalog's calls as they stand.
- Suggestion: rerun `python3 tools/piece_census.py` after any reclassification in the Studio.

## Status

- Gate: see the pull request for `tools/check.py` and `tools/ci_local.py` results.
