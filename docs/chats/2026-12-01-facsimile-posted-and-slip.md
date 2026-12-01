# Facsimile queue: record posts, retire slipped packages

Date: 2026-12-01 (America/New_York). Scheduled vers.forms lane run (3h). Follows PR #211.

## Produced

- `tools/facsimile_post.py posted`: writes posts into `release/facsimile/posted.json`, the
  release list the queue reads. It sweeps `POSTED` markers in package folders (the date is the
  marker's own text when that is `YYYY-MM-DD`, else the day the file was made) or takes one
  `--page` and `--date` on the author's word. Existing entries are never overwritten.
- `queue` now moves unposted packages it no longer slates to `<out-root>/_superseded/<start>/`,
  intact. Nothing had been posted by 2026-12-01, so the schedule slipped a day and the earlier
  run's folders for the same pages sat beside the new ones under other dates. A folder holding
  `POSTED`, or one the tool did not build, is never moved.
- Tests for both (`tests/test_facsimile_post.py`); usage in `docs/facsimile.md`.
- Outside the repository: the queue rebuilt from 2026-12-01 with the restored Studio export
  (16 packages, all four lighter-gate checks pass; diary4a held as a flagged page).

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: each lane run starts with `posted --out-root <posts>` then `queue --start <today>`,
  so the board's top two are always the first unposted pages.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` PASS (836 py tests, node, studio-cf,
  release-gate unchanged).
