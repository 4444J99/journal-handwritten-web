# Reader: piece navigation in notebook order (JHW #294)

Local worker session for issue #294: moving between released pieces in notebook order by
keyboard, touch swipe, and accessible controls with working browser history.

## Produced

- `site/piece-nav.mjs`: pure, deterministic release-filtering and notebook-order navigator
  (`buildReleasedOrder`, `filterPublicData`, `createPieceNavigator`, `pieceHash`). Excludes
  unreleased, Reserve/Archive/unknown-pool, and flagged pieces and pages before reader data is
  prepared, and strips unreleased blocks on shared pages.
- `site/index.html`: wired `piece-nav.mjs` into `boot()`, added visible `#b-prev-piece` and
  `#b-next-piece` controls (`Previous piece`, `Next piece`) plus `#b-prev-poem` and
  `#b-next-poem` in the menu, updated `ArrowLeft`/`ArrowRight`/`PageUp`/`PageDown`/`Home`/`End`
  and horizontal touch swipe handling, pushed stable `#piece/<piece>/<version>` history entries
  on navigation, and synchronized `popstate`/`hashchange` so browser Back and Forward work.
- `tools/build_public.py`: added `piece-nav.mjs` to `READER_ASSETS` and updated
  `tests/test_release_packet.py`.
- `tests/test_piece_nav.mjs` and `tests/reader-piece-nav.test.mjs`: unit and headless-browser
  tests with a synthetic fixture mixing released, unreleased, reserve-pool, and flagged pieces.

## Author decisions

None stated in this session. The issue text (#294) set the requirement.

## Plan / next steps

- None; ready for review and merge.

## Status

`python3 tools/check.py`, `python3 tools/check_site_addresses.py`, and `python3 tools/ci_local.py`
run after the final edit. No poem lines were confirmed or corrected; no raw photos, notes, or
local paths were committed.
