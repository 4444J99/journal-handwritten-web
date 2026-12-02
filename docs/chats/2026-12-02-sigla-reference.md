# Sigla and lanes: one reference page

Date: 2026-12-02 (America/New_York). Scheduled cloud worker run for issue #455.

## Produced

- `docs/sigla.md`: the two letter systems side by side. Lanes (2026-11-25: `C` the notebook, `N`
  standalone original-era Notes, `P` unmatched photo witnesses, more possible) and genesis sigla
  (2026-11-28, #198, #200: `C` Codex, `S` Supplementum, `A`/`I` retired). For each letter: its
  system, what it names, where it appears (files, fields, tools) and the decision it comes from.
  Left open 12 is quoted as written and not answered. A short section notes that the coordinate
  levels `P`/`S`/`L`/`W`/`.C` are positions, not sigla. Found: no code constant holds the lane
  letters; the genesis sigla are in `tools/validate_coord.py`, `site/reader-coords.js`,
  `tools/variorum_ast.py` and `tools/tei_emit.py`.
- `tests/test_sigla_doc.py`: collects the genesis sigla from those constants and the lane letters
  from the README lanes list and the 2026-11-25 decision; fails when one is missing from the page
  (checked with a fixture letter) or the page cites a path that does not exist.
- `README.md`: lane `C` now reads "the notebook" (it read "Codex", the genesis siglum's name), and a
  note links `docs/sigla.md`. `docs/integration/variorum-coordinates.md` links it too.
  `docs/plan.md` names the page as a place to record the answer on `N`. No data or code changed.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions:
- When the author answers Left open 12, record it in `docs/decisions.md`, `docs/plan.md` and
  `docs/sigla.md`; if `N` becomes a genesis siglum, the validators' constants change with it and
  the test will require the page to list it.

## Status

Issue #455 is closed by this record's pull request. `python3 tools/check.py` and
`python3 tools/ci_local.py` were run; results are in the pull request.
