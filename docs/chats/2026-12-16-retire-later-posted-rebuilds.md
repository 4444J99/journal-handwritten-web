# Chat record: retire-later-posted-rebuilds

Date: 2026-12-16 (America/New_York).

## Produced

- `tools/facsimile_post.py` `queue` now moves a later rebuild of a page already named in
  `release/facsimile/posted.json` into `_superseded/`. The folder must have no `POSTED`
  marker, must not be the folder recorded under `packages.<page>.dir`, and its manifest
  date must be after that page's first posting day. A package dated on or before the
  posting day stays. Page ids passed with no posting day still stay.
- `docs/facsimile.md` states that rule. Tests cover the move, the folders that stay, and
  the arguments `queue` passes into `retire_stale`.
- The 2026-12-16 daily run had left 23 posting-log `rebuilt:` findings for live folders
  dated after those pages were posted. This run moved those 23 folders into
  `_superseded/2026-12-16/` on the local package root. The posting log for that root
  then reported no findings. Nothing was deleted.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: the next `queue` run against the local package root retires those later
  folders and the posting log for that root should then pass. Nothing is posted by this change.

## Status

Change ready for review. Nothing posted, no line confirmed, no piece sorted.
