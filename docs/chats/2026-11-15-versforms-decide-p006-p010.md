# 2026-11-15 versforms decisions p006-p010

## Produced
- `docs/decisions/2026-11-15-versforms-decide-p006-p010.json`: Series orders 5-9 for p006-p010 with per-page evidence, posting-time shared-scan findings, and a per-line confidence record for all 76 lines of the five pages compared against the scans (58 high, 18 medium, 0 low; 11 lines have no recorded scan box).

## Author decisions
None in this session. The decisions are the orchestrator's, on the author's delegation, and reversible.

## Decisions
- p006 5, p007 6, p008 7, p009 8, p010 9, all pool series, by source page order (same rule as PR 159). Every page high confidence on the pool/order question.
- p009 is catalogued as a song lyric; kept in Series because the issue sorts p001-p010 and the scan shows the author's own drafting.
- Posting-time findings (checked by running `tools/post_poem.py` `spread_mates`/`shared_scan`): no spread stops for p006-p010, because the published scans are cropped to their own page; only `--include-versions` on p007 stops, on the notes page p088 (diary46a). Recommendation: publish p007's top version only unless the author approves.

## Status
Data-only PR. No D1 write in this PR (the write follows as its own PR), no deploy.

## Plan / next steps

- The D1 write for these decisions follows as its own pull request (see Status).
