# Chat record: public-site-headers

Date: 2026-12-07 (America/New_York).

## Produced

- Issue #674: `site/_headers` template, `tools/public_headers.py` (fills inline-script hashes), `tools/build_public.py` writes it; `tools/verify_public_headers.mjs`; tests `tests/public-headers.test.mjs`, `tests/test_public_headers.py`; `docs/public-headers.md`.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: add the verifier to the live-site check once the site is deployed with these headers.

## Status

Issue #674 done on a branch; pull request awaiting cross-vendor review.
