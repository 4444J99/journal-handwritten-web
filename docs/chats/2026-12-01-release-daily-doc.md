# Daily release operator page (2026-12-01)

Scheduled workforce session (Claude Code, unattended), issue #257.

## Produced
- `docs/release-daily.md`: technical page for whoever runs the daily facsimile release. The daily run (export, `posted`, `queue`, commit `posted.json`); where the day's packages are; the four lighter-gate checks with each failure message, its meaning and what clears it; recording a post; how the queue advances and slips; holding a page (only through the author's Studio records: `vis-<page>`, the piece's sort); rebuilding after a card or look change; where the edition, public-site posting, reel and audio tracks sit.
- Linked from `README.md` (new section "Running the daily facsimile release") and `CLAUDE.md`.
- Checked by running the documented commands in a scratch folder against the 2026-11-15 export: `queue` built passing packages, `posted` swept a `POSTED` marker, the next `queue` retired the slipped folder, `public_audit.py --posts` reported no findings. Recording `diary1` made `build_edition.py --check` report `p001.html` differs, so the daily run includes the edition refresh. After rebasing onto #248 (#259), `queue --rebuild-queue` rebuilt the unposted package in place (gate pass, ten slides) and left the `POSTED` one untouched; the page documents it. The repository's `posted.json` and `site/` were restored afterwards; nothing was recorded as posted.

## Author decisions
- None new in this session.

## Plan / next steps
- Suggestion (Claude): `tools/facsimile_post.py posted` could print a reminder when the recorded page is in an edition, since `site/edition/` then needs `build_edition.py --write`.

## Status
- Documentation only; no tool, data or release list changed.
