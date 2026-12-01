# Prosody measurements (`source/prosody/`)

One JSON file per transcribed page, `source/prosody/<page>.json`, written by `tools/prosody.py`
(journal-handwritten-web #256). It is the single source of the page's prosody: the catalogue card
and its record (`tools/facsimile_post.py`, `tools/card_fields.py`), the audio measurements
(`tools/poem_audio.py`) and the media options (`tools/media_options.py`) read it and count
nothing themselves. A reader refuses a missing or stale file.

```
python3 tools/prosody.py write [PAGE ...]   # every transcribed page by default; needs `pronouncing`
python3 tools/prosody.py check              # every transcribed page has a current, well-formed file
python3 tools/prosody.py show diary1
```

Only measurements, never interpretation. No text of a line is written: the files carry numbers,
line ids, punctuation marks and rhyme letters. `tests/test_prosody.py` holds every file to that.

## Own text only (#253)

The author decided (2026-12-01, #253) that the counts are of his own text. Before anything is
measured each line is reduced to its own text, with the same rules as the reader's search text:

- `[[struck: ..]]` and `[[ins: ..]]` keep their words, the marks are dropped;
- `[[? guess]]` keeps the guess; `[[?]]` and an illegible struck or inserted passage count as nothing;
- a copied passage, `[[quoted passage: ..]]`, is left out.

A line with no own words left (a copied passage, a line of marks only) stays in the file with
`own: false`, no stanza and zero counts, and is left out of every page-level value. A stanza is a
block holding at least one own line, renumbered from 0. Schema `prosody/2`.

## When to rewrite

The text measured is the author's correction where a review holds one, else the machine reading
(`source/canonical.json`). A file is current when its `text_sha256` and its line ids and stanzas
match the page. After a correction changes a line, run `python3 tools/prosody.py write PAGE` (or
with no page, every page) and commit the files; `check` and `tests/test_prosody.py` fail until then.
A confirmation that keeps the text changes nothing, so line status is not stored.

`write` needs the CMU pronouncing dictionary (`pronouncing`, in `requirements.txt`). `check` works
without it (structure and currency); with it, `check` also re-measures every page and compares bytes.

## Fields

| Field | Definition |
|---|---|
| `counts` | stanzas, lines, words, characters, syllables for the page |
| `lines_per_stanza` | `value`: lines in each stanza; `kind`: `uniform <name>` or `mixed` |
| `syllables_by_stanza` | syllables of each line, grouped by stanza |
| `stress` | page shares: `dictionary_share`, `confidence` (syllable-weighted, as per line below) |
| `rhyme` | `rhymed_lines`, `repeated_end_lines`, `end_words_not_in_dictionary` |
| `metre` | from syllables per line only: `mode`, `share` of lines within one syllable of it, `mean`, `spread`, `lines`; `guess` `regular` (share ≥ 0.75, 4+ lines), `irregular` (share < 0.5, 4+ lines) or `undetermined`; `confidence` share, 1 − share or 0; `length` names the binary-foot line length of the mode (regular only) |
| `lines[].id`, `stanza` | line id in `source/canonical.json`; stanza = block holding an own line, 0-based, page order; `null` for a line that is not own |
| `lines[].own` | `true` when the line's own text holds a word; `false` lines have zero counts and are left out of the page-level values |
| `lines[].words`, `characters` | whitespace tokens of the own text; characters excluding whitespace |
| `lines[].syllables` | CMU pronouncing dictionary, first pronunciation; vowel groups (a e i o u y) for a word it lacks |
| `lines[].stress` | one value per syllable from that pronunciation: 1 primary, 2 secondary, 0 none, `null` where the word is not in the dictionary |
| `lines[].dictionary_share` | share of the line's syllables whose stress came from the dictionary |
| `lines[].confidence` | share of the line's syllables in a word of two or more syllables whose every dictionary pronunciation gives the same stress pattern; one-syllable words count as unsure, because a dictionary cannot say whether they take stress in a line |
| `lines[].caesura` | candidates: `{after_word, after_syllable, mark}` for a punctuation mark ending a word that is not the line's last word |
| `lines[].rhyme` | a letter shared by lines whose last words differ and have the same CMU rhyming part (last stressed vowel onward); `null` without a partner or when the last word is not in the dictionary |
| `lines[].repeat` | a letter shared by lines that end on the same word |

## diary1 against #207

6 stanzas, 22 lines, 90 words, 357 characters, 103 syllables, by stanza
`[2,5,3][2,2,6,1][7,6,6,1][2,7,6,6][7,7,7][4,7,2,7]`, the figures of the 2026-11-29 record (#207).

## What changed for the card

The displayed card's `syllables` were vowel-group counts computed by the card tool; they now come
from this file, so `syllables.basis` reads `CMU, else vowel groups` and the figures match #207.
