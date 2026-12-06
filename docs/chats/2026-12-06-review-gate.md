# Pull request review gate

## Produced
- Added a REST-only pull request review gate that reports a merge or hold verdict from saved JSON or data fetched by pull request number.
- Added fixture-backed tests for current-head, vendor, unresolved-finding, work-in-progress, stale, missing, and quoted-marker behavior.
- Regenerated the tools index.

## Author decisions
- A review counts only under the merge rules stated in issue #587.
- Draft, do-not-merge, diagnostic, and work-in-progress pull requests remain held.

## Plan / next steps
- None.

## Status
- Complete; the focused tests and check pass. The full local CI run reached pre-existing timeout and reader-test failures.
