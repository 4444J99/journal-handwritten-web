# Edition dry-run tooling and restored p001 reviews

Scheduled vers.forms lane run (Cursor, 21h). Technical record only.

## Produced

- `tools/restore_missing_reviews.py`: compares two Studio exports and writes a
  restore pack of author `confirmed`/`corrected` review documents that the newer
  export lacks; stdout is ids and statuses only.
- `tools/edition_queue_report.py`: maps notebook pages to pieces and runs
  `post_poem.py --dry-run`, writing a gate-only report outside the repository.
- Tests: `tests/test_restore_missing_reviews.py`, `tests/test_edition_queue_report.py`.
- Docs: Edition-queue and restore section in `docs/posting.md`.
- Live D1: five author reviews for the related page of `p001` that were present
  in `exports/studio-db-2026-11-05` and missing from production were restored
  from that export (not re-confirmed by an agent). Fresh export:
  `/Volumes/Archive4T/Runtime/state/vers-forms/exports/studio-db-2026-11-30-restored`.
- `p001` Edition dry-run after restore: all three gates PASS; build and output
  checks PASS (scratch under
  `/Volumes/Archive4T/Runtime/state/vers-forms/edition-dry/`).

## Author decisions

None in this session. Standing decisions from issue #207 and the release board
still apply: facsimile posts on the lighter gate; Edition uses
`tools/post_poem.py` gates; agents never confirm or correct a line.

## Plan / next steps

- Suggestion: run `edition_queue_report.py` over the rest of the facsimile queue
  pieces as Studio verification lands; `p002`/`p011` still hit the shared-scan
  hard stop for non-poem co-residents (`--accept-shared-scan` when the author
  wants those pages on the site).
- Suggestion: keep option sheets building for later facsimile days without
  holding a post.

## Status

Tools and docs ready for review/merge. Facsimile queue unchanged (still 14 deep;
today's packages already built). Nothing posted; public site PR not opened.
