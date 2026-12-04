# Scheduled external-link check (JHW #523)

Worker session. Issue #523 asked for a cached, polite check of documentation source links and a
weekly issue-reporting workflow.

## Produced

- `tools/external_links.py`: collects HTTPS URLs from the README and documentation, applies the
  reasoned allowlist, checks with HEAD and GET fallback, rate limits by host, caches for 24 hours,
  and reports failures grouped by citing file.
- `.github/workflows/external-links.yml`: weekly and manual checks that create or update one issue
  labelled `links` with failed URLs or a checker error when no report is available.
- Loopback-only tests for success, HTTP failure, timeout, permanent redirect, allowlisting, HEAD
  fallback and caching; workflow assertions and test-infrastructure documentation.
- Review follow-up: balanced-parenthesis URL collection, per-request host throttling, recoverable
  protocol errors, serialized workflow runs, and cache saving before a failed result is returned.
- Second review follow-up (#540): any `OSError` (TLS EOF included) is a per-URL network failure,
  the documented bad-input exit code is 2, and the issue text names where a moved source now lives.

## Author decisions

None stated in this session.

## Plan / next steps

- None.

## Status

Implemented and verified with the repository gates.
