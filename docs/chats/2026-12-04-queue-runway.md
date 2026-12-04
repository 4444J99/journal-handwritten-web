# Queue runway (JHW #520)

Cloud worker session. Issue #520 asked for a report of how many days of ready posts are left.

## Produced

- `tools/queue_runway.py --db EXPORT --per-day N [--warn-days D] [--json]`: counts the pages that are
  ready (gate and limits pass, not flagged, not posted), the days they cover at 1, 2 and 3 a day, the
  first page that would block with its reason, and a `LOW` marker below `--warn-days` (default 5).
  Report only; builds into a scratch folder. Exit 0, 3 when LOW, 64 on usage.
- `tools/release_day.py`: step 6 and a `runway` line in the summary (no change to its exit code).
- `tests/test_queue_runway.py` (synthetic page set: all ready, a held page mid-queue, a gate failure,
  an empty queue, paces 1 to 3; command-line runs on the real export) and two cases in
  `tests/test_release_day.py`.
- `docs/release-daily.md`: a "Runway" section; `docs/tools.md` regenerated.

## Author decisions

None stated in this session.

## Plan / next steps

- None. Cadence stays open (docs/decisions.md, "Left open" 7).

## Status

Implemented; `python3 tools/check.py` and the Python suite pass. No presentation text was touched.
