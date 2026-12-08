# Chat record: translations-compare-transclusion

Date: 2026-12-08 (America/New_York).

## Produced

- Workforce #739. The transclusion primitive (`transclude` lines, cycle and dangling-target errors) and a multi-column translation view already existed; this closes the remaining gaps.
- `tools/translations.py`: a `transclude` line with no `source` is an error (an unattributed reused line).
- `site/translations-layer.mjs` and `site/index.html`: with more than two translations the Translation dialog offers two choosers and compares the chosen pair; one or two translations and none show as before. Attribution (language, type, translator, role) is kept in both the column heads and the choosers.
- Tests in `tests/test_translations.py` and `tests/test_translations_layer.mjs` (synthetic placeholders only); `docs/translations.md` and the `docs/asks.md` row updated.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: none beyond cross-vendor review of the PR.

## Status

Pull request open for review.
