# Edition readiness report for every piece

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #276. Technical work only;
no line was confirmed or corrected, no piece was sorted, and no review data, `release/public.json`
or `exports/` file was changed.

## Produced

- `tools/edition_readiness.py`: for each of the 126 pieces, the Edition gates as
  `tools/post_poem.py` evaluates them (pool, lines verified out of total, stale reviews, filed or
  registered batch, shared-scan findings), whether `site/edition/<piece>.html` exists, and the one
  next action. Sorted nearest to publishable first. Text on stdout; with `--out`, `readiness.txt`
  and a private `index.html` (noindex, no external requests, light and dark). Read-only. `--out`
  must be outside the repository or the git-ignored `edition-readiness/`. No poem text in either.
- Export selection: each collection from the newest export in `exports/` holding it (header names
  the source of each); `--db` reads exactly one export.
- Tests: `tests/test_edition_readiness.py` (20 tests, fixture exports written at test time; review
  fixtures made from `j.json` in memory so no poem text is committed).
- Docs: `docs/edition.md`, "Readiness of every piece"; `.gitignore` entry; plan line.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: run it against a fresh full Studio export (`studio-cf/export_db.py`); the exports in
  the repository are partial snapshots, so on them only p001 has all gates clear.
- Suggestion: verify from the top of the report (p003, p004, p005, p002 are Series and need only
  lines verified; p002 also needs the author's shared-scan acceptance of `x-diary2`).

## Status

- Run on the committed exports: 126 pieces, 1 with all gates clear (p001).
- Gate: see the pull request for `tools/check.py` and `tools/ci_local.py` results.
