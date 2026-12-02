# Copied-passage scan regions

## Produced

- Studio Decisions shows each copied-passage source beside its scan region and line coordinate.
- Missing line geometry has an explicit full-page "no region" fallback.
- The quoted-pages JSON report carries the same per-passage coordinates and boxes.
- Python and browser coverage checks the report, regions, fallback, and untouched choices.
- Review round (cloud worker, PR #473): the report now uses canonical line ids (an empty block no
  longer shifts them) and reads boxes from `geometry.studioBox`; the Studio regions open with Enter
  or Space as well as a tap. Tests cover each.
- Second review round (cloud worker, PR #473): this record and the PR body now state the geometry
  gap, the crop choice and the skipped suites.

## Author decisions

- None in this session.

## Plan / next steps

- Known gap: no real page shows a region yet. All 177 copied-passage lines (26 pages) have canonical
  `geometry.status` `unavailable` (`no-source-line-geometry`), so `box` is `null` in both the Studio
  data and the `--json` report, and every row today shows the full-page "no region" fallback. The
  one-glance check the issue asked for exists in code but has no geometry to show.
- Suggestion: get line geometry for these 26 pages. Either add line boxes to the canonical
  geometry (the Studio and the report then pick them up with no code change), or build regions with
  `tools/source_regions.py build --atoms PATH`, which needs the author's private atoms file and was
  not available to the workers.
- Browser-cut crops were chosen over prebuilt ones: the Studio cuts each region from its existing full
  scan tier, so the display stays tied to the same line-box data and nothing new is added under the
  public `site/` tree (`docs/facsimile.md`).

## Status

Code complete and tested; awaiting line geometry before any real page shows a region. The interface
remains review-only until the author selects Post or Hold.
