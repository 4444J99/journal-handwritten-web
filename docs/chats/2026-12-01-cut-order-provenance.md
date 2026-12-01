# Cut tab: chance or hand, recorded per version (JHW #54)

Cloud worker session for issue #54 (exchange 01 of the 2026-11-03 cut-up research chat).

## Produced

- `studio/index.html` (Cut tab): Shuffle is now a seeded Fisher-Yates (mulberry32) with the seed
  drawn from `crypto.getRandomValues`; every shuffle and every hand move (↑/↓) is recorded as a step.
  A save writes an `order` block (`mode`, `source`, `steps`) with the version; the tab shows the
  order so far. Pure helpers `cutUpShuffle`, `cutUpReplayOrder`, `cutUpOrderMode`, `cutUpOrder` sit
  in the tested helper block.
- `tools/cut_up.py`: the same generator (`shuffle_order`), `replay_order`, `order_mode`,
  `order_record`, `check_order`; `cut_up_record(..., order=...)`.
- `docs/contracts/cut-workflow.md`: the `order` block documented under Steps.
- Tests: `tests/test_cut_up.py` (`CutUpOrderTests`) and `tests/test_cut_up.mjs`, sharing seed
  vectors so the studio and the tool cannot drift into two generators.

## Author decisions

None stated in this session. The record's own (#54): he asked for the research report on the
cut-up technique and its family; it exists as
`claude/The Cut-Up and Its Family_ Assembling New Writing From Existing Writing.md`.

## Plan / next steps

- Open for the author (the report's framing questions, also listed in
  `docs/contracts/cut-workflow.md` "Open decisions" and `docs/pilots/t08-p001/decision-map.md`):
  chance versus rule per poem and whether a seed is published; how borrowed lines are credited;
  whether version history is public; when to stop using the method.
- Suggestion (Claude), not done: once he decides whether seeds are published, the reader could
  show a version's order mode; nothing public reads `order` today.

## Status

`python3 tools/check.py` and `tools/ci_local.py` run before merge. No reading, piece, release record
or post was changed.
