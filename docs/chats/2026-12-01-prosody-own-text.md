# Prosody: own text only (JHW #253)

Cloud worker session for issue #253, row "Text counts": count the author's own text only.

## Produced

- `tools/prosody.py` (schema `prosody/2`): every line is measured on its own text: the reader's
  marks stripped (`[[struck: ..]]` and `[[ins: ..]]` keep their words, `[[? guess]]` keeps the
  guess, `[[?]]` dropped) and copied passages (`[[quoted passage: ..]]`) left out. Lines with no own
  words keep their id with `own: false` and zero counts and are left out of every page-level value;
  a stanza is a block with an own line. New `own_text()` and `quoted_sources()` (the citation of a
  copied passage up to its first semicolon, never the copied words).
- `source/prosody/*.json` rewritten with `tools/prosody.py write`: 90 pages change their counts,
  186 lines are not own, 8 pages hold no own text. `diary1` is unchanged (6 stanzas, 22 lines,
  90 words, 103 syllables).
- `audio_build/` regenerated with `tools/poem_audio.py`: `diary1` measurements and option scores
  (only the input hashes change); `diary62a` measurements and option 5 (its counts change, so its
  score, MIDI and WAV do). The edition cards and search index are rebuilt.
- `audio_build/pronunciation/summary.json` rewritten with `tools/pronunciation.py write` (it reads
  the same own text through `prosody.page_lines`).
- `tests/test_tag_set.py`: the meter check covers the metres the vocabulary maps (one page now
  measures as regular monometer, which `release/facsimile/tags.json` does not map).
- `tools/card_fields.py`: provenance names `prosody/2` and the own-text rule.
- Tests: `tests/test_prosody.py` class `OwnText` (mark stripping, agreement with the reader's
  search text, source names, own flags and page-level counts, committed files exclude copied
  passages).
- Docs: `docs/prosody.md` ("Own text only"), `docs/facsimile.md`.

## Author decisions

From #253 (2026-12-01): text counts are of his own text: copied passages excluded; `[[struck]]`,
`[[ins]]` and `[[quoted]]` marks stripped before counting.

## Plan / next steps

- Suggestion: the caption's `quoted` line can read `quoted_sources()` (next pull request, the
  facsimile post format).

## Status

`python3 tools/check.py` OK. No line confirmed or corrected; no poem text written to any file.
