# Review gate hardening after #597

## Produced

- Issue #603: `tools/review_gate.py` ignores review-state markers inside fenced code blocks.
- Title markers (`WIP`, `diagnostic`, `do-not-merge`) need a colon or dash after a leading word, or brackets; "Diagnostic page for X" no longer holds.
- Fixture `tests/fixtures/review_gate_codex_summary.md`: a multi-line Codex summary comment edited in place, with a test.
- The reviewer-identity limit (Claude reviews and Codex Cloud share one account) is documented in the code, not solved.

## Author decisions

None in this session.

## Plan / next steps

- Suggestion: a dedicated reviewer account or app for Claude reviews, which would close the identity gap.

## Status

Complete except the identity point above; `tests.test_review_gate` and `tools/check.py` pass.
