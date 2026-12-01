# Asks across the chat records

Date: 2026-12-01 (America/New_York). A scheduled cloud worker run for issue #389.

## Produced

- `tools/asks.py`: reads every ledger comment on the issues labelled `worked` with `gh api` (`fetch`), keeps a snapshot in `docs/asks/ledgers.json`, and writes `docs/asks.md` from it (`build`; `check` exits 1 when the page is stale; no argument does both). Parses ledger tables (ask, optional who, state) and top-level list items under ask headings and "needs the author" headings; skips gate and run notes; applies addenda to the items naming the same pull request.
- `docs/asks.md`: 60 ledgers on 56 records, 361 asks, 332 after merging the same ask across records. Newest record wins per ask. "Waiting on the author" first (20 lines, most-repeated first), then one table per area with state, proving refs, records and first/last dates; superseded asks last.
- Poem-text guard: any quotation carrying a corpus line (`source/canonical.json`, compared as `tools/public_guard.py` does) is dropped from the snapshot at fetch time and from the page at build time.
- `tests/test_asks.py` with `tests/fixtures/asks/ledgers.json`: table, list, waiting-heading and inline parsing, state and need extraction, de-duplication with newest-wins, addenda, the twenty-line cap, same-bytes output, the guard, `gh` paging with a fake runner, and that the committed page matches the committed snapshot.

## Author decisions

- None in this session. The ask is issue #389.

## Plan / next steps

- Suggestion: rerun `python3 tools/asks.py` after ledgers change (it needs `gh`), and commit the snapshot and the page together. Issue #390 can read `docs/asks.md` for what is partly built or missing.
- Suggestion: the area grouping and the duplicate test are word-based; a mis-grouped ask is fixed by editing the ledger wording or the `AREAS` keywords, not the page.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` results are in the pull request.
