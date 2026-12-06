# Pull request blocker report: CodeRabbit approval on codex/ branches

## Produced

- Issue #614: `tools/pr_blockers.py` `review_gate()` now accepts a latest `APPROVED` CodeRabbit REST review of the head commit on `codex/` branches, matching `tools/review_gate.py` `decide()`.
- `docs/pr-blockers.md` and `tools/pr_blockers.py` docstrings updated to document that CodeRabbit `APPROVED` satisfies the gate on `codex/` branches while remaining reported on its own line.
- `tests/fixtures/pr_blockers_api.json` and `tests/test_pr_blockers.py` updated with a `codex/rabbit` fixture PR approved by CodeRabbit with no Claude review state, plus coverage for non-`codex/` branches and non-`APPROVED` / superseded / stale CodeRabbit reviews.

## Author decisions

None in this session.

## Plan / next steps

None.

## Status

Complete; `tests/test_pr_blockers.py` and `tests/test_review_gate.py` (41 tests), `.venv/bin/python tools/ci_local.py --only check --only public-guard`, and all 6 `.venv/bin/python tools/ci_local.py --only py-tests --shard K/6` shards (2952 tests, 35 skipped) pass. Browser/Node suites were not run (no site or studio JS/HTML files changed).
