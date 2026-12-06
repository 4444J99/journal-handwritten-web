# Scheduled open pull request blocker report

## Produced

- Issue #591: a REST-only deterministic report of every open pull request's operational blockers.
- A daily/manual workflow that updates one marked comment on the existing pinned issue.
- Saved-API fixture tests and operator documentation.

## Author decisions

- The report covers draft/WIP flags, merge state, failing checks, review gate and head age.
- It is maintained as one issue comment and does not create another issue on each run.

## Plan / next steps

- No further work is planned.

## Status

Complete; local gates pass.
