# Voice banks · front end (issue #24)

Code for the parts of the voice-bank spec (`claude/Voice Banks Buildout Spec.pdf`) that need no
recording and no author choice. It lives in `voice_build/` and uses only the Python standard library.
No audio is made here. The lexicon, its review queue and the diphones the corpus needs come from the [pronunciation pipeline](pronunciation.md). The pilot renderer and prompter are in `audio_build/` and `audio_pilot/`
(see [README](README.md)).

| Spec section | File | What it does |
|---|---|---|
| Phone set v1 | `voice_build/phoneset.json`, `voice_build/phones.py` | The 41 phones (39 CMUdict phones, `pau`, `dx`). Each phone has its IPA symbol, class, voicing, place, manner, a provisional respelling and a reversal rule id. Vowels carry stress 0/1/2 as a tag, not as separate units. |
| Reverser rules | `voice_build/reverser.json`, `voice_build/reverse_phones.py` | The phone half of software Red Room: reverses a word or a line and applies the table's rules, listed below. A lexicon `rev` entry overrides the rules for its word. |
| Inline markup | `voice_build/vmk.py` | Parses `.vmk` text into words and pauses. Each word carries its mode (forward, Red Room, mirror), performed flag, accent, phoneme override, f0 and rate. `unknown_words()` lists the words with no pronunciation, which the engine refuses to guess. |
| Script generator | `voice_build/make_script.py` | Lists all 1,680 diphone targets and packs them into nonsense words (953 prompts). Writes `script.csv`, a version 1 `prompts.json` for the existing prompter, a printable `recording-script.md` and `coverage.json`. |

The reverser rules:

- An affricate splits: CH becomes SH T, JH becomes ZH D.
- A diphthong flips (AY becomes IY AA, and so on). The nucleus keeps the forward stress.
- A voiceless stop before a stressed vowel gives HH + vowel + stop.
- ER, and L or N after AH0, are kept as they are and flagged for review.

## Commands

```sh
python3 -m voice_build.make_script --out NEW_DIR                      # carrier pending: words read alone
python3 -m voice_build.make_script --out NEW_DIR --carrier "say {} again" --per-session 350
python3 -m voice_build.reverse_phones CH EY1 S                         # -> S IY0 EH1 SH T
python3 -m unittest tests.test_voice_front_end
```

The output directory must be new. Two runs with the same arguments produce byte-identical files.

## Packing

The targets are packed into words in this order:

1. **C-V and V-C.** `t aa C1 V C2 aa`, with the target vowel stressed. One word carries C1-V and V-C2.
2. **V-V.** `t aa t V1 V2 t aa`.
3. **C-C.** `t aa C1 C2 aa C3 C4 aa`. One word carries two C-C targets.
4. **pau-X and X-pau.** A word read alone, such as `X1 aa t aa X2`, with silence before and after.

A target that an earlier word already contains is not asked for again. Every target is carried
by exactly one prompt, and `coverage.json` names that prompt. The spec expected roughly 1,000 to
1,400 prompts. Packing two C-C pairs per word gives 953. At the spec's 350 prompts per session,
that is three sessions.

## What stays with the author

The recording decisions are in [author-decisions.md](author-decisions.md):

- **Carrier phrase (D02).** Passed with `--carrier`. Without it, the packet says D02 is pending
  and each word is read alone.
- **Reading style (D01), pronunciation authority (D03) and microphone (D10).** Every prompt lists
  these, with D02 and D04, under `requires_decisions`. The prompter flags them before recording.
- **Vowel split (D04).** The generator builds the spec's v1 inventory, with no split. A split
  would need a v2 phone set and a new script version.
- **Respellings.** These are reading aids only. They are checked against D03 before use.

## Reference engine (`voice_build/engine.py`)

This is an offline Python reference for the spec's build steps and its per-line pipeline. It needs
NumPy and takes NumPy arrays in and out, with no file I/O. The browser engine for the reader is
part of Phase 5. Phase 5 waits on the author's listening decision and integration work, so this
module only fixes and tests the method.

| Spec step | Function | Behaviour |
|---|---|---|
| `pitchmarks.py` | `pitch_marks`, `mean_f0` | Finds F0 by normalised autocorrelation (60–400 Hz). Voiced regions get one mark per period, at the largest-magnitude sample. Unvoiced regions get a mark every 10 ms. Uses no GPL tools. |
| `cut_diphones.py` | `cut_diphones`, `build_bank` | Cuts each unit from the middle of phone 1, through the boundary, to the middle of phone 2. A stop's cut point is 35% into the stop, inside the closure. Each unit stores its marks, voiced flags, F0 and source take. The first occurrence of a unit wins. |
| Engine step 7 | `td_psola` | Uses two-period Hann grains centred on the analysis marks. Synthesis marks are spaced at the target period. Grains repeat or drop to reach the target duration. Each half of a diphone is stretched to its own phone's planned share, so the stored boundary lands where the plan puts it. |
| Engine step 8 | `join` | Equal-power crossfade. The overlap starts at 10 ms and moves within one pitch period, held to 5–20 ms, to where the two signals correlate best. |
| Engine step 6 | `plan` | Prosody, listed after this table. |
| Engine steps 1–5, 9, 11 | `Voice.render` | Runs the steps listed under "How a line is rendered". Returns the buffer, the timing map and any warnings. |

`plan` builds the prosody for a phrase:

- **Durations.** Each phone starts from a base duration for its class. The markup `<rate>` scales
  it, and a seeded ±3% jitter varies it.
- **Final lengthening.** The phrase's last syllable is 1.4 times longer.
- **Declination.** F0 falls 15% across the phrase.
- **Accent.** Primary-stressed vowels are raised 8%, or 20% on a `^` word.
- **Final contour.** The last vowel falls 15% after `. ! ; :` and rises 20% after `?`.
- **Markup.** `<f0>` sets the base F0 for the words it covers.

### How a line is rendered

`Voice.render` takes one line of `.vmk` text and:

1. Parses the `.vmk` markup.
2. Refuses any unknown word. It never guesses a pronunciation.
3. Splits the line into phrases at pauses, and into runs of one mode inside each phrase. Every pause adds its silence, including one before the first word and pauses in a row.
4. In Red Room runs, applies the reverser rules, including lexicon `rev` overrides.
5. Builds each run as `pau`–first … last–`pau`.
6. Resolves the units. Mirror is `reverse(forward[Y-X])`, with the pitch marks reflected.
7. Refuses if a unit is missing. Nothing is substituted.
8. Runs PSOLA on each unit and joins the units.
9. Reverses Red Room runs as whole buffers.
10. Returns the buffer and the timing map (word and phone start times).

`<perf>` words render from the derived units with a `no_performed_units` warning until a performed
bank exists. The same text, mode and seed give bit-identical buffers.

The tests (`tests/test_voice_engine.py`) use synthetic pulse-train and noise signals, never a
voice. They cover the spec's Red Room acceptance test: a Red Room line reversed again equals the
forward render of the reversed phone order. They also cover the determinism test and a join
click check, plus PSOLA pitch accuracy within 5%. The coverage, lexicon, intelligibility, size,
speed and interop acceptance tests need the real bank. Intelligibility also needs listeners.

## Performed Red Room scripts (`voice_build/perf_script.py`)

These are the spec's scripts for the performed backward bank (Phase 4). Both write a new directory
holding `script.csv` and a version 1 `prompts.json` that the prompter reads. Takes are named
`perf_<script>_<id>_t1.wav`.

| Script | Command | Source | Holds |
|---|---|---|---|
| B: reversed carrier words for high-audibility diphones | `python3 -m voice_build.perf_script b --out NEW_DIR [--count 200]` | The reviewed reversed-diphone counts in the committed, text-free `audio_build/pronunciation/summary.json` | Nonsense words only. Ranks the vowel–vowel, vowel–sonorant and sonorant–vowel diphones by count. The current summary has 169 such diphones, fewer than the spec's 200, so all are used. |
| A: the most frequent words, reversed | `python3 -m voice_build.perf_script a --out NEW_DIR [--count 300]` | The transcribed pages, through the pronunciation pipeline. Needs `pronouncing`. | Words from the transcription: a local file, never committed. Only resolved words are used (dictionary, compound, author). Each gets its reversed form by the reverser rules, with flags for review. 1,852 resolved words are available. |

Every prompt lists D01, D03, D05 and D10 as required decisions. Script C (whole poem lines) is part
of the author's scope choice (D05) and is not generated. The prompter's practice loop (play the
forward take reversed, imitate, flip the take) is part of the integration work (Phase 5).

### The engine's lexicon

`python3 tools/pronunciation.py lexicon --stressed --out FILE` writes the lexicon with stress
digits. `voice_build.lexicon.load(FILE)` turns it into the map `engine.Voice` takes. A lexicon
without stress digits is refused, never given invented stress.
