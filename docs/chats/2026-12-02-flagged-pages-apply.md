# Flagged pages: the saved choices into a Studio import pack

Date: 2026-12-02 (America/New_York). Scheduled cloud worker run for issue #452.

## Produced

- `tools/flagged_review.py apply CHOICES.json --db EXPORT [--out PACK_DIR] [--at ISO] [--write]`:
  the step after the author marks the 32 flagged pages in the sheet. A dry run unless `--write`.
  - Validates the saved `flagged-pages-choices.json`: only flagged pages, only `post`, `withhold`,
    `remove` or `null`; anything else exits 2 naming the entry. `null` pages are left as they are.
  - Studio decisions in the form the Studio writes (`{"choice", "note", "at"}`): post → `public`,
    withhold → `private`, remove → `private`, for `vis-<page>` (read by the gate) and each flag key
    naming the page (the Studio's cards, e.g. `vis-diary37-spread`). Keys already holding that choice
    are skipped; existing notes are kept. `--write` writes `PACK_DIR/decisions/<key>.json` only
    (default `release/review/flagged-pages-pack`, git-ignored) and refuses `site/`, `studio/`,
    `studio-cf/`, `playground/`, `release/posts/`. The pack passes `studio-cf/import_export.py`'s scan.
  - A removal plan for each page marked remove: tracked files named for the page and tracked text files
    naming it, the spread and facing page, and the git-history fact. Printed, and saved as
    `REMOVAL-PLAN.txt` in the pack with `--write`. Nothing is deleted.
  - A summary: counts per choice; release / hold / skip; for each page marked post, what the queue's own
    pre-gate check (`facsimile_post.before_gate`) would still hold it for with the pack in place.
- `tests/test_flagged_review.py`: an `Apply` class (exact documents, invalid files exit 2, null pages,
  dry run, `--write` scope, refused folders, the import scan, the removal plan on the repository and on a
  fixture tree, nothing deleted).
- `docs/facsimile.md` ("Carrying the choices into the Studio") and `docs/release-daily.md` link it.

Found while building it: `facsimile_post.before_gate` holds every flagged page before the gate,
whatever its `vis-<page>` decision, while `docs/release-daily.md` ("Holding or skipping a page") says
`vis-<page>` = `public` slates a flagged page. So a page the author marks post is still held by the
queue today. `apply` reports this per page; the queue was not changed (outside #452).

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions:
- Decide whether `before_gate` should release a flagged page once `vis-<page>` is `public`, so the docs
  and the queue agree. Until then a post choice only passes the gate's `people` check.
- When the author has marked the sheet: run `apply` as a dry run, read the plan, then `--write` and import.

## Status

Issue #452 is closed by this record's pull request. `python3 tools/check.py` and `python3 tools/ci_local.py`
were run; results are in the pull request.
