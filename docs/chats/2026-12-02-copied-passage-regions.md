# Copied-passage scan regions

## Produced

- Studio Decisions shows each copied-passage source beside its scan region and line coordinate.
- Missing line geometry has an explicit full-page "no region" fallback.
- The quoted-pages JSON report carries the same per-passage coordinates and boxes.
- Python and browser coverage checks the report, regions, fallback, and untouched choices.
- Review round (cloud worker, PR #473): the report now uses canonical line ids (an empty block no
  longer shifts them) and reads boxes from `geometry.studioBox`; the Studio regions open with Enter
  or Space as well as a tap. Tests cover each.

## Author decisions

- None in this session.

## Plan / next steps

- None. Issue #456 is complete.

## Status

Complete. The interface remains review-only until the author selects Post or Hold.
