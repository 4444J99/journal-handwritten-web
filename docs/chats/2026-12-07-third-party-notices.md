# Chat record: third-party-notices

Date: 2026-12-07 (America/New_York). Issue #693, cloud worker.

## Produced

- `tools/third_party.py`: audits a build of the public site (hashes every shipped file) against `release/third-party.json`; fails on undeclared, ambiguous, stale and incomplete entries; writes `docs/third-party.md`; `notices_text()` gives `THIRD_PARTY_NOTICES.txt`, which `tools/build_public.py` copies into the site root only when an entry requires attribution.
- `release/third-party.json` (registry seeded from the real build: first-party patterns, one entry for the DejaVu Sans Mono used to draw the share card images), `release/third-party-release.json` (fixture release list).
- `check.py` check `third-party`, `docs/check.md` section, `docs/third-party.md`, `docs/tools.md`, `tests/test_third_party.py` (weights file updated).

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: when the author chooses a licence policy for his own files, it goes in the first-party list's notes; none is recorded now.
- Suggestion: the handwriting font is embedded as a data URI in `index.html` after the build, so it is covered by the `*.html` first-party pattern, not as its own file.

## Status

Issue #693 done on a branch; pull request awaiting cross-vendor review.
