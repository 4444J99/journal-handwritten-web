# Key Sheet and book cipher tool

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #52.

## Produced

- `tools/key_sheet.py`: the private, author-operated tool for the Key Sheet / `page:line:word` book
  cipher contract (`docs/contracts/key-sheet-cipher.md`).
  - `validate`: checks a key sheet against the source-region manifest and the visibility-policy
    eligibility engine for a scope.
  - `encipher`: turns a sentence held in a private file into groups of `page:line:word[:glyph]`
    references, plus optional `cipher` combination atoms. It stops on any symbol the key lacks.
  - `resolve`: turns references back into atom ids and source boxes.
  - The tool refuses a sentence file or output inside the repository, refuses an authored key inside
    the repository, and refuses any text field (sentence, clue, hint, solution) in a key. It never
    stores or prints the sentence.
- `tests/test_key_sheet.py`: 20 tests, all with synthetic keys and placeholder symbols. They cover
  eligibility (withheld page, strike-through veto, Reserve and unassigned pools refused for
  `cipher-public`), entry/atom agreement, duplicate rules, case folding, gaps, glyph references, the
  round trip from reference to atom, lineage of the combination atoms, and the CLI's repository guards.
- `docs/contracts/key-sheet-cipher.md` (status and a "Tool" section) and `docs/plan.md` (T08
  hand-offs) updated.

## Author decisions

None stated in this session. The work follows the author's recorded wish for a game layer (things locked,
ciphered or hidden; all clues and hidden messages written by him; `docs/decisions.md`, #52).

## Plan / next steps

- Author: answer the research report's eight open questions (#52). Supply a key sheet and one test
  sentence, plus the page to cut its glyphs from (#53).
- Suggestion (Claude, from #52): starting with the Key Sheet and book cipher is still only a
  suggestion. No puzzle surface, lock, hint or solver credit is built; each needs the author's
  decision first.

## Status

- Built in this run. `python3 tools/check.py` and `python3 tools/ci_local.py` are run in the pull request.
