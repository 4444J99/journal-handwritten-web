# Facsimile tooling: every branch tested

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #273.

## Produced

- `tests/test_facsimile_branches.py` (58 tests). With the existing `tests/test_facsimile_post.py` and
  `tests/test_facsimile_palette.py`, `tools/facsimile_post.py` and `tools/facsimile_gate.py` are at
  100% statement and branch coverage (coverage.py, `--branch`); before: 81% and 90%.
  Covered: each of the four lighter-gate checks failing alone and all four together, in the checker
  and in a package built by `build()`; the JPEG parser on every marker path; a held (flagged) page,
  skipped and never built; a page failing the gate, skipped with every reason; a posted page never
  rebuilt (`build()` on a POSTED folder, `page` on a page in posted.json or marked in any folder,
  `queue` and `queue --rebuild-queue`); a queue built twice into separate folders and rebuilt in place,
  byte for byte; every command-line path (`page`, `queue`, `posted`, `report`, `dashboard`, `check`).
- Fixes for two bugs the tests exposed:
  1. `facsimile_gate.jpeg_metadata_segments` returned "clean" for a file whose header ended before
     the start of scan (SOI only, JFIF header only, EOI first, a segment running past the end), so a
     slide with no image data passed the metadata check. It now raises, and the check fails.
  2. `build()` and `queue()` accepted any date Python's `date.fromisoformat` takes, e.g. `20261130`
     or `2026-W48-1`. The date names the package folder and the card, and the posting log only reads
     folders named YYYY-MM-DD, so such a package was invisible to `report`, `check` and
     `--rebuild-queue`. Both now take a real calendar date written YYYY-MM-DD only (exit 64 from the CLI).
- `docs/facsimile.md`: the metadata check's wording, the tests and how to measure coverage.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: keep the coverage at 100% when either tool changes; the command is in `docs/facsimile.md`.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` PASS (see the pull request for #273).
