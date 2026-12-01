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
