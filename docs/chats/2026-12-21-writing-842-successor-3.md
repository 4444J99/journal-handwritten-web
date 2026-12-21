# Chat record: writing-842-successor-3

Date: 2026-12-21 (America/New_York).

## Produced

- Took PR #842 as sole writer at the verified head `b36c48c` (remote branch unchanged), under Orchestrator A's ruling on the OpenAI HOLD 2 at that head. That HOLD named two blockers: R1, a malformed current-head state could still clear; G1, a preformatted code sample could clear. The ruling sets two simpler rules and asks for no new parsing.
- Red witnesses first (`d1c5330`): `DefensiveWitnesses` in `tests/test_review_gate.py`, asserted in `decide`, `status` and `pr_blockers.review_gate`. With the gate code of `b36c48c`, 19 subcases failed, and every control passed. The red set covers:
  - the R1 null and missing variants: Codex status null, missing or not a string; completed findings null, missing or not a verdict; Claude findings null or missing;
  - the reviewer's two G1 fixtures: a `<pre` opening tag spread over two lines, and a quoted attribute containing `<`;
  - other raw `<` shapes, plus text that only looks like a code span.

  The reviewer's two probe scripts, copied unchanged, reproduced the reviewer's output at `b36c48c` row for row.
- Fix (`2be502a`) in `tools/review_gate.py`, the module both gates call:
  - R1: `_verdict` runs the field-type check on every payload before the stale check, the head's included. Malformed head evidence holds even when a later valid review follows.
  - G1: the line-by-line HTML tag regex, the void-tag list and the HTML-comment tracking are deleted. A marker counts only when no raw `<` precedes it outside a backtick code span or fenced block, whatever tag shape follows. A code span opens only on a whole backtick run that no backtick or backslash precedes. A backtick left unpaired on any earlier line makes every `<` before the marker count.
  - The one exempt line is Codex's header, `<!-- codex-pull-request-review-summary -->`, exactly. Codex's real review body puts it before the marker, so without the exemption no Codex review could clear. This reading is named for the next review.
  - `docs/pr-blockers.md` states the new rules.
- Two former controls now hold, as G1 requires: a closed `<details>x</details>` before the marker, and inline `<b>`. They moved from `test_marker_context_controls_still_clear` to the new hold test.
- One consequence named for A: a head Codex state that is still running but carries an explicit null findings value is now malformed (status failure, not pending). This matches the stale reading 2 that A accepted.
- After the fix, the reviewer's defensive probe flips exactly its 6 blocker rows to HOLD. All 26 rows of its readings probe are unchanged.
- Found and not fixed, because it is outside the ruling: a fence indented one to three spaces inside a list item. A column-0 fence line ends the list item and opens a new top-level fence. The gate reads it as closing the first fence, so a bare marker after it can clear. This was already true at `b36c48c`. An informational probe in the evidence folder shows it. The decision is A's.
- No merge of `origin/main` was needed; it was already contained.
- Evidence (red and green logs, probe copies, comparison, gate logs): the conductor's writing review folder named 2026-12-21-842-successor-3 (outside the repository).

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion (not an author decision): an OpenAI reviewer reviews the new commits at the exact pushed head, including the Codex header exemption and the indented list-fence finding. `do-not-merge` stays, the cloud routine stays paused, and nothing is merged.

## Status

Fix pushed to the PR branch; awaiting the OpenAI exact-head review.
