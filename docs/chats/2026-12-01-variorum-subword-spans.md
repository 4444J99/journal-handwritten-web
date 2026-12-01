# Variorum sub-word spans (R4)

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #200.

## Produced

- `tools/validate_coord.py`: `subword_span_errors`, run for every word by `validate_ast`. This is rule R4 from the #200 `check_parts.py` draft. Syllables partition the word. Morpheme `char_span`s are bounded, match their text and are contiguous.
- `tools/variorum_ast.py`: syllables now come from pyphen's break positions applied to the word itself (`Enricher.split`). Stress is attached only when CMU's count matches the parts; otherwise it is `?`, and no empty syllables are padded in.
  - Before the fix, an enriched build of the corpus gave 475 of 8,470 words an empty syllable and 77 words syllables that did not rejoin the word.
  - After the fix, 0 validator errors, and 7,790 words carry stress.
- Tests: `tests/test_validate_coord.py` (`SubwordSpanTest`), `tests/test_variorum_ast.py` (`SyllableSplitTest`; the CMU case is skipped when `pronouncing` is absent).
- `docs/integration/variorum-coordinates.md`: the rule and the builder's behaviour.

## Author decisions

None stated in this session.

## Plan / next steps

- What #200 asked for, and where it stands:
  - Tokenizer / AST: `tools/variorum_ast.py`.
  - Coordinate validator in the gate: `tools/check.py` runs `validate_coord` over every version, and `ci_local.py` runs `check.py`.
  - Sub-Word Loupe and notes drawer: PR #229.
  - Sub-word span rule: this run.
- The rest of the #200 draft is not built, because the repository chose to build ASTs in memory (`docs/integration/variorum-ast-store.md`) rather than store them:
  - schema and stored-hash checks;
  - line-region-map parity;
  - the release gate on AST `pub_status`.
- Author (open): numbering of the original and filled-in sets toward 100, the platforms besides Instagram, and the count of originals (`docs/decisions.md` open item 14).

## Status

- Built in this run. `python3 tools/check.py` and `python3 tools/ci_local.py` are run in the pull request.
