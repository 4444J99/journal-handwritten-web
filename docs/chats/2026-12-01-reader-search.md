# Reader search over verified readings and posted cards

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #258.

## Produced

- `tools/search_index.py` builds the search index `data/search.json` from the data the reader
  is served. It holds:
  - lines of published blocks whose shown text is the author's verified reading (a current
    `confirmed` or `corrected` review with no unresolved mark);
  - the displayed fields of the catalogue cards of posted pages.

  Each entry carries the address it opens: `#study-<page>-<block>-<line>` for a line and
  `#read-<page>` for a card. Both are addresses the redirect map keeps. Machine readings that no
  review settles are never indexed. `site/data/search.json` was committed: 38 lines (the
  reviewed lines of p001's two pages) and no cards, since nothing has been posted yet.
- `site/search-layer.mjs` does the pure matching. `site/index.html` now searches only the index:
  - the old in-page search over every machine-read line was removed;
  - results are links with their own address;
  - keyboard use stays as before (`/`, Down/Up, Enter, Escape);
  - the index is loaded once and searched in memory, so search works offline once loaded;
  - with no index, search finds nothing.
- `tools/build_public.py` writes the public reader's own index from the public data it has
  just written, and ships `search-layer.mjs`. `tools/prepare_release_packet.py` whitelists both
  files.
- Tests:
  - `tests/test_search_index.py`, including that the index, committed and public, contains
    nothing the data does not;
  - `tests/search-layer.test.mjs`;
  - `tests/reader-search.test.mjs` (headless Chrome, desktop and phone width);
  - `tests/test_release_packet.py`: the file count updated for the two new public files.
- Docs: `docs/search.md`.

## Author decisions

None stated in this session. Labels follow the standing rule: plain functional words, with
results hidden until the search is opened.

## Plan / next steps

- Suggestion: rebuild the index (`python3 tools/search_index.py --write`, then
  `tools/check.py --write`) whenever reviews, the reader data or `posted.json` change. A test
  fails while it is stale.

## Status

- `python3 tools/check.py` passes. The `python3 tools/ci_local.py` comparison with `main` is in
  the pull request for #258.
