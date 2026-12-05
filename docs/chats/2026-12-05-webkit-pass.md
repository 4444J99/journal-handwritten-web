# WebKit pass of the reader (JHW #555)

Cloud worker session. Issue #555 asked for a WebKit run of the phone checks as an optional suite.

## Produced

- `tools/verify_webkit.mjs`: Playwright WebKit (or `--engine chromium`) over `site/` at six phone viewports, light and dark; skips with exit 3 and a reason when Playwright or the browser is missing.
- `tests/webkit-reader.test.mjs` and the optional `webkit` suite in `tools/ci_local.py` (runs only with `--only webkit`); an optional `webkit` job in `.github/workflows/suites.yml`; fixtures in `tests/test_ci_local.py`.
- `docs/verification/webkit-reader-2026-12-05.md`: results, 12 of 12 clean in both engines, no difference found, and what is not covered.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: the author's own iPhone check stays open; this pass does not replace it.
- Suggestion: if WebKit differences appear later, add the zoom and note-panel checks to the Playwright script.

## Status

Implemented; `python3 tools/check.py` passes. No presentation text was touched.
