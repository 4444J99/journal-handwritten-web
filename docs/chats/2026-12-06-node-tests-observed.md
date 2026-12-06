# node-tests: show why stack-reading fails (JHW #583)

## Produced
- `tests/test_verify_site_v4.mjs` now puts the verifier's own `observed` text for every failed check into the assertion message, so a CI log shows why `stack-reading` fails and not only that it did. Before, the `reasons` assertion fired first and hid it.
- CI's `observed` text (job on 70c7556): on desktop-light the first wheel notch right after the stack opened moved the poem 0 px (needs >= 8), while the arrow key (162 px) and the later 60 wheel events worked. So the failure is the first wheel notch on a slow runner, not scrolling itself.
- `tools/verify_site.mjs` now waits for the camera to hold still for three samples before the first notch. This is a hypothesis from that evidence; it passes locally (2 of 2, 233 s) and CI decides.

- Second CI run (head 5f146d4, still red): the position after the far wheels equals the drag's (615 px from the first lines), so no wheel event moved the poem at all; the earlier "first notch" reading was wrong and the still-camera wait did not help. The verifier now moves the pointer over the canvas before wheeling, counts the wheel events the page receives, and a failed verdict carries `wheel diagnostics` (events seen, element under the pointer, body classes).
- Third CI run (head after the hover change): `stack-reading` passed on desktop-light, so the missing pointer position was the cause. `node-tests` then failed on a different cell: `mobile-light: 12 Log error(s)`. The verdict now names the first distinct Log errors (source, text, url), so the next run shows what they are.
- Fourth CI run: the 12 Log errors on mobile-light were Chrome's "Ignored attempt to cancel a touchmove event with cancelable=false". `site/index.html` now calls `preventDefault` in its canvas touchmove guard only when `e.cancelable`; the behaviour is otherwise the same. Manifest shard regenerated. A source-shape test pins the guard.

## Author decisions
None stated in this session.

## Plan / next steps
Suggestion: if `node-tests` is still red, read the new `observed` text; if the first notch still moves 0 px with a still camera, look at the wheel handler's early returns in `site/index.html` (side, `body.ui`, `stkTall()`). #583 stays open until `node-tests` is green on a pull request.

## Status
Fix attempt on evidence; `Refs #583`, closed only once `node-tests` is green on a pull request. The README row moved into the table (CodeRabbit finding).
