# Dependabot and workflow pins

## Produced

- Added weekly, grouped Dependabot updates for GitHub Actions and both Python requirement files.
- Pinned every workflow runner to Ubuntu 24.04.
- Added repository-wide workflow-policy tests, fixture regressions for every failure mode, and CI maintenance documentation.

## Author decisions

- None recorded in this session.

## Plan / next steps

- No follow-up is required for issue #524.

## Status

- Complete; the focused tests and `tools/check.py` pass. The full Python gate reached its
  900-second environment limit in an existing facsimile test.
