# Reel, audio and MIDI option sheets

Technical document. It contains no editorial content.

The author asked, on 2026-11-29 (issue #207), to be shown options before anything is designed:
all five reel movements ("i need to see them all"), other ways the metadata can produce audio,
MIDI with pitch, duration, velocity "and all other parameters defined as well", and the tempo
left for the author to decide. `tools/media_options.py` renders every option the record names
for one page and writes one page (`index.html`) that opens them. Nothing is marked chosen, and
this track never holds a daily facsimile post (`docs/facsimile.md`).

```
python3 tools/media_options.py diary1 --date 2026-11-30 --db EXPORT \
    --out OUTSIDE_REPO/options/2026-11-30/vf-0001 \
    [--seconds 15 30] [--fps 24] [--bpm 40 60 100] [--no-video]
```

`--out` must be outside the repository: rendered media is never committed.

## What it renders

| Folder | Files |
|---|---|
| `reel/` | Silent 1080 x 1920 H.264 reels, one for every movement A to E (slides in time, slow read, line by line, score view, stanza by stanza) and V (versions in sequence) x card placement (end, between stanzas, start) x length (15 and 30 seconds by default): 36 reels for diary1, each with a six-frame storyboard; `reels.json` gives every reel's frames, poem and card frames, card start and end, and shot list |
| `audio/` | Each loop alone at each tempo: A syllable grid, B line melody, C page as score, D card fields, W words, G hand geometry, F fixity; one stack per tempo (B, C, D over twice the longest loop, ducked and panned by A) |
| `midi/` | One type 1 file per tempo, 480 PPQ, one loop per track, with program, velocity, CC11 duck, CC10 pan, pitch bend and a marker per card field |
| `index.html`, `manifest.json` | The sheet, and the sha256 of every file and input |

## Reel timing

The author's "3/4 poem and 1/4 metadata" is a ratio of duration, not of frame space (#223), so
every reel is full-frame and the card takes a quarter of the running time:

- poem frames = round half up of 3/4 x (seconds x fps); card frames = the rest
  (15 s at 24 fps: 270 + 90; 30 s: 540 + 180). The card's domains (`facsimile_post.DOMAINS`) split its frames evenly.
- `end`: the card starts at the first frame after the poem. `start`: at frame 0.
- `between`: at the stanza gap nearest the middle of the page (the same gap the halves of
  movement A are cut at). A, C and E place the card between shots (C adds a shot that ends on
  that gap); B and D are single movements, paused at the share of their frames equal to the
  share of lines above the gap and resumed after the card.
- A page with no stanza gap lists its `between` reels as not rendered.

## Movement V: versions in sequence

The 2026-10-31 Reel record (#38) proposed one repeatable shot: the earlier version of a piece
turning into the newer one. Movement V builds that from the scans alone, so no transcribed line
is ever drawn:

- The versions are the pages that carry a version of any piece on the page, in the order the
  piece lists them (`studio/data/review.json`), each page once. For diary1 (p001) that is diary1
  then diary62a.
- With k versions over the poem's frames n, each dissolve between neighbours lasts n // (4k)
  frames and the k holds share the rest (`version_shots`). Every version is its own scan on its
  own blurred backdrop, framed like the other movements and never enlarged.
- `between` puts the card after the hold of the middle version ((k - 1) // 2, counted from 0),
  before the dissolve into the next.
- A page whose pieces have only one version has no V reels; the sheet lists them as not
  rendered. Every version's scan is listed in `manifest.json` inputs.

The other page's scan appears in these reels. The facsimile gate (`docs/facsimile.md`) has not
been run on it for this purpose; before any V reel goes further, that page needs the same gate.

The space split shown in the first sheet (card in the top or bottom quarter of the frame) is
withdrawn: it contradicts the duration reading.

The reels contain only the page scan and the catalogue card. The sheet labels are functional.

Tracks 5 and 6 of the record (vowels and consonants from the CMU pronouncing dictionary) are
not rendered: the dictionary is not installed. The MIDI writer has no dependency.

Every movement and sound is driven by the page's metadata and measurements: line boxes,
syllable counts from `source/prosody/<page>.json` (`tools/prosody.py`), word and ink counts, the catalogue card from `tools/facsimile_post.py`,
and the scan's checksum. The tool refuses to write a text file that would carry a line of the
poem. Nothing is shown above its true size. WAV, MIDI, storyboards and the sheet are
byte-identical for the same inputs; reels are encoded with bit-exact flags on two threads and
were byte-identical across two runs on 2026-11-30.

## Pairings: reels with the audio options

The reels above are silent and the audio and MIDI options of `tools/poem_audio.py`
(`docs/audio/poem-audio.md`) are rendered separately. `tools/reel_audio_pairs.py` (#255) puts
them together so the author can hear and see them at once: every movement A to E and V at one length
(30 s by default) and every card placement, with each audio option (1 to 4) at two tempos (30 and
60 BPM by default). For diary1 that is 18 reels x 4 options x 2 tempos = 144 MP4s. Nothing is
marked chosen.

```
python3 tools/reel_audio_pairs.py diary1 --date 2026-12-01 \
    --out OUTSIDE_REPO/pairs/2026-12-01/vf-0001 \
    [--db EXPORT] [--measurements audio_build/measurements/diary1.json] \
    [--seconds 30] [--fps 24] [--bpm 30 60] [--options 1 2 3 4] [--places end between start]
```

| Output | Contents |
|---|---|
| `index.html` | One row per pairing: movement, card placement, length and frames; audio option, its layers and pulse mode, tempo; poem frames and seconds, card start and end; score ticks, the ticks and pulse steps under the card, how many times each loop plays; the playable MP4 and its WAV |
| `pairs/<reel>_option-<k>_<bpm>bpm.mp4` | 1080 x 1920 H.264 reel with the option's audio (AAC 160 kb/s) |
| `reel/`, `audio/` | The silent reels and storyboards, and each option's audio cut to the reel |
| `pairs.json`, `manifest.json` | The index's parameters, and the sha256 of every file and input |

Timing:

- frames = seconds x fps; the poem has round half up of 3/4 of them and the card the rest (30 s at
  24 fps: 540 + 180 frames, 22.5 s + 7.5 s), the same rule as the reels.
- The audio starts with the reel's first frame and is cut at its last: exactly seconds x 11,025
  samples, the last second faded linearly to silence. The score is rendered only as far as the reel
  needs: ceil(seconds x BPM x 480 / 60) ticks.
- Frame f starts at tick floor(f x BPM x 480 / (60 x fps)); the index gives the card's tick window
  and the pulse steps that fall in it.

The tones are synthesised stand-ins, not the author's voice. The tool refuses an output folder
inside the repository and refuses to write an index that would carry a line of the poem.
`tests/test_reel_audio_pairs.py` covers the timing maths, the cut and fade, and the index.
