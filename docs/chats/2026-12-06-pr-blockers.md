# Scheduled open pull request blocker report

## Produced

- Issue #591: a REST-only deterministic report of every open pull request's operational blockers.
- A daily/manual workflow that updates one marked comment on the existing pinned issue.
- Saved-API fixture tests and operator documentation.

## Author decisions

None in this session.

## Plan / next steps

- Suggestion: the operator creates and pins one issue titled "Open pull request blockers" before the first run; until then the workflow only warns.

## Status

Complete; local gates pass.
