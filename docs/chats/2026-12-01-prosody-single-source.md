# Prosody: one source for the card and the audio tools

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run, issue #256.

## Produced

- `tools/prosody.py`: measures every transcribed page from its transcription (the author's
  correction where a review holds one, else the machine reading) and writes
  `source/prosody/<page>.json`: counts, lines per stanza, syllables per line by stanza (CMU
  pronouncing dictionary, vowel groups for a word it lacks), stress per syllable with a dictionary
  share and a confidence, a metre guess from syllable counts, rhyme and end-repeat letters, and
  caesura candidates. Numbers, line ids, punctuation marks and letters only; no line text.
  `write`, `check`, `show`.
- `source/prosody/`: 123 files, one per transcribed page.
- The card (`tools/facsimile_post.py`), its record (`tools/card_fields.py`), `tools/poem_audio.py`
  and `tools/media_options.py` read the file and no longer count syllables, words or characters.
  The card's `syllables.basis` now reads `CMU, else vowel groups` (it was vowel groups, computed
  by the card tool); its figures for diary1 now equal #207.
- `tools/check.py` runs the prosody check (missing, malformed or stale files).
- `audio_build/measurements/diary1.json` and `audio_build/options/diary1/*` regenerated: the
  measurement now names the prosody file among its inputs; MIDI and WAV bytes are unchanged.
- `site/edition/p001.html` (and its manifest shard) rebuilt: its card now reads the prosody file.
- `tests/test_prosody.py`; `tests/test_card_fields.py` and `tests/test_poem_audio.py` updated.
- `docs/prosody.md`; `docs/facsimile.md`, `docs/audio/poem-audio.md`, `docs/media-options.md` updated.

## Author decisions

None stated in this session. The work follows #207 (the card as textual data that drives audio and
visuals; meter, verse, prosody wanted) and issue #256.

## Plan / next steps

- Suggestion: after any line correction, run `python3 tools/prosody.py write PAGE` and commit the file.
- Suggestion: the card's `meter` and `prosody` fields stay `null` on the displayed card; whether the
  file's measurements appear there is the author's decision.

## Status

- diary1: 6 stanzas, 22 lines, 90 words, 357 characters, 103 syllables,
  `[2,5,3][2,2,6,1][7,6,6,1][2,7,6,6][7,7,7][4,7,2,7]`, as recorded in #207.
- Gate results are in the pull request.
