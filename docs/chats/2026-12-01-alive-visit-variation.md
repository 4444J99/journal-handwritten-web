# Alive prototype: every visit different, tap bloom on a word

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #32
(2026-10-28 generative atomic poetry).

## Produced

- `proto/alive/visit.mjs`: pure functions that turn permission-free signals into the reading
  animation's existing parameters: a fresh seed per load, the viewer's time of day (density, ramp,
  lifetime), the season (rotation spread), return visits counted in `localStorage` (the mix moves from
  whole lines toward glyphs), dwell (calmer after a minute) and, opt-in with `?motion=1`, device tilt
  (a parallax shift bounded by half the keep-out margin).
- `proto/alive/alive.js`: uses those parameters; a tap on a word in the READING column releases that
  word's own crop and its glyph crops beside the column (a tap between words: the line and its words),
  under the same keep-out rule; nothing under reduced motion. Seeded or frozen loads (`seed`, `t`) keep
  the neutral values: their sprite lists are identical to the previous prototype's.
- `proto/alive/serve.mjs` serves `visit.mjs`; `proto/alive/README.md` documents signals, ranges,
  overrides (`hour`, `doy`, `visit`, `motion`) and what is not built.
- `tests/test_alive_visit.mjs`: unit tests of the mapping and a headless-Chromium run of the prototype
  (determinism, return visit, bloom placement and source, tilt bound, reduced motion).

## Author decisions

None stated in this session. The work follows his 2026-10-28 asks recorded in #32: nested units each
open to modulation, every visit different (location, time of day, weather, movement), and a tap on a
poem or word animating letters, words or handwriting around it.

## Plan / next steps

- Waiting on the author: location and weather would need a permission prompt and an outside weather
  request; whether the piece may ask for them is his call (the 2026-11-16 delegated default on #109 was
  "not built").
- Waiting on the author: the concordance bloom (the same word's crops from other pages) stays undecided.
- Suggestion: try `?motion=1` on a real iPhone (permission prompt, 60 fps cap, Low Power Mode).
- Suggestion: word and glyph atoms exist for p001 only; extending `build_atoms.py` to other pieces needs
  an eye review of each page's seams, as for p001 line 13.

## Status

Merged as one pull request; the prototype stays local (127.0.0.1) and is not wired into the site.
