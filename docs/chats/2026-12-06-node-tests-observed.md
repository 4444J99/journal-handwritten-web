# node-tests: show why stack-reading fails (JHW #583)

## Produced
- `tests/test_verify_site_v4.mjs` now puts the verifier's own `observed` text for every failed check into the assertion message, so a CI log shows why `stack-reading` fails and not only that it did. Before, the `reasons` assertion fired first and hid it.
- No verifier or site change: the cause is not yet known. The suite passes locally (2 of 2, 233 s) on main.

## Author decisions
None stated in this session.

## Plan / next steps
Suggestion: read the `observed` text from the next red `node-tests` job on this pull request, fix the cause it names, and add a test for it. #583 stays open until `node-tests` is green on a pull request.

## Status
Diagnostic step only; `Refs #583`, not `Closes`.
