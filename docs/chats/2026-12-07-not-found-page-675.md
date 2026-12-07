# Chat record: not-found-page-675

Date: 2026-12-07 (America/New_York).

## Produced

- `NOT_FOUND` page in `tools/build_public.py`, written as `404.html` into every public build: no words, one labelled arrow back to `/`, noindex, no script, not precached.
- `404.html` reserved in `tools/short_links.py`; `docs/not-found.md`; `tests/test_not_found_page.py`.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: add a live check that a nonsense path answers 404 after deploy.

## Status

Issue #675 done on a branch; pull request awaiting cross-vendor review.
