# Chat record: fix-flaky-reader-theme-tap

Date: 2026-12-10 (America/New_York).

## Produced

- Workforce issue #792: the theme-frame sampler in `tools/site_v4_render_probes.mjs` now counts its sampling budget from the first frame that shows the switch, and the reader verifier waits on the sampler's done flag; `tests/reader-cite.test.mjs` retries an unanswered `Page.navigate`.

## Author decisions

None stated in this session.

## Plan / next steps

- No next step recorded.

## Status

Done; pull request open for cross-vendor review.
