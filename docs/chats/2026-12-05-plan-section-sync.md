# Plan section sync (JHW #556)

Worker session. Issue #556 asked for a report and gate for section drift between the repository plan and the Project plan.

## Produced

- `tools/plan_sync.py` reports headings present in only one plan and checks new drift against a reasoned allow-list.
- `tools/plan_sync_allow.json` records the two existing repository-only sections and why they remain one-sided.
- `tests/test_plan_sync.py` covers allowed drift, newly introduced drift, and report-only behavior.
- `docs/plan-sync.md` documents the report, check, and reconciliation rule; `tools/check.py` runs it.

## Author decisions

- The two plans must be checked for section drift, with intentional differences recorded with reasons.
- Reconciliation must not rewrite the author's statements.

## Plan / next steps

None.

## Status

Implemented; verification is recorded in the issue-closing commit.
