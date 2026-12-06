# Speed-budget profile removal (JHW #619)

Worker session. Issue #619: the measuring harness failed on unrelated pull requests with
`ENOTEMPTY: directory not empty, rmdir '/tmp/perf-reader-…/Default'` while removing its temporary
Chromium profile.

## Produced

- `tools/cdp_client.mjs`: `removeDirRobust(dir, { rm, log, maxRetries, retryDelay })`, a recursive,
  forced removal with `maxRetries: 5, retryDelay: 100`; it never throws and logs a failed removal.
- `tools/perf_reader.mjs` and `tools/speed_budget.mjs` use it for the profile directory and the
  temporary build directories. `withBrowser` already waits for the browser process to exit before the
  `finally` block runs the removal.
- `tests/test_cdp_client.mjs`: three tests (options passed and a failing removal reported without
  throwing, real removal including an already-missing directory, permanent failure logged).

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: if `ENOTEMPTY` still appears, the cause is a process outside the harness writing to /tmp.

## Status

Implemented. `node --test tests/test_cdp_client.mjs` passes. `tests/speed-budget.test.mjs` could not
pass in this sandbox because the font venv (`VERSFORMS_FONT_PYTHON`) is missing; the failure is in the
public build, before any profile removal.
