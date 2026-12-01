# Release list: withdraw, re-post, correct a posting date

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #293.

## Produced

- `tools/release_list.py`: the release list (`release/facsimile/posted.json`) gains an
  append-only `changes` list of dated operations: `withdrawn` (with a `reason` field that is the
  author's words or `null`), `reposted`, and `date-corrected` (`was` → `date`). The `posted` map
  is never rewritten. Every view replays `posted` and then `changes` and is checked for order:
  - `current`: pages up now, with their current posting day;
  - `first_posted`: the first publication day, as corrected;
  - `withdrawn`: pages down now;
  - `recorded`: every page the list names;
  - `postings`: every day a page went up;
  - `history`: every step.
- `tools/facsimile_post.py` has four new commands: `withdraw`, `repost`, `redate` and
  `history`. Operations that are malformed or out of sequence are refused with exit 64, and
  nothing is written.
- What follows from each operation:
  - The queue, `--rebuild-queue` and `page` pass over every page the list names. A withdrawn
    page is printed and reported in `--json` `withdrawn`, and it is never slated again on its own.
  - The posting log (`tools/posting_log.py`) validates the changes (`check.py`'s `posting log`
    line). A re-post takes a place on its day, and a correction moves a place. The report and
    dashboard show each step and a Withdrawn list.
  - Edition cards and the reader's facsimile index (`tools/build_edition.py`) use the current
    posting day. A withdrawn page leaves the reader index, and its card dates become `null`.
  - The search index (`tools/search_index.py`, `tools/build_public.py`) indexes only pages
    that are up now.
  - The deposit (`tools/deposit.py`) keeps the corrected first publication day, and withdrawn
    pages stay in it.
- After merging `main`: the notebook map (`tools/notebook_map.py`, #285) reads the list. It shows
  the corrected day, and a withdrawn page reads `withdrawn D`, with no thumbnail and not counted
  as released. The feeds (#281) list pieces from `release/public.json`. They take their card rows
  from the public `cards.json`, which already drops withdrawn pages, so they follow with no
  change.
- Tests: `tests/test_release_list.py`, 36 tests. They cover each operation, every refusal,
  determinism, the resulting queue order and each reader of the list.
- Docs: `docs/facsimile.md` (new section and a table of what follows from each operation),
  `docs/release-daily.md`, `docs/edition.md`, `docs/search.md` and `docs/deposit.md`.

## Author decisions

None stated in this session. Nothing was withdrawn, re-posted or re-dated. `posted.json` is
unchanged (still empty).

## Plan / next steps

- Suggestion: after any operation, run `build_edition.py --check` / `--write` and
  `check.py --write`, then commit `posted.json` with the rebuilt cards.

## Status

- `python3 tools/check.py`: OK.
- `python3 tools/ci_local.py` (Python 3.11 venv, Node 22, wrangler): PASS, 39 skipped. The
  skips are Pillow-optional tests, WebKit and the local D1 runtime.
