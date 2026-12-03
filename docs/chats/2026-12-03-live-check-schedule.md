# Scheduled live check (JHW #496)

## Produced

- A daily and manually dispatched GitHub Actions workflow that installs Chromium, checks the public
  reader, retries an unreachable result once after ten minutes, uploads its JSON report, and opens
  or comments on one failure issue.
- Operator documentation for the public URL variable, default URL, exit statuses, retry, report,
  permissions and issue behavior.
- A structural workflow test covering triggers, least-privilege permissions, required steps and
  the absence of secret output.

## Author decisions

- None stated in this chat.

## Plan / next steps

- Implement the scheduled check, retry and issue behavior specified by issue #496.

## Status

Complete in the pull request for issue #496. Review follow-up added exact structural coverage for
both issue paths, failure statuses, permissions, serialization, checker errors and safe title findings.
