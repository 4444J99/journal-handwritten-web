# Chat record: review-gate-842-fixes

Date: 2026-12-20 (America/New_York).

## Produced

- Scheduled worker fixed CodeRabbit findings on PR #842: Co-authored-by read only from the trailer block, fence-aware state parsing in pr_blockers, string "false" accepted by both gates; tests added.
- Follow-up worker, after an independent HOLD on 0a4a49d: Co-authored-by trailers are now read by Git itself (`git interpret-trailers --parse --no-divider`, no repository or configuration) instead of a hand parser; a Git failure blocks both gates. Tests compare the gate with `git log` trailers on real commits for eleven witnesses, including a folded empty first value and an indented example line before a real co-author; regression tests for both gates, and a numeric-zero test that a different-vendor review makes meaningful.
- Reconciler, on live head 93e7f60: carried the Git-parsed trailer change onto that head, keeping its CodeRabbit restriction. `pr_blockers` now applies the same rule: CodeRabbit approval of the head covers only commits authored by Codex alone on a `codex/` branch, never Claude-only or mixed commits. When CodeRabbit covers a commit, `review_gate`'s MERGE reason names CodeRabbit; review-based coverage keeps the different-vendor wording. Parity tests in both test files: Codex-only, Claude-only, mixed.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: an independent different-vendor review of the new head; merging stays with the orchestrator.

## Status

Git-parsed trailer fix and CodeRabbit parity pushed as a fast-forward on 93e7f60. Waiting on a different-vendor review of the new head; not merged.
