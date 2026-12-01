# Thesis committee: prompts filed, seats, operator-profile schema

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #203.

## Produced

- `docs/committee/`:
  - `prompts/universal.md` and eleven `prompts/<slug>.md`, filed verbatim from #203 by
    `tools/committee.py extract`. Each was checked to be an exact substring of the issue text.
  - `seats.json`: the eleven seats in the order he named them, with the Quick-Fill presets and the suggested
    research wave.
  - `README.md`: the craft-peer and critic split in his words, how to run and save a dossier, the four revision
    passes he accepted, and what is waiting.
- `schemas/operator-profile.v1.schema.json`: the Section 7 stub as a schema. `role` is always `craft_peer`, and
  placeholders are refused.
- `tools/committee.py`:
  - `check` is wired into `tools/check.py`.
  - `status`, `fill <slug>` (the universal prompt with a seat's presets) and `profile <slug>` (dossier stub to
    JSON).
  - A reader for the YAML subset the stubs use, which reports errors rather than guessing.
- `tests/test_committee.py`: 24 tests.

## Author decisions

None stated in this session. The work follows his statements in #203: the eleven poets as his thesis committee
and peers, separate from the critics; individual research per poet; one universal prompt, then one per author;
yes to the Turn 1 suggestions.

## Plan / next steps

- Waiting on the author: which seat opens as Dossier #1 (Frost, Dante or Dickinson were offered).
- Waiting on the author: running the dossiers. Each is a deep-research session; save the output as
  `docs/committee/dossiers/<slug>.md` and run `python3 tools/committee.py profile <slug>`.
- Waiting on the author: which committee forms go to which `S` slots.
- Suggestion: the LingFrame benchmark of public-domain texts belongs in the LingFrame repository.

## Status

Merged as one pull request. No dossier has been run.
