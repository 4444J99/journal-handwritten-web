# Reel option V: versions in sequence

Date: 2026-12-01 (America/New_York). Cloud worker run for issue #38 (2026-10-31 Reel content
template). Follows the reel option sheets of #223 and the pairings of #255.

## Produced

- `tools/media_options.py` (media-options/3): movement V joins A–E on the reel option sheet. It
  holds the scan of each version of the piece in the order the piece lists them and dissolves into
  the next (`version_pages`, `version_shots`), built from the scans alone so no transcribed line is
  drawn. The `between` card sits after the middle version. A page whose pieces have one version
  lists its V reels as not rendered. Every version scan is in `manifest.json` inputs. For diary1:
  diary1 then diary62a; 36 reels on the default sheet.
- `tools/reel_audio_pairs.py` picks V up through `reel_options` (18 reels x 4 options x 2 tempos).
- `tests/test_media_options.py`: shot arithmetic, version order, the dissolve's direction, the
  between placement, and the single-version refusal; `docs/media-options.md` ("Movement V");
  `docs/plan.md` and `claude/plan.md`.

## Author decisions

None stated in this session. Applied: "For everything, I want to be provided with a bunch of
options" and "i need to see them all" (#207); the 3/4 : 1/4 ratio is of duration (#223); Reserve
dropped (#207), so the 2026-10-31 rule that only Series poems are filmed no longer applies.

## Plan / next steps

- Suggestion: V is offered beside A–E on the same sheet; nothing is chosen. The author names
  which reel goes further.
- Before any V reel goes further, the other version's page (diary62a for p001) needs the
  facsimile gate (`docs/facsimile.md`).
- The 2026-10-31 idea of strike-outs and insertions drawn as type is not built: it would put
  transcribed lines on screen. The same-day carousel suggestion is superseded by the
  single-image post the author chose on 2026-12-01 (#253).

## Status

- Gate results are in the pull request.
