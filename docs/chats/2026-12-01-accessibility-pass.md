# Accessibility pass on the reader and the Studio

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #252.

## Produced

- `tools/a11y_audit.mjs` (in-page audit, focus snapshot, in-memory Studio storage binding) and
  `tests/a11y.test.mjs` (headless Chrome over CDP, offline; runs in the node-tests suite of
  `tools/ci_local.py`; skips with the reason when Chrome is absent). The test fails on the previous
  `main` and passes after the fixes.
- Fixes: contrast of secondary text in the reader, the edition page (`tools/build_edition.py`, page
  regenerated) and the Studio; the reader search box's focus indicator; the Studio's hidden photo inputs
  removed from the Tab order. The alt-text templates merged in #231 are kept as they are; the test
  checks every rendered scan image against them, recomputed from `site/data/j.json`.
- `tests/reader-search.test.mjs` (from #260) failed about 1 run in 6 on `main` and on this branch: it
  counted a request only after its file read finished, so a page image already in flight from the step
  before looked like a fetch made while searching offline. Requests are now counted on arrival; the
  assertion is unchanged. Its Chrome profile removal also retries now (the `ENOTEMPTY` race fixed
  in the other reader tests under #240). 0 failures in 15 runs afterwards.
- `docs/accessibility.md` lists what is checked, the alt-text form and the fixes. Manifest regenerated.

## Author decisions

None stated in this session. The alt text follows the decision recorded in #207 ("uniform and machine
generated derived from metadata").

## Plan / next steps

- Suggestion: whether the reader's alt text should also carry line and block counts, as the facsimile
  slides do, is the author's call; the templates from #231 are kept unchanged here.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` compared with `main` in the pull request for #252.
