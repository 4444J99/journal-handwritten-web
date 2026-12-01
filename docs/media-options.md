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
    [--seconds 20] [--fps 24] [--bpm 40 60 100] [--no-video]
```

`--out` must be outside the repository: rendered media is never committed.

## What it renders

| Folder | Files |
|---|---|
| `reel/` | Nine silent 1080 x 1920 H.264 reels and a six-frame storyboard of each: movements A to E (slides in time, slow read, line by line, score view, stanza by stanza) with the card in the last quarter of the running time; A again with the card at the start and between stanzas; A again with the card in the top or bottom quarter of the frame for the whole reel |
| `audio/` | Each loop alone at each tempo: A syllable grid, B line melody, C page as score, D card fields, W words, G hand geometry, F fixity; one stack per tempo (B, C, D over twice the longest loop, ducked and panned by A) |
| `midi/` | One type 1 file per tempo, 480 PPQ, one loop per track, with program, velocity, CC11 duck, CC10 pan, pitch bend and a marker per card field |
| `index.html`, `manifest.json` | The sheet, and the sha256 of every file and input |

Tracks 5 and 6 of the record (vowels and consonants from the CMU pronouncing dictionary) are
not rendered: the dictionary is not installed. The MIDI writer has no dependency.

Every movement and sound is driven by the page's metadata and measurements: line boxes,
syllable (vowel-group), word and ink counts, the catalogue card from `tools/facsimile_post.py`,
and the scan's checksum. The tool refuses to write a text file that would carry a line of the
poem. Nothing is shown above its true size. WAV, MIDI, storyboards and the sheet are
byte-identical for the same inputs; reels are encoded with bit-exact flags on two threads and
were byte-identical across two runs on 2026-11-30.
