# Typeset edition

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run, issue #220.

## Produced

- `tools/build_edition.py`: builds `site/edition/<piece>.html`, a typeset page per piece whose top
  version has every line confirmed or corrected by the author (today only `p001`). Lineation and
  stanza breaks follow the manuscript; struck and inserted words follow the reader's markup.
  Facsimile (scan + reader link) and the catalogue card (`facsimile_post.build_card`) sit beneath,
  hidden until tapped. Print stylesheet prints the text alone. `--write`, `--check`, `--verbose`.
- `site/edition/p001.html`, recorded in `MANIFEST.sha256`.
- `tests/test_build_edition.py` (20 tests, in the `py-tests` suite of `tools/ci_local.py`).
- `docs/edition.md`: the rules, the page, the checks.

## Author decisions

None stated in this session. The work follows #207 ("we'd want a publication version").

## Plan / next steps

- Suggestion: link the reader to the edition page once the reader work in #216 lands.
- Suggestion: rebuild the edition (`--write`, then `tools/check.py --write`) whenever reviews change.

## Status

- See the pull request for the gate results.
