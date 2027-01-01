# Edition dry-run behind the facsimile queue, 2026-12-29

Date: 2026-12-29 (America/New_York). Scheduled vers.forms lane run (afternoon), after the morning
daily facsimile run (`2026-12-29-release-day-run.md`). No code change.

## Produced

All output is local state outside the repository (`STATE` = the vers.forms state folder). In the repository: this record.

- Public profile readback at 13:05 ET: 75 posts; newest grid link is still the December 26 `vf-0077` receipt. No later public post was confirmed, so `release/facsimile/posted.json` was left unchanged.
- Posted sweep: no new `POSTED` marker. Dry-run of `tools/release_day.py` kept today's packages `vf-0078` (`diary41`) and `vf-0079` (`diary41a`) and the 14 ahead through `vf-0093`. Posting log: OK. Held: `vf-0046` and `vf-0047` on the exposure check.
- Fresh Studio export (read-only D1 dump): `STATE/exports/studio-db-2026-12-29` (76 documents; same collection counts as the 2026-12-22 export).
- Edition dry-run for the transcribed pages among the 14 built ahead (`diary42` to `diary46a`, `diary48`, `diary48a`), `tools/edition_queue_report.py` on that export: `STATE/edition-dry/2026-12-29/queue-report.txt`. Pieces `p007`, `p068`, `p072`–`p090` as mapped from those pages. Every piece fails only on author holds: gate (a) unsorted (except `p007`, already in Series), gate (b) lines not confirmed, and shared-scan stops where a page holds more than one piece or other lines. `diary41`, `diary41a`, `diary47` and `diary47a` have no piece in `site/data/j.json`, so they were not dry-run. No tooling fault.
- Reel and audio option sheets were not extended: the author said posts only for now (2026-12-01, #253). Muse package files were not opened for writing.

## Author decisions

None stated in this session.

## Plan / next steps

- The author posts today's packages; a `POSTED` file in a package folder is swept automatically by the next run, while an author's confirmation or verified public receipt without a `POSTED` marker must be recorded manually with `python3 tools/facsimile_post.py posted --page P --date D` (see `docs/release-daily.md`), which moves the queue.
- Suggestion: Edition posts for these pages wait on the author's line confirmation, sort, and shared-scan acceptance in the Studio.

## Status

Nothing posted, no line confirmed, no piece sorted, nothing chosen. The facsimile queue stands 14 deep.
