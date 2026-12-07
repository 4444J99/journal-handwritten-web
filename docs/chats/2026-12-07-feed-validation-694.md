# Chat record: feed-validation-694

Date: 2026-12-07 (America/New_York).

## Produced

- `tools/feed_validate.py`: validates a public build's `feed.xml` and `sitemap.xml` (XML and UTF-8, Atom required elements, absolute unique stable ids, RFC 3339 dates, feed `updated` = newest entry, links under the origin, sitemaps.org limits and `lastmod`, every `loc` resolves to a built page, no unreleased piece, ids identical across two builds).
- `tests/test_feed_validate.py`: each rule broken one at a time, plus a real run over the fixture release.
- `feed-validate` suite in `tools/ci_local.py` and a job in `.github/workflows/suites.yml`; "Validation" section in `docs/feeds.md`; `docs/check.md`; `docs/tools.md` regenerated.

## Author decisions

None stated in this session.

## Plan / next steps

- Issue #694, taken by a cloud worker; review by the other vendor before merge.

## Status

Ready for review.
