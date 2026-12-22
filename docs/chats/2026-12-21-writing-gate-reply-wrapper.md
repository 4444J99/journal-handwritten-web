# Chat record: writing-gate-reply-wrapper

Date: 2026-12-21 (America/New_York).

## Produced

- Ruling R34 (Orchestrator A): the gate held PR #849 because CodeRabbit's reply saying a fix was right is stored as an empty `COMMENTED` review.
- `tools/review_gate.py` leaves such a review out only when every inline comment is a CodeRabbit reply in a thread that was read in full, was resolved by CodeRabbit and ends with CodeRabbit's line `Review thread resolved.` `tools/pr_blockers.py` passes the same evidence.
- Witnesses were written first and failed against the old code. 154 tests in the two gate test files passed; `tools/check.py` passed.
- CodeRabbit's review of 2e07413 found quoted resolution text accepted, a truncated read uncaught and a paged listing that could skip a comment; all three fixed with witnesses first. Its fourth point (two open PRs sharing one head commit share one status) predates this change and is not changed.
- Read-only run on live #849 data with its label removed from the saved copy: MERGE with the thread evidence, the old HOLD without it.

## Author decisions

None in this session. Ruling R34 is Orchestrator A's.

## Plan / next steps

- Codex reviews the exact head; merge pinned to it.
- Not changed here: `review-gate.yml` ends in `startup_failure` on `pull_request_target`.

## Status

Pending independent review and merge.
