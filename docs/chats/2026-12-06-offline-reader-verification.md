# Offline reader verification

## Produced

- A Playwright Chromium verifier for a service-worker-controlled offline reload at desktop and 390 px phone sizes. It opens the journal side offline, waits for its pages, and fails on any same-origin request that fails offline (page scans excepted).
- A two-tier precache in `site/sw.js`: `index.html` and `data/j.json` install atomically; the reader modules, data files, atlases and font install best-effort, so the public build (which omits some of them) still installs the worker. Shell and data are refreshed on every good fetch, and the site root falls back to the stored `index.html`.
- Cache-version activation coverage, install/refresh/root-fallback unit tests, and two browser mutation tests (no `index.html`, no reader module).
- The web-app regression test now checks that the font remains in the best-effort precache and that every optional cache add catches a missing public-build asset.
- Browser-job and check documentation wiring for issue #645.
- The browser verifier installs the worker from an asset-free probe page before its offline root navigation, preventing the initial reader load from runtime-caching a module that the precache omitted.

## Author decisions

- None recorded; this work came from a workforce issue. The author has stated no decisions about it.

## Plan / next steps

- None.

## Status

- Review findings from rounds 1 through 4 on #655 fixed on the branch; the verifier's missing-module mutation now depends only on the install-time precache, without a `clients.claim()` race.
