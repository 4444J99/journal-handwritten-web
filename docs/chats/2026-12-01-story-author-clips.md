# 9:16 story: the author's clips fill the two loop layers (#68), with ledgers for #66 and #67

Cloud worker session over the 2026-11-03 widget photo-page format records (#66, #67, #68).

## Produced

- `production/kit/kit.py`: `--photo-clip` and `--background-clip` take the author's Live Photo or
  video files for the 9:16 story assembly. Each clip is decoded with ffmpeg at 30 fps, cover-fitted
  (photo into the rounded 372 x 462 box, background full bleed) and cut to its intended loop (3 s,
  4.5 s). A shorter clip loops at its own length. `assembly-spec.json` records per layer whether a
  clip was supplied, its file name, bytes and SHA-256, the actual loop and whether it repeats cleanly
  in the 9 s composite. The movie drops `-provisional` from its name only when both clips are given.
  The manifest declares each clip as a `source_inputs` entry `author-clip:<layer>`, never by local
  path, and removes the clips line from `missing` once both are supplied. `may_publish` stays false.
- `production/tools/check_substitution.py`: `verify_export` accepts `author-clip` sources (hash
  checked against the declared input, exempt from the piece/version/block check).
- `tests/test_media_kit_story_clips.py`: decoding and loop length, refusal of unreadable or missing
  clips by name only, layer spec, movie naming, and one full render with two synthetic ffmpeg test
  clips verified through the manifest (looping frames, declared inputs, tamper detection, no local
  path in the output).
- `production/README.md`, `production/DISPOSITION.md`: the clip command.
- Ledgers on #66 and #67: everything there was already built or superseded (see the issue comments).

## Author decisions

None stated in this session. Built from the record of #68 (author: a 9:16 story with photo over
page over wallpaper, handwriting written on, photo and background looping).

## Plan / next steps

- Waiting on the author: the original Live Photo / video clips behind one screen. With them,
  `kit.py --photo-clip ... --background-clip ...` produces the finished sample.
- Still his: whether the write-on should become reconstructed stroke animation (artistic decision
  recorded in the spec); the physical iPhone widget test (#67).

## Status

`python3 tools/check.py` OK; `tools/ci_local.py` result in the pull request. No clip, photo, poem
text or local path is committed; tests use ffmpeg's synthetic test patterns.
