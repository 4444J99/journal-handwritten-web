# ci_local.py passes in a clean container

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #240.

## Produced

Causes found on `main` in a clean cloud container (after `python3 tools/bootstrap_env.py`):

- py-tests, 7 failures/errors: all from the font interpreter. `VERSFORMS_FONT_PYTHON` was unset and
  the default (the author's font venv on the archive volume) does not exist there.
  - `tools/ci_local.py` now sets `VERSFORMS_FONT_PYTHON` to the gate's own interpreter when the
    variable is unset, the default is absent and that interpreter imports fontTools and brotli
    (both in `requirements.txt`). The receipt prints a `note:` line saying so. The publishing tools'
    own lookup (`tools/build_public.py`) is unchanged.
  - The seven tests that need a font interpreter now skip with the reason when none is usable
    (`test_public_metadata`, `test_publish_privacy_policy`, `test_studio_publish`, one
    `test_post_poem` test that called `post_poem.main` directly and so missed the existing
    refused-for-want-of-venv skip).
- With a font interpreter available about a hundred previously skipped font tests run; one of
  them, `test_an_unreadable_release_document_is_a_clean_stop`, relies on mode 0 making a file
  unreadable, which does not hold for root (the container user). It now checks that the read
  really fails and otherwise skips with that reason.
- node-tests, 1 failure: `test_cdp_client.mjs` "connect gives up ... closes the socket". Under
  Node 22.23 the built-in WebSocket opens a second, idle pooled connection after an abort and
  closes it at undici's 4 s keep-alive limit; the test waited 3 s. The wait now covers that limit;
  the assertion (every accepted connection closed) is unchanged.
- studio-cf-node, 8 failures and 27 cancelled: wrangler was hard-wired to `/opt/homebrew/bin/wrangler`
  and scratch to the archive volume. `studio-cf/tests/helpers/wrangler.mjs` (and
  `measure_release_cpu.mjs`) now resolve wrangler as `import_export.py` already did
  (`WRANGLER_BIN`, then Homebrew, then `PATH`); tests that start `wrangler pages dev` skip with the
  reason and the install command when it is absent. Scratch uses `STUDIO_CF_SCRATCH`, else the
  archive volume only when it is mounted, else the system temporary directory (same rule in the
  new `studio-cf/tests/_scratch.py` for the Python tests). With wrangler installed
  (`npm install -g wrangler`) all 189 pass.
- After rebasing onto `main`, the newly merged reader browser tests failed intermittently (about 1 run
  in 8) with `ENOTEMPTY` while deleting the Chrome profile: Chrome helper processes can still be
  writing just after the browser exits. `reader-coords-dialog`, `reader-deeplink` and
  `reader-permalink` now delete the profile with `fs.rm` retries (`maxRetries: 10`); 15 consecutive
  clean runs afterwards.
- `test_release_packet` (also skipped before for want of a font interpreter) expected 10 preview
  files; #227 deliberately added `translations-layer.mjs` to the public build, so the count is now
  11 and the test names that file.
- `ci_local.py` runs unittest with `-v` and node with the TAP reporter, and lists every skipped test
  grouped by its reason after the receipt (`skip_reasons` in the JSON receipt).
  `tools/bootstrap_env.py` notes on stderr when node or wrangler is missing.
- README "Running the local gate" documents the wrangler step and the clean-container behaviour.
- Tests: `tests/test_ci_local.py` checks the skip-reason listing and the font-interpreter fallback.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: a cloud environment setup script could run `python3 tools/bootstrap_env.py` and
  `npm install -g wrangler` so each worker starts ready.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` result in the pull request for #240.
