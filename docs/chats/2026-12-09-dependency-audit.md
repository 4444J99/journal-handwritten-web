# Chat record: dependency-audit

Date: 2026-12-09 (America/New_York).

## Produced

- `tools/dependency_audit.py`: report-only audit of build dependencies. OSV batch query (or a recorded response), runtime-version drift across workflows, and pin disagreement between `requirements.txt` and `studio-cf/requirements-build.txt`. Exit 0 / 2 / 3 (cannot assess, never green).
- `tools/dependency_audit_issue.py`: keeps one issue, `Dependency audit findings`, current (same pattern as `tools/public_audit_issue.py`).
- `.github/workflows/dependency-audit.yml`: weekly and on demand, least-privilege permissions.
- `tests/test_dependency_audit.py` (advisory found, none found, API unreachable, drift, issue plan, workflow shape); weight in `tools/py-test-weights.json`; section in `docs/check.md`; `docs/tools.md` regenerated.

## Author decisions

None stated in this session.

## Plan / next steps

- Issue #757, taken by a cloud worker; review by the other vendor before merge.
- Suggestion (Claude, not decided): once `package-lock.json` is committed for `studio-cf`, the audit checks locked versions instead of lowest allowed ones.

## Status

Ready for review.
