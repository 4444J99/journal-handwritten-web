# Lineage and precedents reference (#202)

Cloud worker session for issue #202 (chat of 2026-11-28 on *Leaves of Grass*, *Ulysses*,
*Finnegans Wake* and wider precedents).

## Produced

- `docs/lineage-and-precedents.md`: each precedent the chat named, the feature the chat said the
  project shares with it (as the chat stated it), and whether the repository has a mechanism for it
  (built, partial or missing, with paths). Technical reference only: no reading of the poems and no
  new literary claim.
- `tests/test_lineage_doc.py`: every repository path named on that page exists; every table row has
  a state; rows marked missing name no mechanism, and the rest name a path.
- The status of `docs/chats/2026-11-28-literary-lineage-and-precedents.md` updated.

## Author decisions

None stated in this session. His asks in #202 were: tell him how the work follows the three
("you tell me how"), see what else exists like it, and post the chat as an issue preserving all data.
The first two were answered in the chat, and the issue preserves it. This page gives the second a home in
the repository.

## Plan / next steps

- Waiting on the author: which cluster, if any, to pursue; a layer-label vocabulary for revisions,
  if wanted; whether a daily ledger is wanted.
- Suggestion (from the plan comment on #202, not decided): a transclusion primitive and a view of
  several translations side by side; both are recorded as missing on the page.

## Status

`python3 tools/check.py` OK; `tools/ci_local.py` result in the pull request. Documentation and a
test only; no poem text.
