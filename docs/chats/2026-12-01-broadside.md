# Broadside: a printable sheet of a released piece

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #343.

## Produced

- `tools/broadside.py`: for every piece in `release/public.json`, two print pages,
  `site/broadside/<piece>-letter.html` and `<piece>-a4.html`. Each holds the facsimile of the top
  version's pages (true size or smaller, never enlarged; true size = the page's crop box on its
  spread at the recorded 300 dpi), the text as the reader shows it with uncertain and illegible
  readings marked as the reader marks them, and the catalogue card of each page as the colophon.
  Fixed `@page` size and margins per paper; no added text. An unreleased piece is refused (exit 3).
  `--write`, `--check`, `--out`, `--piece`, `--release`.
- `tests/test_broadside.py` (py-tests suite): both papers, true-size limits, lineation, uncertain
  marks, colophon equals `build_card`, refusals, determinism, `--write` removal.
- `docs/broadside.md`; README layout line.
- The release list is empty, so no sheet is written to `site/broadside/` yet.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: whether the public build (`tools/build_public.py`) should carry the sheets is the
  author's call; it does not today.
- When a piece is added to `release/public.json`: `python3 tools/broadside.py --write`, then
  `python3 tools/check.py --write`.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py`: see the pull request for #343.
