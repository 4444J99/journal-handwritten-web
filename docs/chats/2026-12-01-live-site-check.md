# Live check of the public site in a headless browser

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #413.

## Produced

- `tools/live_check.mjs`: `node tools/live_check.mjs --url URL [--json-out FILE]` loads the site in
  headless Chromium (`--chrome`, `$CHROME_BIN`, `/opt/pw-browsers/chromium`; `HTTPS_PROXY` when set),
  waits for the reader, and reports per released piece (from the site's own `data/j.json`) whether
  its lines render, compared by count and line id, never by text; plus HTTP errors, failed
  requests, console errors, exceptions, the `noindex` tag, the `X-Robots-Tag` header and the title
  (`versforms`). Exit 0 all present, 1 something missing, 2 unreachable (a proxy refusal is named as
  a network refusal). Engines whose line model is private are compared by total line-item count.
- `site/index.html`: read-only `window.__jc.lines()` hook (line id, piece id, has-box, has-text,
  drawable; never text) that the check reads.
- The check found the public build's 404 for a preloaded font that the build re-embeds; `main`
  had meanwhile fixed the same thing under #391, so this branch keeps that fix and adds none.
- `tests/live-check.test.mjs`: unit tests of the helpers (invented data) and an offline test that
  builds a fixture release with `tools/build_public.py`, serves it on 127.0.0.1 and checks a good
  copy (exit 0, no line text in output), a broken copy (exit 1) and a closed port (exit 2). Skipped
  with a reason only when no Chromium is present. Runs in `ci_local.py`'s `node-tests` suite.
- Docs: `docs/release-daily.md` "Checking the live site after a deploy"; `docs/noindex.md` "Checking it".
- One run against https://versforms.pages.dev on 2026-12-01: exit 0, title `versforms`, noindex
  meta and `X-Robots-Tag: noindex` present, `p001` 22 of 22 lines (count only: the live engine keeps
  its line model private).

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions: run the live check after each deploy of the public repository;
once the public site carries the current engine, the check compares by line id instead of count.

## Status

Issue #413 closed by this record's pull request. Nothing posted or published.
