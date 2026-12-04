# Dependabot and workflow pins

## Produced

- Added weekly, grouped Dependabot updates for GitHub Actions and both Python requirement files.
- Pinned every workflow runner to Ubuntu 24.04.
- Added repository-wide workflow-policy tests, fixture regressions for every failure mode, and CI maintenance documentation.
- Followed review by reading action and runner values from parsed YAML (including quoted values
  and runner lists) and checking both Playwright CLI and npm-package versions.

## Author decisions

- None recorded in this session.

## Plan / next steps

- No follow-up is required for issue #524.

## Status

- Complete; review regressions cover quoted actions, quoted/list moving runners and npm-package
  Playwright drift. The focused tests and `tools/check.py` pass. The full local gate's Python
  suite reached its 900-second limit in an existing facsimile test, and Node 24.15.0 hit a runtime
  assertion in seven existing reader tests.
