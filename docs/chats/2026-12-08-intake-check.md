# Chat record: intake-check

Date: 2026-12-08 (America/New_York). Scheduled cloud worker, issue #719.

## Produced

- `tools/intake_check.py`: cross-checks the tables in `docs/intake/*.md` against `site/data/ids.json`,
  `source/canonical.json`, `docs/sigla.md` and `docs/witnesses.md` (identifier collisions and sequence,
  page and piece existence, lane and witness terminology, no raw media, no poem line). `--json` mode.
- Wired into `tools/check.py` as the `intake` check (selected by `--changed` when its inputs change).
- `tests/test_intake_check.py` with synthetic fixture trees; weight added to `tools/py-test-weights.json`.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: once the author's Mac session registers the proposed identifiers, mark the intake page
  `Status: **registered**` so the collision rule no longer applies to it.

## Status

Tool, check and tests added; pull request open for review. Nothing registered; no yellow-notebook or
camera-roll item entered in `source/` or `release/`.
