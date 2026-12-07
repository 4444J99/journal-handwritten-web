# Chat record: reader-data-failure

Date: 2026-12-06 (America/New_York).

## Produced

- Hardened [site/index.html](../../site/index.html) and [site/reader-facsimile.mjs](../../site/reader-facsimile.mjs) against data, module, scan, and slow-network failures:
  - Kept `#err` visible with `role="alert"` and high-contrast retry icon/button across retries, added `booting` re-entrancy guard, idempotent resets in `prepData()` and `buildItems()`, and payload shape validation in `loadData()`.
  - Added `srcset` fallback and capture-phase `<img>` error handling so failed page, study, revision, and facsimile scans keep their paper frame (`.leaf.scan-err` / `.fx-scan-frame`) without broken-image icons, visual alt text, or added prose.
  - Wrapped `#v-fold-btn`'s dynamic `import('./reader-features.js')` in `try/catch`, guarded empty-list division in `scatter()`, and guarded missing current page in `renderStudy()` and `fillPageInfo()`.
- Added [tests/reader-data-failure.test.mjs](../../tests/reader-data-failure.test.mjs) exercising `data/j.json` 500, reader module 404 (core and optional modules), failing scan images across journal/study/facsimile views, and slow-network loading at desktop (`1280x900`) and phone (`390x844`) viewports in headless Chrome.
- Updated manifest shards in `manifest/` (`python3 tools/check.py --write`).

## Author decisions

None stated in this session.

## Plan / next steps

- Issue #677 implemented on branch `workforce/677-reader-data-failure`; pull request awaiting cross-vendor review.

## Status

Issue #677 done on a branch; pull request awaiting cross-vendor review.
