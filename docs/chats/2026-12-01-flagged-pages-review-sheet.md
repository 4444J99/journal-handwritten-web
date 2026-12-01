# Flagged pages: one-pass review sheet (2026-12-01)

Scheduled workforce session (Claude Code, unattended), issue #225.

## Produced
- `tools/flagged_review.py`: for each of the 32 visibility-flagged pages in `studio/data/review.json`, reports what shares the page and its spread (pieces and non-poem items by id and kind, other pages those pieces appear on, the facing page and its pieces, page and spread flag keys), the four lighter-gate checks from a throwaway facsimile package, and file metadata for every repository image of the page. `sheet` writes a private, self-contained HTML review sheet (default `release/review/flagged-pages.html`, git-ignored) with three unmarked choices per page: post, withhold, remove from the public repository.
- `tests/test_flagged_review.py` (18 tests); "Flagged pages" section in `docs/facsimile.md`; `.gitignore` entry for `/release/review/`.
- Facts from the 2026-11-14 delta export at the time of the run: all 32 pages pass exposure, metadata and caption; all 32 fail people (no `vis-<page>` decision recorded); no repository image of a flagged page carries Exif, XMP, ICC, IPTC or comment segments.

## Author decisions
- None new in this session. Open decision 7 in issue #207 (post, withhold, or remove from the public repository) remains the author's.

## Plan / next steps
- Suggestion (Claude): the author marks the sheet and saves the choices file; a later session records the choices as Studio `vis-<page>` decisions and, for any page marked remove, prepares the removal for the author to approve.

## Status
- Tooling landed via pull request; no page was decided, posted or removed.
