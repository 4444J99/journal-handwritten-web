# Changelog check inside the gate (JHW #552)

Cloud worker session. Issue #552 asked for a clean `changelog --check` and for the warning to become a failing check.

## Produced

- `CHANGELOG.md` regenerated with `tools/changelog.py --write`: the 45 reported problems were missing subjects
  (merges since the last regeneration; none of the subjects was unparseable). `--check` now exits 0.
- `tools/changelog.py --check --lag N`: the N newest merged subjects may be missing, because a merge adds its own
  subject after the changelog it merged.
- `tools/ci_local.py`: `changelog_status` replaces `changelog_warning`. A stale changelog (older than the newest 5
  merges) or an altered hand-written section fails the run; a refusal (exit 2, shallow clone) stays a warning note.
- `tests/test_changelog.py`: tests for `--lag` and for the failing and refusing outcomes of `changelog_status`.
- `tools/sync_generated.py` already runs `changelog.py --write` after a merge or rebase (issue #519); unchanged.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: the lag of 5 is a judgement call; lower it if main stays stale for several merges without anyone noticing.

## Status

Done on the issue branch; gate: `python3 tools/check.py`, unit tests, `ci_local.py --only py-tests`.
