# Edition dry-run refresh and current reel and audio option sheets, 2026-12-05

Date: 2026-12-05 (America/New_York). Scheduled vers.forms lane run (afternoon), after the morning
daily facsimile run (`2026-12-05-release-day-run.md`). No code change.

## Produced

All output is local state outside the repository (`STATE` = the vers.forms state folder). In the repository: this record.

- Posted sweep: no `POSTED` marker in any package folder since the morning run; `release/facsimile/posted.json` unchanged. Today's two packages and the 14 built ahead stand as the morning run left them.
- Edition dry-run for the pieces behind the facsimile queue (p003 to p017, pages `diary2a` to `diary11a`), `tools/edition_queue_report.py` on the 2026-12-05 Studio export: `STATE/edition-dry/2026-12-05/queue-report.txt`. Same gate results as the 2026-12-02 report: every piece fails only on author holds (gate (b) lines not confirmed, all; gate (a) unsorted, p011 to p017; shared scan needing `--accept-shared-scan`, p011 and p016). No tooling fault.
- Reel, audio and MIDI option sheet for `vf-0001` (`diary1`) re-rendered with the current `tools/media_options.py` (`media-options/3`: movements A to E and V, three card placements, 15 and 30 s). The 2026-11-30 sheet was made by `media-options/1` (one 20 s length, no V or card placements). New sheet (36 reels, 7 loops, 3 stacks, 3 MIDI files): `STATE/options/2026-12-05/vf-0001/index.html`. None chosen.
- Reel and audio pairings for `vf-0001` (`tools/reel_audio_pairs.py`, #255), which had not been rendered anywhere the author can open: 180 pairings from 18 reels, none failed to render: `STATE/pairs/2026-12-05/vf-0001/index.html`. None chosen.

## Author decisions

None stated in this session.

## Plan / next steps

- The author posts today's packages; a `POSTED` file in a package folder (or the author's word) is recorded by the next run, which moves the queue.
- Suggestion: the option sheets use `diary1` only, the one page whose lines the author has verified; the reel and audio timing come from line, word and syllable measurements, which on the other queued pages still rest on unconfirmed readings.
- Still the author's: which reel options, card placement, length, tempo and audio pairing go further (`docs/decisions.md`, "Left open").

## Status

Nothing posted, no line confirmed, no piece sorted, nothing chosen.
