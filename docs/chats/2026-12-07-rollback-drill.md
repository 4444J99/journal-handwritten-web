# Chat record: rollback-drill

Date: 2026-12-07 (America/New_York).

## Produced

- Issue #696: added `tools/rollback_drill.py` to check out `v*` release tags into temporary detached git worktrees, run each tag's `tools/build_public.py`, check non-empty output when pieces are declared, run each tag's `tools/public_guard.py --base HEAD`, report file counts and SHA-256 digests, and remove every temporary worktree even on failure.
- Added `docs/rollback.md` documenting the automated drill, manual tag rebuild and comparison steps, pre-launch baseline tags (`v2026.10.27`, `v2026.11.05`), and author-only live deployment steps.
- Added `tests/test_rollback_drill.py` covering two-tag fixtures (failing build + clean passing build), worktree cleanup, `--last` / usage errors, empty build output, empty release list, `public_guard.py` failure, missing build/guard tools, and non-git root handling.
- Regenerated `docs/tools.md` (`python3 tools/tools_index.py --write`) and added `test_rollback_drill` to `tools/py-test-weights.json`.

## Author decisions

None stated in this session.

## Plan / next steps

- Await cross-vendor review and merge on the pull request for #696.

## Status

Issue #696 done on a branch; pull request awaiting cross-vendor review.
