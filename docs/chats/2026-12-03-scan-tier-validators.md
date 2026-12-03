# Scan size tiers in the publish validators (JHW #491)

Cloud worker session. Issue #491 asked for the review findings on pull request #490 to be fixed. #490
had merged before the worker ran; its seven CodeRabbit findings had all been fixed in its head commit
`2bc33e3` and answered on the PR. Of the two Codex findings on that head commit, the optional `img/i`
tier was already reverted on `main` (`studio/publish-compiler.mjs` requires `p`, `i`, `m` again,
#482 / `f1a6bdf`). One was still open on `main` and is fixed here.

The same run also closed issues #239, #370, #478, #479, #489 and #492, whose pull requests had all landed or
been closed with a reason.

## Produced

- `studio-cf/prerender_release.mjs`: the output allow-list (`SAFE_PATH`) accepts `img/p480/` and
  `img/p800/`, the same set `studio-cf/lib/public-reader.js` already serves. Before this, a release
  whose pages had a 480 or 800 px tier stopped with `unsafe_path`.
- `studio-cf/lib/publish-api.js`: the non-browser `materialize` source-path check accepts the same two
  tiers; before this it stopped with `invalid_asset_path`.
- Tests: `studio-cf/tests/prerender-release.unit.test.mjs` (both tiers render; an unknown
  `img/p999/` is still refused) and `studio-cf/tests/publish-storage.unit.test.mjs` (both tiers reach
  the draft). Both fail without the fix.

## Author decisions

None stated in this session.

## Plan / next steps

- None. Issue #492 (pull request #477, already merged) was closed in the same run.

## Status

Fix and tests in the pull request for #491.
