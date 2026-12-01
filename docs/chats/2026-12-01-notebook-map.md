# Notebook map (JHW #285)

Cloud worker session for issue #285: one page per notebook and an index, each page in notebook
order with its piece ids, flag, lighter-gate result if known, facsimile package and release state.

## Produced

- `tools/notebook_map.py`: builds `docs/notebooks/README.md` (index) and `docs/notebooks/C.md`
  (one page per notebook set in `release/facsimile/set-*.json`; the pages are
  `source/canonical.json` `order.pages`). `--write`, `--check`, and `--out DIR --posts POSTS` for a
  local copy that reads each page's newest package (`gate.txt`, date, `POSTED`). Refuses (exit 2)
  when there is more than one set and no record of which pages belong to which.
- Columns: place, page, permanent id (`site/data/ids.json`), pieces (canonical versions), flagged
  (`studio/data/review.json`: page / spread), gate (the record checks without an export, the same
  reading as `site/data/cards.json`), package (`cards.json`), released (`posted.json` date,
  `release/public.json` pieces). Thumbnails only for released pages, linking the existing
  `site/img/m/<page>.jpg`; on 2026-12-01 no page is released, so none appear.
- `tools/check.py`: a `notebook map` step (the committed map equals a fresh build).
- `tests/test_notebook_map.py`: fixture with posted, public, unreleased, flagged (page and spread),
  whole-spread, duplicate-scan and reserve pages; `--posts` parsing; determinism; refusals; usage.
- Docs: `docs/release-daily.md` (link, step 3 of the daily run, "The notebook map"),
  `docs/facsimile.md`, `README.md`.

## Author decisions

None stated in this session. The issue text (#285) set the requirement.

## Plan / next steps

- Suggestion: if a second notebook set is added, give the set file (or the canonical source) a
  page list so the map can place each page; the tool refuses until then rather than guessing.

## Status

`python3 tools/check.py` OK; `python3 tools/ci_local.py` result is in the pull request.
No poem text, image or local path is committed; nothing is confirmed, sorted or marked.
