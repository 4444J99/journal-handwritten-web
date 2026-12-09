# Chat record: launch-status-page

Date: 2026-12-09 (America/New_York).

Worker session for issue #758 (launch status page).

## Produced

- `tools/launch_status.py`: writes `docs/launch-status.md` from repository evidence only (posting record and gap threshold, `docs/decisions.md` "Left open", profile and press state, the asks count) plus optional recorded results (`record runway|audit|live|gate`, kept in `docs/launch-status/evidence/` with their day) for checks that need the Studio export or the network. `--check` regenerates for the page's own "As of" day and fails on a difference.
- `docs/launch-status.md`: the generated page, with the owner-only items and the command or Studio place for each; the tool never marks one done.
- Gate wiring: `launch-status` check in `tools/check.py`, a step in `tools/sync_generated.py`, `tests/test_launch_status.py` (every input state), weight in `tools/py-test-weights.json`.
- `docs/launch-ledger-2026-11-10.md` now points to the generated page; `docs/release-daily.md` names the regeneration after a run that changes `posted.json`.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: after the next posting run, record a `runway`, `audit` and `live` result with `launch_status.py record` so the page shows them.

## Status

Implemented and gated; pull request awaiting cross-vendor review.
