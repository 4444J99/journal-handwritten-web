# Chat record: review-gate-mixed-authors

Date: 2026-12-19 (America/New_York).

## Produced

- `tools/review_gate.py` now fetches every PR commit (`pulls/N/commits`), reads each commit's vendor from author metadata and Co-authored-by trailers, and requires a clean head review by a vendor different from each commit's vendor. A mixed Claude/Codex stack needs both vendors' clean reviews. Incomplete commit metadata holds.
- `tools/pr_blockers.py` enforces the same per-commit condition (fetches `pulls/N/commits`, reuses `review_gate.commit_vendors`); fixture and mixed-author regressions added.
- Tests: `MixedStackTests` in `tests/test_review_gate.py`.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: a different vendor reviews the exact head before merge.

## Status

Committed on branch, awaiting cross-vendor review.
