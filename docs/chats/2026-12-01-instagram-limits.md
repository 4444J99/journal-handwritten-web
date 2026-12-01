# Release packages fit Instagram's limits (2026-12-01)

Scheduled workforce session (Claude Code, unattended), issue #278.

## Produced
- `tools/facsimile_gate.py`: a fifth lighter-gate check, `limits`. It fails a package when a slide is not 1080 x 1080 (`size:`), a scan image was drawn above the scan's true size (`enlarged:`), there are more than 10 slides (`slides:`), the caption is over 2,200 characters (`caption:`) or carries more than 30 hashtags (`hashtags:`), or a slide has no alt text (`alt:`). Metadata stays check 3 and is reused, not duplicated. The detail names every part that failed.
- `tools/facsimile_post.py`: `page_slides` records, per page slide, each scan image drawn on it with its source and drawn size; `build` runs the check and writes the placements to `manifest.json` `placements`; `gate.txt` is five lines, so `page` exits 2 and `queue` skips a package that breaks a limit, naming the check. New `limits DIR...` command re-checks built packages (checks 3 and 5) and exits 2 on a FAIL.
- `tools/public_audit.py` requires the five-line report in check order; `tools/flagged_review.py` docstring updated.
- `tests/test_facsimile_limits.py`: each limit failing alone, the `page` and `limits` commands naming the failed check, the queue skip reason, the audit, and rebuilding `diary1` in place and into a fresh folder giving byte-identical files.
- Docs: `docs/facsimile.md`, `docs/release-daily.md`.

## Author decisions
- None new in this session.

## Plan / next steps
- Packages built before this change carry four gate lines and no placements; `queue --rebuild-queue` brings unposted ones up to date (nothing is posted yet).

## Status
- Gate run: `python3 tools/check.py` and `python3 tools/ci_local.py`; results in the pull request.
