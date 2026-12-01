# Variorum tokenizer and coordinates: property tests

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #395.

## Produced

- `tests/test_variorum_properties.py`: property tests over generated poems from a fixed seed. The generator covers odd punctuation, hyphenation across lines, empty and whitespace-only lines, mixed scripts, combining marks, very long lines and repeated words. Each poem must:
  - tokenize losslessly;
  - round-trip every word, `.C` and `.p` address, with and without the piece prefix;
  - validate inside the two-digit grammar;
  - build to the same bytes twice.
  - Diffing a version with itself must give no operations.
  - Changing a later line must leave earlier lines' coordinates alone.
  - Adding unrelated versions to a copy of `source/canonical.json` must leave every existing version's AST and every piece's default version unchanged.
- `tests/test_variorum_properties.mjs`: the same generator for the reader's port, `site/reader-coords.js`. It checks:
  - lossless segments and offsets;
  - parity with the Python tool on the generated lines;
  - address round-trips;
  - stability when a version is added to `site/data/j.json`.
- Defects the tests found, each fixed with a minimal regression test (`RegressionTests` in the Python file):
  - Letters outside ASCII were dropped from words (`café` became `caf`).
  - `_` was dropped entirely. Three corpus lines lost their underscore blanks; these are now `.p` punctuation.
  - A combining mark split its word and became punctuation. It now stays on its letter as part of one `.C`.
  - `a. . b` skipped a sentence id (S03 with no S02), which the validator rejects. A sentence now ends at most once between two words.
  - `.s<n>.C<nn>` and `.m<n>.C<nn>` resolved to the word's character, not the syllable's or morpheme's.
  - The JavaScript port treated U+FEFF as whitespace and U+0085 as punctuation, the opposite of Python. Both now use Python's `str.isspace()` set.
- `tools/variorum_ast.py`:
  - New `line_segments()`, `char_class()` and `word_chars()`.
  - `load_canonical_piece(..., canonical=)` accepts an already-parsed file.
  - A disabled enricher no longer retries `import pronouncing` for every word (same output, faster).
- `tools/validate_coord.py`: characters are checked by joining back to the word, and `.C` after `.m` / `.s` resolves inside that node.
- Every corpus version's coordinates are unchanged. A before/after build of all 156 versions differs only in the three underscore lines, and only in their punctuation lists.
- Docs: `docs/integration/variorum-ast-store.md` (word, punctuation and character rules) and `docs/integration/reader-coordinates.md` (the new test).

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion (Claude): a standalone `-` or `'` between spaces is still a word with `.C01` = `-`, as before (116 such runs in the corpus). The frozen grammar says punctuation is never counted in `.C`. Changing this would renumber words in those lines, so it is left for the author to rule on.

## Status

- Built in this run. `python3 tools/check.py` and `python3 tools/ci_local.py` are run in the pull request.
