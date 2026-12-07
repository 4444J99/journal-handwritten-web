# Chat record: origin-audit

Date: 2026-12-07 (America/New_York).

## Produced

- `tools/origin_audit.py`: fails on any reference to another origin in a built site's HTML, CSS, JavaScript, manifest, feed and sitemap, and checks each page's document basics (charset first, lang, title, viewport, noindex, no inline handlers when the `_headers` policy forbids them).
- `tools/origin-audit-allow.json` (empty, with a ceiling so it can only shrink) and a `check.py` check, `origin-audit-allow`.
- `tests/test_origin_audit.py` (planted defects, allow list, CSP, a real fixture build); weight in `tools/py-test-weights.json`.
- `origin-audit` suite in `tools/ci_local.py` and a job in `.github/workflows/suites.yml`; section in `docs/check.md`; `docs/tools.md` regenerated.

## Author decisions

None stated in this session.

## Plan / next steps

- Issue #698, taken by a cloud worker; review by the other vendor before merge.

## Status

Ready for review.
