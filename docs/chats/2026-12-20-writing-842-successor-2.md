# Chat record: writing-842-successor-2

Date: 2026-12-20 (America/New_York).

## Produced

- Took PR #842 as sole writer at the verified head `34d9052` (remote branch unchanged), under Orchestrator A's ruling on the OpenAI HOLD of the Claude parts (seven blockers: R1, R2, G1-G4, R6; R1, G1 and G2 read only the gate's authorized accounts).
- Red witnesses first (`50b8640`): `SuccessorWitnesses` in `tests/test_review_gate.py`, every probe input of the review, asserted in `decide`, `status` and `pr_blockers.review_gate`, with a control per group. With the gate code of `34d9052`, 8 of its 14 tests failed (56 failures, 0 errors); the 6 that passed are the controls. The reviewer's own probe script reproduced all 9 failing rows.
- Fix (`c7cfc0d`), shared by both gates through `tools/review_gate.py`:
  - any malformed head state holds, even after a newer clear one (recovery: edit or delete the comment);
  - a marker counts only as a standalone top-level line outside fences, HTML elements and comments, lists, quotes and paragraphs;
  - one marker token per comment, any vendor;
  - the payload is validated in full before the stale check;
  - a non-approving CodeRabbit review without a usable commit id holds;
  - CodeRabbit is read on every branch, with approval coverage still limited to `codex/` branches;
  - a present account object needs a string login, and every inventory SHA must be 40 lowercase hex.

  The probe script now flips exactly its 9 failing rows, and its other 18 rows keep their outcomes. One older test that encoded the rejected reading 1 now expects a hold. `docs/pr-blockers.md` states the rules.
- Reading kept unchanged and named for the reviewer: a single marker token of the other vendor, from an account authorized only for this vendor, stays ignored. The seven blockers do not cover it.
- Corrected the record `2026-12-20-writing-842-strict-marker-grammar.md`: 20 of 24 witnesses failed there (61 failures, 10 errors), not 19 of 24. Commit `25efe81`'s message is left as written; the correction is in the record and in `c7cfc0d`'s message.
- Merged `origin/main` (`e9758e0`, #845 and #846). The only conflict was the table in `docs/chats/README.md`, resolved with both sides' rows kept.
- Evidence (red and green logs, probe script, gate logs): the conductor's writing review folder named 2026-12-20-842-successor-2 (outside the repository).

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion (not an author decision): an OpenAI reviewer reviews the new Claude commits at the exact pushed head. Whether A's PASS of the Codex part still stands is A's call: this fix changes functions that may hold surviving lines of `ab654065`. `do-not-merge` stays, the cloud routine stays paused, and nothing is merged.

## Status

Fix pushed to the PR branch; awaiting the OpenAI exact-head review.
