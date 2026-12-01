# Studio: the author's waiting list (JHW #396)

Cloud worker session for issue #396: one Studio screen of what waits on the author.

## Produced

- `tools/author_waiting.py`: reads the ledger comments on issues labelled `worked` (newest full
  ledger per issue plus later addenda) and `docs/asks.md` when it exists. It finds each item whose
  state waits on the author (tables, bullets, and lists under a "Needs the author's own hand"
  heading) and writes `studio/data/waiting.json`. Each item has the ask, what is needed in the
  ledger's words, and the places to act: the Verify tab, a Decisions card or section, a Release
  section, an options sheet that exists in the repository (a D-code inherits the sheet its ledger
  names), a command, and always the issue. `refresh` uses `gh`; `build --ledgers` works offline;
  `--check` compares. Deterministic output, and no done or status field.
- `studio/data/waiting.json`: baked from the 57 ledgers on main today. It holds 121 items in 52
  records, 18 of them with a Studio control.
- `studio/waiting-list.mjs` and the **Waiting** tab in `studio/index.html`. Items are grouped by
  record, with a filter row (All, In the Studio, Option sheets, Commands, Elsewhere). The verify
  control opens the next piece with lines left and shows the live count. The decision control
  scrolls to the card and outlines it (Decisions cards now carry `data-card`). The release control
  opens the named section. Sheets and issues open on GitHub, and commands copy. The tab writes
  nothing.
- Tests: `tests/test_author_waiting.py` (28, fixtures in `tests/fixtures/waiting/`),
  `tests/test_waiting_list.mjs` (7), `tests/test_waiting_browser.mjs` (7, Chromium; light/dark
  checked by hand at 390 px).
- `docs/waiting.md` (operator page); README file map entry.

## Author decisions

None stated in this session. The issue text (#396) set the requirement.

## Plan / next steps

- Suggestion: run `python3 tools/author_waiting.py refresh` and `python3 tools/check.py --write`
  after each round of ledgers, so the tab stays current.
- Suggestion: when `docs/asks.md` lands (#389), rebuild. Its rows under a "waits on the author"
  heading are picked up without a code change.

## Status

Done; see the pull request for the gate results.
