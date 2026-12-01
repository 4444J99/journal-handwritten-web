# Posting log: what was posted, when, and what comes next

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run, issue #250.

## Produced

- `tools/posting_log.py`: the posting log of the facsimile lane. Reads `release/facsimile/posted.json`,
  the `POSTED` markers and the dated package folders; builds the summary (posted history, days without
  a post, slated-but-missed packages, the next two weeks place by place with gaps, held and retired
  packages) and the check (slot collisions, posted packages rebuilt, a malformed record).
- `tools/facsimile_post.py`: new subcommands `report` (text summary, `--json`), `dashboard` (private
  HTML page with embedded thumbnails, default `release/posts/dashboard.html`, git-ignored, `noindex`,
  refused under `site/`, `studio/`, `studio-cf/`) and `check` (exit 2 on findings). `queue` slots now
  carry their place number. `posted` keeps a fingerprint of each newly recorded package (folder relative
  to the packages root and the sha256 of its manifest) under `posted.json` `packages`. `build()` refuses
  a folder marked `POSTED`; `page` refuses a page already posted. The package-folder helpers moved to
  `tools/posting_log.py` (re-exported from `facsimile_post`).
- `tools/check.py`: runs the posting-log check (`posting log:` line).
- `tests/test_posting_log.py` (32 tests). `docs/facsimile.md`: "The posting log".

## Author decisions

None stated in this session. The work follows issue #250.

## Plan / next steps

- Suggestion: after each post, run `posted` then `report`; open the dashboard before building the next
  queue.
- Suggestion: if the author's pace becomes fixed at one a day, run `check --per-day 1` (and change the
  default in `tools/check.py`).

## Status

- `python3 tools/check.py` OK (`posting log: 0 problem(s)`). `tests/test_posting_log.py` 32 pass;
  `tests/test_facsimile_post.py` 32 pass.
- `python3 tools/ci_local.py` in the cloud container, branch and unmodified `main` side by side: check,
  studio-cf-py, release-gate PASS on both; py-tests (2 failures, 5 errors: the same seven tests by name,
  font venv on the archive volume and git-config environment), node-tests (1) and studio-cf-node (8)
  fail identically on both. No new failure.
