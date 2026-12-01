# One command for the daily facsimile run

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #415.

## Produced

- `tools/release_day.py [--today D] [--per-day N] --db EXPORT [--out-root POSTS] [--write]`: runs the
  operator's daily steps in order: the posted sweep, the queue for today (only with a Studio export;
  without one it slates nothing and exits 2), the edition and notebook-map refresh when `posted.json`
  changed (otherwise only checked), the posting-log check, and the hand-off batch check for each
  `POSTS/batch-*` folder. Dry run by default: the sweep runs on a scratch copy of `posted.json`, the
  queue builds into a scratch copy of `POSTS`, the edition and map are built into scratch folders and
  compared with the files on disk. `--write` performs the writing steps and prints the exact
  `git add` list (with `tools/check.py --write` first when `site/` changed); it never commits. Ends
  with a summary: recorded, slated today, held with reasons, failing, and whether
  `tools/check.py --write` is needed. Exit 0 / 2 / 64.
- `tests/test_release_day.py` (on a temporary copy of the repository): a dry run changes nothing
  (with and without an export); `--write` after a fixture `POSTED` marker records it, refreshes the
  notebook map and lists the files to add, and a second run has nothing to commit; a run with no
  export reports that the gate needs `--db` and slates nothing; bad `--per-day`, `--today` and
  `--db` exit 64.
- `docs/release-daily.md` now leads with the one command; the separate steps stay below it for
  reference. `docs/facsimile.md` lists the command.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions:

- On a day when a page has already been posted, `queue --start TODAY` still slates `--per-day` new
  pages on that day, and the posting-log check then reports the day as over its places (seen in a
  test run on a copy). The one command reports it under "failing"; whether the queue should start
  the next day once today's places are taken is the author's pace to state.

## Status

Issue #415: pull request opened with `python3 tools/check.py` and `python3 tools/ci_local.py` run.
