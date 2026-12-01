# Waiting list: the "Left open" items of docs/decisions.md

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #422.

## Produced

- `tools/author_waiting.py` reads the numbered "Left open" list of `docs/decisions.md` as a third source
  next to the ledgers and `docs/asks.md`. Each open item is one waiting entry (its number, its text as
  written, the issues it cites), placed at its option sheet (`tools/media_options.py` for Reel and Audio,
  `tools/palette_options.py` for Card, `tools/sharpness_options.py` for Sharpness), any Studio place its
  words name, and the issues it cites.
- Settled items are left out (today item 3); a partly settled item keeps only its "Still open:" part
  (today item 5: the form of each page).
- An open item a ledger already cites (`Left open N`, `open item N`, `decisions.md item N`) is merged into
  the first citing entry instead of being listed twice. The matching rule is in the module docstring and
  `docs/waiting.md`. Today 8 of the 23 open items merge (5, 6, 7, 13, 14, 15, 18, 22); 15 have their own entry.
- `build` without `--ledgers` re-bakes `docs/decisions.md` into the committed file (no network);
  `build --check` fails when the file is stale against the digest, and a test runs it on the committed
  file so the gate catches an unbaked edit.
- `studio/data/waiting.json` rebuilt (121 ledger entries, 136 in all). The Studio's Waiting tab shows
  "Left open N: …" under a merged entry and labels a digest entry's source `docs/decisions.md, Left open N`
  (`studio/waiting-list.mjs`: `sourceLabel`, `left_open` validation).
- Tests: `tests/test_author_waiting.py` (fixture digest `tests/fixtures/waiting/decisions.md`),
  `tests/test_waiting_list.mjs`, `tests/test_waiting_browser.mjs`. `docs/waiting.md` describes the third source.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions:

1. When a chat record changes "Left open" in `docs/decisions.md`, run `python3 tools/author_waiting.py build`
   and `python3 tools/check.py --write` in the same change.
2. The committed ledger part of `waiting.json` predates `docs/asks.md`; a `refresh` (needs `gh`) would add
   its entries. Not done here, because it changes the ledger half, which this issue did not ask for.

## Status

Issue #422 is closed by this record's pull request. Gate: `python3 tools/check.py` and `python3 tools/ci_local.py`.
