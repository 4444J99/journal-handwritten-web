# Codex review findings on merged PRs, part 3 of 6

Date: 2026-12-02 (America/New_York). Scheduled cloud worker run for issue #469.

## Produced

Every Codex review finding on the merged pull requests #320, #324, #328, #330, #333, #340, #344,
#346, #348 and #349 (18 findings) was checked against main. 16 are fixed here, each with a test;
2 were already fixed on main.

- #320 `tools/switch_probe.js`: already fixed by #385 (the baseline frame is always kept). New test
  `tests/test_switch_probe.mjs` drives `run()` against a fake reader whose first switch stalls
  150 ms inside `setState()` and requires the stall to be recorded and fail `maxStallMs`.
- #324 `tools/fillin_font.py`: the photograph threshold includes Otsu's threshold (a two-level
  image thresholds at 0); base-font composites are decomposed before rescaling; GSUB and GDEF are
  kept at any units-per-em, with GDEF ligature caret coordinates rescaled.
- #328 `site/sw.js`: atlases (`img/a/`) are network-first with the cached copy only as the offline
  fallback; the cache version moved to `jhw-v2`. New `tests/test_sw_cache.mjs`. The release-preview
  whitelist finding was already fixed (`tools/prepare_release_packet.py` adds `result["app"]`).
- #330 `tools/pronunciation.py`: `author` takes any token as the queue lists it (`12`, `&`, a
  `[?]` reading) and the decision resolves it; the lexicon export carries a `silent` list, which
  `audio_build/render.py` takes as a manifest's `silent` and leaves unspoken; a token that is not a
  word is rendered only when the lexicon or `silent` holds it. The summary check validates every
  count (whole numbers, not negative), `resolved_share`, phone frequencies, distinct counts and
  both dictionary-first inventories.
- #333 `tools/key_sheet.py`: `validate_key`, `encipher` and the CLI (`--release-context`) pass
  the release evidence to the eligibility engine, so `cipher-public` accepts cleared material.
- #340 `tools/media_options.py`: a piece with several versions sets the version order of a page.
- #344 `proto/alive/alive.js`: tilt does nothing under reduced motion (including when the
  preference turns on later); seeded or frozen loads skip dwell, so their frames reproduce.
- #346 `tools/avatar_options.py`: a candidate with transparent pixels is refused with a reason
  (the tool does not choose a background); an output that would land on a candidate, also through
  a symlink or hard link, is refused before anything is written.
- #348 `tools/press_readiness.py`: a target needs recorded `requirements` (assets with a use,
  copy slots) matched to the packet's permitted uses and present author copy; an unparseable URL
  counts as missing instead of crashing.
- #349 `tools/archive_bundle.py`: a build with images stops when an image recorded in
  `canonical.json` is missing from the checkout.

Docs: `docs/audio/pronunciation.md`, `docs/audience/release-and-press.md`.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions:
- The avatar tool refuses transparent candidates; if the author names the background an avatar
  should sit on, the tool could composite onto it instead.

## Status

Issue #469 is closed by this record's pull request, which lists each finding as FIXED or NOT A
DEFECT. `python3 tools/check.py` and `python3 tools/ci_local.py` results are in the pull request.
