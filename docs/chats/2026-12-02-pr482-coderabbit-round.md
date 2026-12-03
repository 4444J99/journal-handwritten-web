# PR #482: CodeRabbit review round

Scheduled worker review rounds on pull request #482 (issues #471 and #486), answering the CodeRabbit and Codex findings.

## Produced

- `tools/asks.py`: a "needs the author's hand" clause keeps "hand" (`docs/asks.md` #203 row); "his hand" counts as waiting only as a label of its own (": his hand", "His hand."), so a finished item written "in his hand" no longer waits; a ledger heading that needs the author keeps its inline entries; `group` joins two groups only when every ask of one matches every ask of the other, so a shared near match cannot chain distinct asks. `docs/asks.md` regenerated.
- `tools/author_waiting.py`: a negation counts only when it governs the waiting marker (same clause); a negated item or table row under a waiting heading is no longer added by the heading fallback.
- `tools/facsimile_batch.py`: the overlap guard checks every package under the output root, not only the `--count` selection.
- `tools/perf_reader.mjs`: in-progress bytes use the encoded (wire) length only; `bytesTotal` counts partial transfers of failed and still-open requests, as `bytesToReadable` does.
- `tools/verify_site.mjs`: version-chip labels are checked against labels derived from `data/j.json` (date, else n/N), not from the page's own attributes; the unused `data-label` attribute is removed from `site/index.html`.
- `studio/publish-compiler.mjs` and `studio-cf/lib/publish-browser.js`: a selected page needs `img/p/<id>.jpg`; `i`, `m`, `p480`, `p800` stay optional.
- `studio/index.html`: a Waiting-view rebuild (refresh or filter press) puts keyboard focus back on the matching control.
- Regression tests in `tests/test_asks.py`, `tests/test_author_waiting.py`, `tests/test_facsimile_batch.py`, `tests/test_waiting_browser.mjs`, `studio-cf/tests/prerender-release.unit.test.mjs`.
- Follow-up for #486: ledger headings that need the author retain that context for the following list, not only inline entries; standalone scan thumbnails fall back from optional `img/m` files to the required `img/p` file. Regression coverage records both cases.

## Author decisions

- None stated in this session.

## Plan / next steps

- Suggestion: merge #482 once a cross-vendor review of the new head reports no unresolved findings.

## Status

Issue #486 follow-up fixes were not pushed to #482's branch. They went to a new pull request, #490, which carries all of #482 plus these fixes. The review findings on #490 are handled in `2026-12-02-fix-pr-490-review.md` (issue #491). The two-layer thumbnail fallback described above fetched both images; it was replaced there.
