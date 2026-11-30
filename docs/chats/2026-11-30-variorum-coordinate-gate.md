# Variorum coordinate validator wired into the local check

Date: 2026-11-30 (America/New_York). Scheduled vers.forms lane run. Follows PR #208 (issue #198 steps 0–2).

## Produced

- `tools/check.py` now builds an AST for every version in `source/canonical.json` (without the
  optional NLP stack, so a bare checkout runs the same gate) and runs `tools/validate_coord.py`
  on it. Any coordinate error fails the check as a `COORDS` line. `tools/ci_local.py` runs the
  check, so the gate covers both.
- Fixed a tokenizer defect the gate exposed: a run of terminal marks standing apart from a word
  (`fake ...`, `well ?!`) advanced the poem-global sentence id once per mark, leaving gaps in
  S. A run now ends the sentence once. Five of 156 versions (p017, p018, p020, p025, p101) failed
  before the fix; none fail after. No release was made from any of them (`release/public.json`
  is empty), so no published coordinate changes.
- Regression tests: ellipsis and `?!` runs, and a test that runs the same gate over the whole
  canonical source (`tests/test_variorum_ast.py`).

## Author decisions

None stated in this session. The rule applied is the one already frozen in
`docs/integration/variorum-coordinates.md`: S is poem-global and contiguous from S01.

## Plan / next steps

- Suggestion: still open from #200 — the reader loupe and notes drawer (UI), and storing the
  built ASTs (`docs/integration/variorum-ast-store.md`).
- Suggestion: add the sub-word precedence rule (morpheme vs syllable) to the validator once the
  author freezes it (#198 point 4).

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` (studio-cf-node skipped: starts
  wrangler) PASS: 782 py tests, 195 node tests, 69 studio-cf py tests, release-gate unchanged.
