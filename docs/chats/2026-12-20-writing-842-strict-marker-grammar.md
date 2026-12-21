# Chat record: writing-842-strict-marker-grammar

Date: 2026-12-20 (America/New_York).

## Produced

- Verified the remote PR #842 head, branch and label (`ab654065`, `do-not-merge`) and that no other writer, session or cloud push was active, then took the work as sole successor writer. The previous worker's uncommitted record (`2026-12-20-writing-842-structural-ruling.md`) and its README row are kept unchanged (a checksummed private copy is held outside the repository).
- Red witnesses first: `StrictMarkerWitnesses` in `tests/test_review_gate.py`, one group per blocker of the OpenAI review (code samples, malformed lines, contradictory verdicts, missing ordering, CodeRabbit ordering and conflicts, commit inventory and author metadata, no-merge label variants). Each case is asserted in `decide`, `status` and `pr_blockers.review_gate`. Against the old code 20 of its 24 tests failed (61 failures, 10 errors). Correction, 2026-12-20: this record and the message of commit 25efe81 first said 19 of 24 (60 failures); 20 of 24 is the count for the final tests.
- One shared, fail-closed implementation in `tools/review_gate.py` that `tools/pr_blockers.py` now calls instead of keeping parallel logic: marker grammar and fence handling, duplicate-key JSON, 40-hex SHAs, (created_at, id) ordering, cross-source conflict rule, commit inventory (`commit_inventory`), label and title normalisation (`marked`, `is_wip`), head validation.
- Fixtures and tests migrated to what the strict gate requires (ids, timestamps, 40-hex SHAs, author emails, integer commit counts). `docs/pr-blockers.md` describes the rules.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion (not an author decision): the renewed review of the exact pushed head, A for the Codex parts and an OpenAI reviewer for the Claude parts. Keep `do-not-merge` and the cloud routine paused; nothing is merged.

## Status

Implementation and local gates done; see the inbox entries for the exact head and results.
