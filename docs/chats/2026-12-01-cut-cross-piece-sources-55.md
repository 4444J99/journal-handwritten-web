# Chat record: cloud worker on #55, cut-up lines drawn from other pieces

Date: 2026-12-01 (America/New_York)
Lane: vers.forms
Repo: 4444J99/journal-handwritten-web
Session: cloud worker (scheduled), https://claude.ai/code/session_015ajDskzLxMKn4wFy695Boi

## Produced

- **PR #364** (merged): the studio Cut tab can draw single lines in from another piece into a cut-up. Each drawn line records `{piece, line}` in the version's `src` list (`cutUpSources` in `studio/index.html`, `sources_for` in `tools/cut_up.py`). An erasure refuses drawn-in lines. A line from a non-Series pool is flagged in the tab, and the Release tab still refuses Mark posted. Struck lines now render struck through. Drawn and removed lines are recorded as `draw` and `remove` order steps, so the order record from #350 (#54) still replays. Tests were added in `tests/test_cut_up.py` and `tests/test_cut_up.mjs`.
- This record, plus an updated "As built" status in `docs/contracts/cut-workflow.md`.

## Author decisions

None. The #55 exchange records no author decision. Every item on it was a Claude suggestion, and one decision was left to the author.

## Plan / next steps (suggestions)

- Suggestion: render erasure on the scans themselves (mask the erased lines on the page image). Today an erasure shows as the method badge plus the fold-in panel. No erasure version exists in `site/data/j.json` yet, so there is nothing to render until one is promoted.
- Author: decide whether a corpus-only Markov generator is allowed under the no-AI-text rule (#55, still open).
- Note: on 2026-11-29 the author dropped the Reserve (#207). The withheld-pool warning still guards `archive`, `unsorted` and `unknown` sources.

## Status

Done for this run. #55 is labelled `worked` and stays open as the author's record.
