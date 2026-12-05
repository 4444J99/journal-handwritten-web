# Plan section sync (JHW #556)

Worker session. Issue #556 asked for a report and gate for section drift between the repository plan and the Project plan.

## Produced

- `tools/plan_sync.py` reports headings present in only one plan and checks new drift against a reasoned allow-list.
- `tools/plan_sync_allow.json` records the two existing repository-only sections and why they remain one-sided.
- `tests/test_plan_sync.py` covers allowed drift, newly introduced drift (including the `--check` exit code), stale allow-list entries, literal trailing hashes, indented and fenced headings, and repeated headings (presence, not counts).
- `docs/plan-sync.md` documents the report, check, and reconciliation rule; `tools/check.py` runs it.

## Author decisions

None stated in this session. The scope came from the workforce issue (#556), not from the author, so no decision is recorded here or in `docs/decisions.md`.

## Plan / next steps

None.

## Status

Implemented; verification is recorded in the issue-closing commit.
