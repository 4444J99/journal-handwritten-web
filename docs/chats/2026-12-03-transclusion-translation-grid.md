# Transclusion primitive and aligned translation grid

## Produced

- Added the translation source schema and build-time `vf-<piece>.<version>/Lnn` transclusion resolver, including missing-target and cycle failures.
- Extended the frozen-coordinate validator with parsing for the permanent-version line wrapper without changing the underlying poem-total line coordinates.
- Changed the reader translation view to place the original and every available translation in one coordinate-aligned grid, opened only from its existing hidden-until-available control.
- Added placeholder-only tests for resolution, cycles, missing targets and alignment drift.

## Author decisions

- No author decisions were made in this session.

## Plan / next steps

- No next step is required for the structural issue. Translation content remains for its translator to supply.

## Status

Complete for issue #498; no poem or translated text was added.
