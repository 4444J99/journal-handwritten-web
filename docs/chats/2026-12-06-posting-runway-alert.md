# Posting runway alert (JHW #623)

Worker session. Issue #623 asked for a daily warning when fewer than five days of ready facsimile
posts remain.

## Produced

- Daily `queue-runway` workflow using a reviewed, freshness-checked committed Studio export pin and
  posting record, with its Pillow runtime dependency installed.
- One serialized issue lifecycle for LOW, recovered and cannot-assess states, with a public-safe body
  builder; cannot-assess updates an existing alert but does not create a low-runway issue.
- Command-path LOW and cannot-assess tests, OK formatter coverage and operator documentation.

## Author decisions

- The alert threshold is fewer than five days of ready posts.
- The alert issue is titled `Posting runway low` and closes when the runway recovers.

## Plan / next steps

- Suggestion: refresh the committed Studio export through the established reviewed export process
  whenever the queue inputs change.

## Status

Implemented and gated. No presentation or corpus content changed.
