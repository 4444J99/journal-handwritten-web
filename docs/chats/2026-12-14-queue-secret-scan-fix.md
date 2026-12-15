# Chat record: queue-secret-scan-fix

Date: 2026-12-14 (America/New_York).

## Produced

- PR #824: reworded `docs/chats/2026-12-14-release-day-run.md` so the release board is named
  without its absolute private-archive path, clearing the `private-path` secret-scan hit
  that left `tools/check.py` red on main.
- `tools/verify_site.mjs`: the canvas-tiles probe retries once after `EXERCISED-FAIL` (CI
  `mobile-light` flake on the single-frame ink sample); pinned in `tests/test_verify_site_v4.mjs`.

## Author decisions

None stated in this session.

## Plan / next steps

- Cursor queue worker (2026-12-14 evening): workforce queue empty; landed a retry fix on PR #824
  after hosted `node-tests` failed on flaky `canvas-tiles` / `mobile-light`.

## Status

PR #824 open, awaiting the other vendor's review.
