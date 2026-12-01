# Studio Release tab: Reserve dropped

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #28 (the 2026-10-27
release plan and Release tab).

## Produced

- `studio/index.html`, Release tab: the Sort tab offers Series and Archive only, following the
  decision recorded in #207 and `docs/decisions.md` (Reserve dropped 2026-11-29). A piece already
  sorted into the Reserve keeps that pool, stays withheld by every gate (`tools/facsimile_gate.py`,
  `tools/build_public.py`, cut-up checks are unchanged), shows a note and a Reserve button until it is
  re-sorted. The Reserve count and filter appear only while such a piece exists; the "aim 15–30"
  quota and the "Journal-reserve poems and the 100" decision card are removed (a stored answer is
  left in the database). The Submissions note no longer speaks of Reserve poems.
- `tests/test_release_pools.mjs`: runs the shipped helper block in a vm.
- `docs/plan.md`: a dated note under the 2026-10-27 Release tab design. Manifest regenerated.

## Author decisions

None stated in this session. The change applies the decision recorded in #207 ("my instinct is drop it").

## Plan / next steps

- Author: sort the pieces in Studio (Series or Archive) and set a first-post date; choose a numbering
  option in Decisions; connect the local build folder for the deposit script; decide GRUW filing.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` run before merge.
