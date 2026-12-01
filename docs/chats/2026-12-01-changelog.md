# Changelog generated from main's history

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #425.

## Produced

- `tools/changelog.py`: reads every first-parent commit of `main` (default `origin/main`, else `main`,
  else `HEAD`) after `2744d7a`, the commit that wrote the hand-written `v2026.11.05` section. Squash
  subjects are copied as written with their `(#N)`; a GitHub merge commit ("Merge pull request #N
  from ...") shows the first line of its body (the pull request title) plus ` (#N)`. Grouped by week
  (Monday to Sunday, America/New_York, newest first), then by area (Studio, Reader, Facsimile,
  Variorum, Audio, Docs, Tests and gate, Other) from a fixed keyword table: the keyword found earliest
  in the subject's prefix (before the first `: `), else earliest in the subject. Writes no summaries.
  - `--write` rewrites only the block between its two HTML comment markers; the title and every
    section from `## v2026.11.05` on are kept byte for byte.
  - `--check` exits 1 when a merged subject is missing or the hand-written sections no longer hash to
    the recorded sha256; exit 2 when history does not reach the base (shallow clone).
- `CHANGELOG.md` regenerated: 240 merged subjects through `b55b074` (#440).
- `tools/ci_local.py`: runs `changelog.py --check` after the suites; a failure is a **warning in the
  receipt's notes, not a failed suite**, so a fresh merge (whose subject the changelog cannot hold yet)
  does not break the next worker's gate.
- `tests/test_changelog.py`: a fixture git repository (with a Sunday-night New York commit that is
  Monday in UTC, and a GitHub-style merge commit) covers week and area grouping, byte-for-byte
  preservation of the older sections, idempotent `--write`, `--check` before and after a new merge,
  an edited older section, refusals, and the ci_local warning.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions: run `python3 tools/changelog.py --write` in the same pull
request as other docs upkeep, or after a batch of merges, whenever the ci_local receipt shows the
changelog warning.

## Status

Issue #425 closed by this record's pull request. Nothing posted or published.
