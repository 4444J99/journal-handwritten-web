# Chat record: review-gate-drop-target-trigger

Date: 2026-12-22 (America/New_York).

## Produced

- Orchestrator A's R43 (00:29 ET): `review-gate.yml` loses its `pull_request_target` trigger, whose runs ended in `startup_failure`. Comment, schedule and manual runs stay; the repository's Actions policy is unchanged and `pull_request` is not used.
- The workflow's top comment, its trigger test and `docs/pr-blockers.md` now say that a push or label change starts no run and that whoever merges runs `tools/review_gate.py` by hand.

## Author decisions

None stated in this session.

## Plan / next steps

- Codex reviews the exact head; merge pinned to it.

## Status

Pending independent review and merge.
