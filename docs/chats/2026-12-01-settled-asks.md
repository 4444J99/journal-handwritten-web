# Settled asks leave the waiting lists

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #450.

## Produced

- `docs/asks/settled.json`: a map from a ledger ask (its issue and its exact wording) to the
  `docs/decisions.md` "Left open" item that settles it. Two entries, both from the #207 ledger:
  "cover slide (shard or full page)" (Left open 3) and "the five tags and `#versforms`" (Left open 5),
  both settled by #253.
- `tools/settled_asks.py`: loads and checks the map (shared by both roll-ups); run alone, it lists
  the entries and whether each holds.
- `tools/asks.py`: a mapped ask is shown as superseded ("settled in `docs/decisions.md`, Left open N
  (#253)"). `build` and `check` fail when an entry for an issue in the snapshot names no ask of that
  issue, or an item that is not marked settled. `docs/asks.md` regenerated: superseded 21, waiting 93.
- `tools/author_waiting.py`: the mapped wording is taken out of the waiting item that holds it, with its
  list number and separator, reversibly (`needed_ledger`, `settled`, `settled_items`). `build` and
  `--check` fail on a stale or unsettled entry. `studio/data/waiting.json` re-baked offline: the #207
  entry no longer asks for the cover slide or the five tags, and the form of each page is still listed.
- `tests/test_settled_asks.py`, and `docs/waiting.md` updated.

Every ledger in `docs/asks/ledgers.json` was searched for asks that a settled item covers (cover, slide,
carousel, halves, tags, hashtags). Only the two #207 asks qualified. Some were left out on purpose:
- #61 "Caption template and hashtag list (0–5)" still waits in part on the caption's opening line, which
  Left open 5 keeps open.
- #38 "same-day carousel" and #198 step 6 were already superseded in their own ledgers.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions: when a new chat record settles a "Left open" item, add the old
ledger asks it answers to `docs/asks/settled.json` in the same change.

## Status

Issue #450 is closed by this record's pull request. `python3 tools/check.py` passes; the new and existing
asks / waiting tests pass.
