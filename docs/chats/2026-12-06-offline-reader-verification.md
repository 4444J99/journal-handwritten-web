# Offline reader verification

## Produced

- A Playwright Chromium verifier for a service-worker-controlled offline reload at desktop and 390 px phone sizes.
- An atomic reader-shell precache, cache-version activation coverage, and a mutation test for a missing `index.html`.
- Browser-job and check documentation wiring for issue #645.

## Author decisions

- The issue requires the real reader to reload offline at desktop and 390 px phone sizes.
- A cache-version change must remove the old cache, and omitting `index.html` must fail verification.

## Plan / next steps

- None.

## Status

- Complete; implementation and automated coverage are ready for review.
