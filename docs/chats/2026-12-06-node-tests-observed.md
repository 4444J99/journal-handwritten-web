# node-tests: show why stack-reading fails (JHW #583)

## Produced
- `tests/test_verify_site_v4.mjs` now puts the verifier's own `observed` text for every failed check into the assertion message, so a CI log shows why `stack-reading` fails and not only that it did. Before, the `reasons` assertion fired first and hid it.
- CI's `observed` text (job on 70c7556): on desktop-light the first wheel notch right after the stack opened moved the poem 0 px (needs >= 8), while the arrow key (162 px) and the later 60 wheel events worked. So the failure is the first wheel notch on a slow runner, not scrolling itself.
- `tools/verify_site.mjs` now waits for the camera to hold still for three samples before the first notch. This is a hypothesis from that evidence; it passes locally (2 of 2, 233 s) and CI decides.

## Author decisions
None stated in this session.

## Plan / next steps
Suggestion: if `node-tests` is still red, read the new `observed` text; if the first notch still moves 0 px with a still camera, look at the wheel handler's early returns in `site/index.html` (side, `body.ui`, `stkTall()`). #583 stays open until `node-tests` is green on a pull request.

## Status
Fix attempt on evidence; `Refs #583`, closed only once `node-tests` is green on a pull request. The README row moved into the table (CodeRabbit finding).
