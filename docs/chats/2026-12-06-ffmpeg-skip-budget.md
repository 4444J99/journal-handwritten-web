# CI ffmpeg coverage and skipped-test budget

## Produced

- Installed ffmpeg in every hosted Python-test shard so the media fixtures execute there.
- Added a committed skipped-test ceiling, exact-reason exceptions, complete skip reporting, fixture
  tests, local-gate enforcement, and a global post-shard CI check.
- Documented deliberate budget increases and decreases.

## Author decisions

- None stated in this session.

## Plan / next steps

- Agent-recorded requirement from workforce issue #647 (not an author decision): ffmpeg-backed tests run in CI and chargeable skips fail when they exceed the budget ceiling.
- The budget is 54, the count of chargeable skips in the six CI shards of the first head (mostly tests that need `scipy` or `pronouncing`, which CI does not install). Installing them would lower it; that is a suggestion, not done here.
- No plan change. Review the reasons printed by the budget job whenever a platform dependency changes.

## Status

- Complete. The focused fixtures and workflow checks pass. Local ffmpeg installation was attempted,
  but this container's package transaction failed; CI installs it on Ubuntu before every Python shard.
