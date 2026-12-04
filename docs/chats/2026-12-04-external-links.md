# Scheduled external-link check (JHW #523)

Worker session. Issue #523 asked for a cached, polite check of documentation source links and a
weekly issue-reporting workflow.

## Produced

- `tools/external_links.py`: collects HTTPS URLs from the README and documentation, applies the
  reasoned allowlist, checks with HEAD and GET fallback, rate limits by host, caches for 24 hours,
  and reports failures grouped by citing file.
- `.github/workflows/external-links.yml`: weekly and manual checks that create or update one issue
  labelled `links` with only failed URLs.
- Loopback-only tests for success, HTTP failure, timeout, permanent redirect, allowlisting, HEAD
  fallback and caching; workflow assertions and test-infrastructure documentation.

## Author decisions

None stated in this session.

## Plan / next steps

- None.

## Status

Implemented and verified with the repository gates.
