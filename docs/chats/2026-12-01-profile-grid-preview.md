# Profile grid preview

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #47
(2026-10-31 relaunch plan, exchange 08: Collab posting and a consistent grid frame).

## Produced

- `tools/grid_preview.py`: mocks up the profile grid of the posted pages and the next ones in
  notebook order (flagged pages held), once per frame option: `grey-4x5` (mid grey, soft shadow,
  1080 x 1350, as page 1 was posted, #253), `grey-1x1` (the same on the square) and `treatment-9`
  (the full-page slide `tools/facsimile_post.py` builds today). Three columns, newest first, each
  tile the centred 3:4 profile crop; a report of how many pixels of each page fall outside its tile.
  Output outside the repository; nothing chosen (`"chosen": null`).
- Review follow-up (Codex on #366): withdrawn pages are left out of the grid; the grid keeps the
  newest current posts (one row by default, `--next N`) rather than the oldest; the manifest records
  the palette file's hash, which colours treatment 9.
- `tests/test_grid_preview.py`; section "Profile grid preview" in `docs/facsimile.md`.

## Author decisions

None stated in this session. The record in #47 holds the author's request to mock up cover tiles and
compare them as a grid; #253 (2026-11-30) holds his approval of the mid-grey look for page 1.

## Plan / next steps

- Author: run the preview and look at the grids; which look and canvas the account keeps is his call
  (`grey-4x5` matches what was posted).
- Author: posting as a Collab with the personal account is an account action only he can take.
- Suggestion: once `tools/facsimile_post.py` builds the grey look (#253), point the `grey-4x5` option
  at the package renderer so the preview and the packages share one code path.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` run before merging the pull request for #47.
