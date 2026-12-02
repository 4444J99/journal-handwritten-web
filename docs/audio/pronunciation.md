# Pronunciation pipeline

Technical document. Issue #35, Phase 3 of the six-phase audio plan ("CMU-dictionary pronunciation
build script; unknown words go to a new Sound check"), and the corpus coverage that issue #24's
voice bank needs. Author decision it serves: the voice and the ambience come only from his own
recorded voice (#22, #34); nothing here makes a sound.

`tools/pronunciation.py` looks up every word of every transcribed page in the CMU pronouncing
dictionary (`pronouncing`, in `requirements.txt`). It never guesses: a word the dictionary lacks,
a word with more than one dictionary pronunciation, an illegible reading and a token that is not a
word all wait for the author.

```sh
python3 tools/pronunciation.py write                    # rewrite audio_build/pronunciation/summary.json
python3 tools/pronunciation.py check                    # also run by tools/check.py
python3 tools/pronunciation.py queue --out NEW.json     # the Sound review queue (local file)
python3 tools/pronunciation.py lexicon --out NEW.json   # the renderer's lexicon (local file)
python3 tools/pronunciation.py lexicon --policy dictionary-first --out NEW.json
python3 tools/pronunciation.py lexicon --stressed --out NEW.json   # vowels with stress digits, for voice_build/engine.py
python3 tools/pronunciation.py author WORD --phones "M IH1 N AH0 T AO2 R" --source "where he said it"
python3 tools/pronunciation.py author WORD --silent --source "..."
python3 tools/pronunciation.py author WORD --respelling "MIN-uh-tor" --source "..."
```

Text is the author's correction where a review holds one, else the machine reading (the rule of
`tools/prosody.py`). Exit codes: 0 ok, 1 check failed, 64 usage or refused.

## Files

| File | Committed | Holds |
|---|---|---|
| `audio_build/pronunciation/summary.json` | yes, generated | Counts per state, phone and diphone inventories (phone symbols only), the text hash and the author-file hash. No word of any poem. |
| `audio_build/pronunciation/author.json` | yes, the author's | Only what the author said: one entry per token (a word, an illegible reading or a token that is not a word, keyed as the queue lists it) with `phones`, `silent: true` or `respelling`, and the `source` of his statement. |
| the `queue` output | no | Every open item with its token, state, dictionary variants, line ids and review status. |
| the `lexicon` output | no | The map `{token: [phones]}` that `audio_build/render.py` takes as a session manifest's `lexicon`, and the list `silent` of tokens the author chose silence for, which it takes as the manifest's `silent` and leaves unspoken. A token that is not a word reaches the lexicon only through the author's entry, and the renderer speaks such a token only when the lexicon or `silent` holds it. With `--stressed`, vowels keep their stress digits (`IH1`) and the file is marked `"stressed": true`; `voice_build/lexicon.py` loads that form for the voice engine and refuses the bare one. |

`queue` and `lexicon` refuse an existing output path, like the renderer. Their files contain words
from the transcription, so they stay on the operator's machine.

`tools/check.py` fails when the summary is missing, malformed or stale (the transcription or
`author.json` changed): run `python3 tools/pronunciation.py write` and commit the summary with the
change. Without `pronouncing` installed the check covers structure and currency only.

## States

| State | Meaning | Queued |
|---|---|---|
| `dictionary` | one pronunciation in the dictionary (entries differing only in stress count as one) | no |
| `compound` | a hyphenated word the dictionary lacks, every part `dictionary`; phones joined in order | no |
| `author` | phones from `author.json` | no |
| `silent` | the author chose silence for the word | no |
| `variants` | several dictionary pronunciations: the dictionary cannot choose his idiolect (D03) | yes |
| `unknown` | not in the dictionary: no fallback voice or phonemizer is used (D07) | yes |
| `respelled` | the author gave a respelling but no phones yet | yes |
| `illegible` | the reading contains `[?]`: kept apart from unknown (D13) | yes |
| `unsupported` | digits, `/`, `&` and other marks: needs his spoken form | yes |

A queue item follows the record the integration handoff asks for: token, state, proposed
pronunciations with their authority (`cmudict` variants; none for unknown), occurrences by page and
line id, and `review: open`. An item leaves the queue only through an `author.json` entry that cites
where he said it. A Studio Sound tab that writes those entries waits on his listening acceptance
(`docs/audio/integration-handoff.md`); until then the file is edited with the `author` command.

## Diphones

The renderer joins words with a pause (`pau`) and cuts diphones from the centre of one phone to the
centre of the next. The summary therefore counts, over resolved words weighted by occurrences:

- `diphones.forward`: pairs a forward reading needs, each word bounded by `pau`;
- `diphones.reversed`: the same pairs reversed, as the mirror and software Red Room modes look them up;
- `diphones.dictionary_first`: both again when each `variants` word takes its first dictionary
  pronunciation. This is a planning estimate for the recording session, not his pronunciation.

The distinct counts tell the full-session plan (Phase 1) how many transitions the bank must cover
for the journal as transcribed now; the frequencies say which matter most.

## Lexicon policies

- `reviewed` (default): `dictionary`, `compound` and `author` words only.
- `dictionary-first`: also the first dictionary pronunciation of each `variants` word. The file's
  `label` says it is a technical calibration aid, not the author's choice. Use it to test the
  renderer, never as his reading.

## Recorded from the author

`author.json` starts with one entry: "Minotaur", the first pronunciation (MIN-uh-tor), stated in
#207 on 2026-11-29. It is a respelling, so the word stays queued until he gives or confirms phones.
