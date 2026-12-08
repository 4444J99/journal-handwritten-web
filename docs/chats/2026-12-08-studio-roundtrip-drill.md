# Chat record: studio-roundtrip-drill

Date: 2026-12-08 (America/New_York).

## Produced

- `tools/studio_roundtrip_drill.py` — offline Access + D1 backup/restore drill (#737).
- `tools/studio_roundtrip_auth_probe.mjs` — local JWKS probe of `studio-cf` auth and `_middleware.js`.
- `tests/test_studio_roundtrip_drill.py` — pass path and failure detection for auth/restore parity.
- Wired `docs/tools.md` and `tools/py-test-weights.json`.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: after the PR merges, mark WANTED “Keep the review Studio private…” with the drill command as the offline proof (live Access round-trip still needs an authorized save on the hosted Studio).

## Status

PR opened for #737; awaiting cross-vendor review (not merged by this worker).
