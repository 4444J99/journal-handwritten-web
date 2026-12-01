# Audio and MIDI from a page's measurements

Technical document. It contains no editorial content. Issue #219; decisions from #207 ("Audio")
and #204.

`tools/poem_audio.py` turns one page's measurements into a stacked, multi-track Standard MIDI
File, a JSON score that lists every mapping and every event, and a WAV preview. It works in two
steps, so the step that makes sound never reads the page's text:

```
python3 tools/poem_audio.py measure diary1 --out audio_build/measurements/diary1.json
python3 tools/poem_audio.py options audio_build/measurements/diary1.json --out audio_build/options/diary1
python3 tools/poem_audio.py render audio_build/measurements/diary1.json --option 2 \
    --bpm 18 24 --wav-bpm 24 --out NEW_DIR
```

- `measure` reads `source/canonical.json`, `studio/data/review.json` (author corrections),
  `site/img/p/<page>.jpg` (with Pillow) and the page's prosody file `source/prosody/<page>.json`
  (`tools/prosody.py`, `docs/prosody.md`), from which it takes syllables, words and characters
  per line instead of counting them. It writes numbers only.
- `options` and `render` read only the measurements file and use only the Python standard
  library (`wave`, `struct`, `math`, `array`). No numpy, no ffmpeg, no MIDI package.
- Exit codes: 0 written, 64 usage error or refused (unknown page, malformed measurements, a
  measurements line carrying any field other than the numeric ones, a MIDI tempo outside 4–400
  BPM (below 4 the tempo does not fit the MIDI tempo field), a WAV tempo outside 1–400).
- Deterministic: the same measurements file gives byte-identical score, MIDI and WAV.

## Author decisions applied (#207)

| Decision | Where it lands |
|---|---|
| A timeline long enough that all loops are stacked and every loop completes more than once; some loop more, some just twice | Timeline = 2 x the longest loop. The longest loop completes exactly twice; every other loop (and the pulse) more. Each score records `completions` per loop. |
| The syllable pulse is a timing agent; not a kick, an auto-pan or LFO ducking the other sounds | The pulse writes no notes. It is rendered as CC11 (expression) ducking and CC10 pan on the layer channels, and as gain and pan curves in the WAV. Three modes are offered: `duck-pan`, `lfo`, `pan`. |
| Tempo is the author's; "could be slowed down a lot" | Tempo is a parameter. Each option is written as MIDI at 20, 30, 40, 60 and 100 BPM; `render --bpm` writes any other. Scores say `"decided": false`. |
| MIDI with pitch, duration, velocity and all other parameters defined | Every note has start, duration, pitch, velocity and release velocity; every layer channel sets bank, program, pitch-bend range, volume, pan, expression, reverb and chorus send and an initial pitch bend (table below). |
| Other methods of deriving audio data welcome | Nine layers from different measurements (table below); the OPTIONS combine them in different ways. |
| #204: the variorum's metadata used "to create generative scores of audio for the work" | `measure` counts each line's struck, inserted, illegible and uncertain passages and each piece's versions and pages (section "Variorum counts"); the `revisions` and `witnesses` layers sound them; OPTION 5. |
| Options before anything is fixed | Five OPTIONS, each labelled `OPTION n` with its layers and pulse mode; `"status": "option; not chosen"`. |

## Measurements (`audio_build/measurements/<page>.json`)

A translation has the same kind of file, written by `tools/translation_audio.py` from its own
text (`docs/translations.md`, "Audio from a translation"); every option renders from it unchanged.
Its `variorum` block has a zero row for every line (a translation has no revision marks) and the
translated piece's versions and pages, so OPTION 5 renders from it with a silent revisions layer.

| Field | Definition |
|---|---|
| `lines[].stanza` | stanza number, 0-based, in page order (blocks with line geometry) |
| `lines[].syllables` | from `source/prosody/<page>.json`: CMU pronouncing dictionary, first pronunciation; vowel-group count for a word it lacks |
| `lines[].words` | from the prosody file: whitespace-separated tokens of the line (the author's correction when there is one) |
| `lines[].characters` | from the prosody file: characters of the line excluding whitespace |
| `lines[].ink` | share of pixels darker than 120/255 inside the line box, on the repository page image |
| `lines[].ink_profile` | the line box cut into 64 equal columns, left to right; ink share of each |
| `lines[].box` | line box as fractions of the page: x1, y1, x2, y2 (`geometry.studioBox`) |
| `totals` | stanzas, lines, words, characters, syllables; `ink_cover` = share of pixels darker than 120/255 on the whole page image |
| `scan_sha256` | SHA-256 of the page image |
| `inputs` | SHA-256 of each file read |

For `diary1` the totals equal the #207 record: 6 stanzas, 22 lines, 90 words, 357 characters,
103 syllables, by stanza `[2,5,3][2,2,6,1][7,6,6,1][2,7,6,6][7,7,7][4,7,2,7]`. #207 says the
ink-cover definition must be fixed before it is used as data; here it is stated in the file
(threshold 120 on the 1135 x 1600 repository image, 5.64%; #207 gives 6.1% on the 1390 px
original, which is not in the repository). Changing the definition means re-running `measure`.

## Variorum counts (`variorum` in the measurements file, #204)

Counted from each measured line's current reading (the text `tools/prosody.py` counts), with the
marks of [uncertain-readings.md](../uncertain-readings.md). Numbers and piece ids only.

| Field | Definition |
|---|---|
| `variorum.lines[]` | one row per measured line, in the same order as `lines` |
| `.struck` / `.inserted` | `[[struck: ...]]` / `[[ins: ...]]` passages, short forms included |
| `.illegible` | `[[?]]` marks plus each `[[struck: ?]]` / `[[ins: ?]]` short form |
| `.uncertain` | `[[? reading]]` marks |
| `.struck_chars` / `.inserted_chars` | non-space characters inside those passages, markup removed |
| `variorum.totals` | the sums of the rows |
| `variorum.pieces[]` | each piece or item on the page (`source/canonical.json`): `id`, `kind`, `versions`, `pages` (distinct pages of its versions) |

Nested marks are counted as well, and an unclosed mark ends the count. A measurements file
without `variorum` (one written before #204) still builds OPTIONS 1 to 4; OPTION 5 refuses it
until `measure` has been run again.

`diary1`: no marks; one piece (`p001`) with 2 versions on 2 pages. `diary62a` (`vf-0121`, the
other witness of `p001`): 2 struck passages (38 characters) and 1 inserted passage (6
characters); pieces `p001` (2 versions, 2 pages) and `p126` (1, 1).

## Time and pitch

- 480 ticks per quarter note; one step = one sixteenth = 120 ticks; one syllable = one step.
- 4/4, key signature A minor. Pitches use the minor pentatonic `[0, 3, 5, 7, 10]`:
  `degree(j, base) = base + scale[j mod 5] + 12 x (j div 5)`, clamped to 0–127.
- Velocity scaling `vel(x) = round(40 + 87 x x)` for x in 0..1.
- Every loop is one cycle in the score; MIDI and WAV repeat it over the timeline and cut a note
  that would run past the end.

## The pulse (syllable grid)

One step per syllable, one step rest at each line end, three more at each stanza end; the first
syllable of a line is an accent. For `diary1`: 103 steps of sound + 22 + 18 rests = 143 steps.
It makes no sound.

| Mode | Gain (both MIDI CC11 and WAV) | Pan |
|---|---|---|
| `duck-pan` | at each step `1 - d x exp(-phase / 0.35)`, d = 0.85 on an accent, 0.5 otherwise; back to 1 at 95% of the step | alternates by line, left on even lines: CC10 24 / 104 (±0.63) |
| `lfo` | raised cosine, one cycle per step: `1 - d x (1 + cos 2π phase) / 2`, same d | sine, one cycle per line, amplitude 0.63 |
| `pan` | none | as `duck-pan` |

MIDI: one track with no notes, CC11 at 0, 1/4, 1/2 and 3/4 of each step and back to 127 at the
end of the step (so rests are not ducked, as in the WAV), and CC10 at each line
(or four per step for `lfo`), sent to every layer channel except one whose own events set pan
(`geometry`). WAV: the same functions evaluated per sample; gain edges smoothed over 4 ms.

## Layers

| Layer | Ch | GM program (1-based) | From | Pitch | Duration | Velocity | Other |
|---|---|---|---|---|---|---|---|
| `line` | 2 | 89 | each line | degree(syllables + 2) from A2 (45) | words x eighth | line ink, scaled to the inkiest line | 4 steps rest at a stanza end |
| `score` | 3 | 90 | each line's ink profile | degree(lines − 1 − line number) from E2 (40): top line highest | each run of columns with ink share > 0.02, 2 steps per column (64 columns = 128 steps) | 30 + 900 x mean share of the run, 1–127 | lines sound together |
| `stanza` | 4 | 95 | each stanza | degree(lines in stanza) from A1 (33) | the stanza's span in the pulse | mean line ink, scaled | loop length equals the pulse |
| `chars` | 5 | 47 | each line | degree(stanza number + line number in stanza) from A3 (57) | characters x 32nd | characters, scaled to the longest line | 1 step rest after a line, 2 more at a stanza end |
| `geometry` | 6 | 92 | each line box | degree(line number mod 10) from C3 (48) | half note | box height, scaled | CC10 pan = left edge (leftmost 0, rightmost 127); pitch bend = (width − 0.5) x 2 x 8191 |
| `totals` | 7 | 12 | page totals | each digit of stanzas, lines, words, characters, syllables, ink cover in permille: degree(digit) from E4 (64) | eighth; 0 is a rest | digit / 9, scaled | eighth rest between numbers |
| `fixity` | 8 | 9 | SHA-256 of the scan, 32 bytes | degree(high nibble mod 10) from D4 (62) | (low two bits + 1) sixteenths | 40 + 5 x low nibble | |
| `revisions` | 9 | 109 | each line's variorum counts | struck: falling from degree 9 above A2 (45); inserted: rising from E3 (52); illegible: from degree 5 above A4 (69); uncertain: from A4 | one sixteenth per mark, from the line's start, at most one per step | struck / inserted: their characters, scaled to the line with most; illegible 40; uncertain 64 | a line's span is its span in the pulse (syllables + 1 steps, + 3 at a stanza end), so the layer is phase-locked to the syllables; a line with no marks is silent |
| `witnesses` | 11 | 53 | each piece on the page | degree(versions − 1) from A3 (57) | versions x quarter note | pages of its versions, scaled to the piece on most | quarter rest between pieces |

Release velocity is 64 on every note.

## Channel setup (every layer channel, tick 0)

CC0 = 0 and CC32 = 0 (bank), program change, RPN 0,0 with data entry CC6 = 2 / CC38 = 0
(pitch-bend range 2 semitones) then RPN null (CC101 = CC100 = 127), CC7 volume = round(127 x
layer gain), CC10 = 64, CC11 = 127, CC91 reverb = 40, CC93 chorus = 0, pitch bend centre (8192).
Track 1 carries the track name, tempo, time signature, key signature, the option label as text and
a marker at each pulse cycle.

## OPTIONS for diary1 (`audio_build/options/diary1/`)

| Option | Layers | Pulse | Timeline (ticks) | at 20 / 30 / 40 / 60 / 100 BPM | WAV previews |
|---|---|---|---|---|---|
| 1 | line, score, totals | duck-pan | 48,960 | 306 / 204 / 153 / 102 / 61 s | 30 and 60 BPM |
| 2 | stanza, line, chars | lfo | 51,000 | 319 / 213 / 159 / 106 / 64 s | 60 BPM |
| 3 | geometry, score, fixity | pan | 42,240 | 264 / 176 / 132 / 88 / 53 s | 60 BPM |
| 4 | stanza, line, chars, score, geometry, totals, fixity | duck-pan | 51,000 | 319 / 213 / 159 / 106 / 64 s | 60 BPM |
| 5 | line, revisions, witnesses | duck-pan | 48,960 | 306 / 204 / 153 / 102 / 61 s | 60 BPM |

On diary1 the `revisions` layer of OPTION 5 is silent (the page has no marks). OPTION 5 is also
rendered for diary62a, where it sounds: `audio_build/options/diary62a/option-5/` (made with
`render audio_build/measurements/diary62a.json --option 5`).

Each option folder holds `score.json`, `vf-0001_option-<n>_<bpm>bpm.mid` for each MIDI tempo and
`vf-0001_option-<n>_<bpm>bpm.wav` for each preview tempo; `index.json` lists every file's
SHA-256. Other tempos: `render --wav-bpm`.

## WAV preview

Stereo, 16-bit, 11,025 Hz (the committed previews are kept small; every pitch used is below
half that rate, and harmonics above it are dropped). Synthesised tones stand in for the author's
voice. Timbres: `pad` harmonics 1, 0.5, 0.25, 0.1, attack 0.08 s, release 0.6 s; `soft` 1, 0.2,
0.03 s, 0.3 s; `drone` 1, 0.6, 0.3, 0.15, 0.6 s, 1.2 s; `pluck` 1, 0.5, 0.33, 0.25, 0.005 s,
decay time constant 0.25 s, release 0.2 s; `bell` 1, 0, 0.4, 0, 0.2, 0.005 s, decay 0.6 s,
release 0.4 s; `square` 1, 0, 0.33, 0, 0.2, 0.01 s, 0.1 s. Layer gain x velocity / 127 per
note; `geometry` notes are equal-power panned by their own CC10 value and carry their pitch
bend (2-semitone range, as in the MIDI); all other layers are panned by the pulse. A 2 s tail lets the last notes release. The mix is normalised to a peak of 0.89.

## Tests

`tests/test_poem_audio.py`: the diary1 totals equal #207; `measure` reproduces the committed
file; measurements with any text field are refused; no line of the page appears in the
measurements, scores, index, tool or this document; loop mappings; timeline and completions;
the pulse has no notes and ducks or pans; every channel parameter is set in the MIDI and the
note count matches the score; committed files match `index.json`; scores and MIDI reproduce
byte for byte; WAV rendering is deterministic, well formed and normalised; rendering imports
no numpy, Pillow or MIDI package.

`tests/test_poem_audio_variorum.py`: mark counting (each kind, short forms, nesting, unclosed);
the diary1 and diary62a counts; `measure` reproduces both committed files; malformed or text-bearing
variorum blocks are refused; older measurements still build OPTIONS 1 to 4; the revisions layer
stays inside each line's pulse span and sounds only marked lines; the witnesses layer; OPTION 5
is unchosen; the committed diary62a OPTION 5 reproduces; no line of either page appears in the
written files.
