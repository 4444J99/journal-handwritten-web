# Pronunciation pipeline for the voice audio

Date: 2026-12-01 (America/New_York). A scheduled cloud worker run for issue #35 (six-phase audio plan).

## Produced

- `tools/pronunciation.py`: CMU lookup of every transcribed word; states dictionary, compound, author, silent, variants, unknown, respelled, illegible, unsupported; `write`/`check` for the text-free `audio_build/pronunciation/summary.json` (counts, forward and reversed diphone inventories); `queue` and `lexicon` write local files to new paths; `author` records the author's own pronunciation with its source.
- `audio_build/pronunciation/author.json`: one entry, "Minotaur" respelled MIN-uh-tor (#207).
- `tools/check.py` runs the pronunciation check.
- Docs: `docs/audio/pronunciation.md`; pointers in `docs/audio/README.md`, `docs/audio/issue-disposition.md`, both plan files.
- Tests: `tests/test_pronunciation.py`.

## Author decisions

None stated in this session. Applied from earlier records: voice and ambience only from his own recorded voice (#22, #34); "Minotaur", the first pronunciation (MIN-uh-tor) (#207).

## Plan / next steps

- Author: record the pilot (Phase 0), then choose the palette by ear; the silent-switch, phoneme-privacy and struck/illegible decisions (D09, D11–D14).
- Author: resolve the queued pronunciations (D03, D07, D13) and give phones for "Minotaur".
- Suggestion (Claude): after the pilot, check the recorded diphones against `summary.json` to plan the full session.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` results are in the pull request.
