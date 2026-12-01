# Permanent identifiers and the redirect map

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #224.

## Produced

- `tools/permanent_ids.py`: builds and verifies the identifier registry
  (`site/data/ids.json`, 405 identifiers: 123 pages, 126 pieces, 156 versions) and the redirect
  map (`site/data/redirects.json`, 932 addresses) from their previous committed versions plus
  the reader data. Identifiers are never reused, renumbered or removed; a vanished object is
  refused until its entry is forwarded by hand.
- Scheme `vf-1` in `docs/contracts/permanent-ids.md`: pages `vf-NNNN` (the numbers the cards
  already used, now frozen), pieces `vf-<piece>`, versions `vf-<piece>.<n>`; a card carries its
  page's identifier.
- Resolver `site/id/index.html` + `site/id/resolve.mjs` (`/id/<ID>`, `/id/?<ID>`, `/id/#<ID>`);
  no visible text. The reader (`site/index.html`) loads the redirect map fail-soft and forwards a
  listed hash before reading it.
- `tools/facsimile_post.py`: the card's `object.id` now comes from the registry instead of the
  page's position; output for every current page is unchanged.
- Tests: `tests/test_permanent_ids.py` (including append-only checks against every earlier
  committed version of both files) and `tests/permanent-ids.test.mjs`.

## Author decisions

- "URLs can change and that must be solved." (#207, restated in #224.) No other decision stated
  in this session.

## Plan / next steps

- Suggestion: ship a copy of the registry filtered to published pieces with the public reader,
  so `/id/<ID>` resolves on the public host too. That changes the publication file list and is
  left for review.
- Suggestion: where `site/` is served directly, rewrite `/id/*` to `/id/index.html` so the path
  form works; the query and fragment forms work without it.

## Status

- See the pull request for #224 for the checks run.
