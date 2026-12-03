# Release day: the session record written by the run

Date: 2026-12-03 (America/New_York). Scheduled vers.forms lane run; issue #501.

## Produced

- `tools/release_day.py --record`: writes `docs/chats/D-release-day-run.md` (Produced, Author
  decisions: "None stated in this session", Plan / next steps, Status) from the run's summary and
  its row in `docs/chats/README.md` (newest first), and adds both to the printed `git add` list;
  without `--write` it prints the record and row. A rerun on the same day rewrites the one record
  and row; a rerun with the same result writes nothing; lines between `<!-- operator lines -->`
  markers are kept; a record the tool did not write is left as it is. The record names ids,
  pages, dates, repository paths and folders under `POSTS` only (no local path, no poem text; a
  held page's reason by kind).
- A same-day rerun keeps the pages and files an earlier run that day recorded (a `carried` comment
  line in the record), so a second run that finds nothing new does not erase the first run's log.
- `tests/test_release_day.py`: thirteen new tests (first run, rerun, a later run keeping what an
  earlier one recorded, no-change rerun, dry run, operator lines, hand-written record, same bytes,
  README without a table, no local path from any step, only its own README row replaced, and two end-to-end runs in a copy of the repository).
- "No-change day" in the issue is read as a same-day rerun with the same result (writes nothing):
  a day with no repository change still gets its record, since every session logs itself.
- `docs/release-daily.md` ("The day's session record") and the synopsis in `docs/facsimile.md`.
- The missing README row for the hand-written `2026-12-03-release-day-run.md`.

## Author decisions

None stated in this session.

## Plan / next steps

- The daily run uses `--write --record` from the next run on, so its record and row come from the
  tool.

## Status

Nothing posted, no line confirmed, no piece sorted. `python3 tools/check.py` and
`python3 tools/ci_local.py` were run; results are in the pull request.
