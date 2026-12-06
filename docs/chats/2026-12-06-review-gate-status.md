# Review gate as a commit status (JHW #622)

Worker session. Issue #622: the cross-vendor review rule lived only in worker prompts; a status on every
pull request makes it visible to anyone.

## Produced

- `tools/review_gate.py --status-json`: prints the `cross-vendor-review` commit status (sha, context,
  state, description, verdict). `success` when the gate says merge; `pending` while a review of the
  current head is awaited (none, running, stale head, draft); `failure` for unresolved findings,
  CodeRabbit changes requested on a `codex/` branch, a do-not-merge/diagnostic/WIP mark, or an unreadable head.
- `.github/workflows/review-gate.yml`: runs on `pull_request_target`, issue comment, a 15-minute schedule and manual dispatch, always from the
  default branch (no pull request code), permissions contents read, pull requests read, statuses write; never
  approves or merges.
- `docs/pr-blockers.md` documents the status; `tests/test_review_gate.py` has fixtures for success,
  pending, failure, a `codex/` branch with CodeRabbit approval, a stale head, and the workflow's shape.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: once the status has run on a few pull requests, require `cross-vendor-review` in branch protection.

## Status

Implemented and gated. No presentation interface or corpus content changed.
