# Deposit packages: a dated, citable record of each release

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #270.

## Produced

- `tools/deposit.py`: for each page in `release/facsimile/posted.json` (or a page with `--date`),
  a self-contained bundle in `release/deposits/<date>/vf-NNNN/` (git-ignored). It holds the scan at
  true size (the repository master, byte for byte), the catalogue card as JSON and as text, the
  permanent identifier, a plain README, `zenodo.json`, `internetarchive.csv`, a SHA-256 manifest
  and a deterministic zip. `check` verifies a bundle; `missing` lists unset settings. It never uploads.
- `release/deposit/settings.json`: creator, licence, licence URL and site address are `null`, to be
  set by the author.
- Tests: `tests/test_deposit.py`. Docs: `docs/deposit.md`.

## Author decisions

None stated in this session. The work follows the proposal accepted in principle in #207
(Instagram announces; a free dated deposit with the Internet Archive or Zenodo holds the citable record).

## Plan / next steps

- Author: set `creator`, `license`, `license_url` and `site_url` in `release/deposit/settings.json`
  (`python3 tools/deposit.py missing` lists them). Then build after each posting and upload by hand.
- Suggestion: once a Zenodo DOI exists for a page, recording it next to the permanent ID would let the
  card cite it; that is a separate change.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` result in the pull request for #270.
