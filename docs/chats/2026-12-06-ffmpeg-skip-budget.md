# CI ffmpeg coverage and skipped-test budget

## Produced

- Installed ffmpeg in every hosted Python-test shard so the media fixtures execute there.
- Added a committed skipped-test ceiling, exact-reason exceptions, complete skip reporting, fixture
  tests, local-gate enforcement, and a global post-shard CI check.
- Documented deliberate budget increases and decreases.

## Author decisions

- The issue requires ffmpeg-backed tests to run in CI and requires growth in unexplained skips to fail.

## Plan / next steps

- No plan change. Review the reasons printed by the budget job whenever a platform dependency changes.

## Status

- Complete. The focused fixtures and workflow checks pass. Local ffmpeg installation was attempted,
  but this container's package transaction failed; CI installs it on Ubuntu before every Python shard.
