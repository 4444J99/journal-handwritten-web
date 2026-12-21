# External link check: Poetry Northwest timeout (#847)

Date: 2026-12-21 (America/New_York).

## Produced

- The weekly external-link check (issue #847) timed out on one Poetry Northwest page cited in `docs/t10-policy-followups.md`, in the scheduled run 50790217842 and again in the dispatched run 50800300164.
- The same page answered HTTP 200 three times from a non-runner network on 2026-12-21.
- Added that exact URL to `docs/external-links-ignore.json` as `bot_walled`.

## Author decisions

None stated in this session.

## Plan / next steps

- Recheck the page by hand when the submissions table is next revised, since the automated check now skips it.

## Status

Awaiting cross-vendor review.
