# Chat record: review-gate-coderabbit-fixes

Date: 2026-12-20 (America/New_York).

## Produced

- PR #842: CodeRabbit approval now covers only commits authored solely by the branch default vendor (`review_gate._coverage`); numeric-zero test uses a different-vendor commit; regression test for a Claude commit on a `codex/` branch.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: orchestrator re-checks Codex and CI on the new head before a head-pinned merge.

## Status

Done; PR #842 left open for the orchestrator.
