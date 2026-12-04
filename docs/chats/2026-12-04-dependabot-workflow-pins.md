# Dependabot and workflow pins

## Produced

- Added weekly, grouped Dependabot updates for GitHub Actions and both Python requirement files.
- Pinned every workflow runner to Ubuntu 24.04.
- Added repository-wide workflow-policy tests, fixture regressions for every failure mode, and CI maintenance documentation.
- Followed review by reading action and runner values from parsed YAML (including quoted values
  and runner lists) and checking both Playwright CLI and npm-package versions.
- Followed the second review by checking reusable-workflow job references and resolving matrix
  runner values before applying the moving-runner rule.
- Followed the third review by checking the labels in the mapping form of `runs-on`.

## Author decisions

- None recorded in this session.

## Plan / next steps

- No follow-up is required for issue #524.

## Status

- Complete; review regressions cover quoted actions, reusable workflows, direct, matrix-selected
  and runner-group mapping moving runners, and npm-package Playwright drift. Gate results are
  recorded in the pull request.
