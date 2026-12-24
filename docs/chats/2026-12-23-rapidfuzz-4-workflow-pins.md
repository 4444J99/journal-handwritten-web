# Chat record: rapidfuzz-4-workflow-pins

Date: 2026-12-23 (America/New_York).

## Produced

- Mechanical Dependabot follow-up to PR #858 (head `a661ca34`): `requirements.txt` now requires `rapidfuzz>=4.0.1`.
- `python3 tools/sync_workflow_requirements.py --write` updated `.github/workflows/suites.yml` `PIP_PACKAGES` so the suites workflow matches `requirements.txt`. Workflow permissions and Dependabot secret separation were left unchanged.
- Local verification: `tools/check.py` OK; `tests/test_workflow_pins.py` 18 tests OK; `tests/test_match_witnesses.py` 21 passed; all six `py-tests` shards passed; skip-budget PASS.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: open a pull request against `main` that supersedes #858; Maintainer/Pulls handles merge after the other vendor's review.

## Status

Local suites passed; pull request pending.
