# Ecosystem test: a poet's name is not a repository

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run (found while gating #47).

## Produced

- `tests/test_ecosystem_doc.py`: `test_none_claims_match_the_code` failed on `main` after #361, because
  `tools/committee.py` seats the poet Chaucer under the slug `chaucer`, which the test read as the
  repository `4444J99/chaucer`. `repo_reference()` now counts a one-word repository name only as an
  owner/repo pair, a URL or a path segment; hyphenated names still count wherever they appear. A test
  holds both cases.

## Author decisions

None.

## Plan / next steps

None.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` run before merging.
