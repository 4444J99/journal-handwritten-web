# Facsimile post tooling and the release board (2026-11-30)

Scheduled vers.forms lane session (Claude Code, unattended).

## Produced
- `tools/facsimile_post.py`: builds a facsimile post package for a notebook page (square treatment-9 slides, card slides, caption = catalogue card, alt text, tags, card record, gate report, manifest) and a queue in notebook order. Deterministic.
- `tools/facsimile_gate.py`: the lighter four-check gate (exposure, people, metadata, caption).
- `tests/test_facsimile_post.py` (18 tests), `docs/facsimile.md`, `release/facsimile/set-C.json`, `release/facsimile/posted.json`, vendored `tools/fonts/DejaVuSansMono.ttf` with its licence.
- A fresh Studio export (read-only `wrangler d1 execute --remote`), kept outside the repository.
- Packages for the first 16 pages in notebook order, kept outside the repository, linked from the conductor's release board.

## Author decisions
- None new in this session. It implements the 2026-11-29 decisions recorded in issue #207.

## Plan / next steps
- Suggestions (Claude): square 1080 x 1080 slides; cover slide is the full page; the 32 flagged pages are held in the queue until the author rules on them; tags are the record's proposal without `#versforms`; card `scanned` uses the set's file date where no page file time is recorded.
- Next: record each post the author makes in `release/facsimile/posted.json`; prepare the Edition (post_poem dry runs) for the same pages behind the facsimile queue; reel and audio option sheets.

## Status
- Tooling landed via pull request; nothing posted anywhere.
