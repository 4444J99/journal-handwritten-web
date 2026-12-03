# Daily facsimile run, 2026-12-03

Date: 2026-12-03 (America/New_York). Scheduled vers.forms lane run (operator page
`docs/release-daily.md`).

## Produced

The packages are local state outside the repository. In the repository: this record only.

- A current Studio export from the production database (`studio-cf/export_db.py --from-json`,
  read-only query): 76 documents, 0 rejects. The dump differs from 2026-12-02 only in the query
  timing fields.
- `tools/release_day.py --today 2026-12-03 --per-day 2 --write`: the posted sweep found no
  `POSTED` marker (`posted.json` still names only `diary1`, 2026-11-30), so the queue slipped one
  day: 16 packages rebuilt, every `gate.txt` four `PASS`, every `limits.txt` seven `PASS`. Today:
  `vf-0003` (`diary2a`) and `vf-0004` (`diary3`). Held: `vf-0002` (`diary2`, copied passage until
  the author clears it) and `vf-0007` (`diary4a`, flagged page). The 2026-12-02 folders moved to
  `_superseded/2026-12-03/` (nothing deleted). Edition, search index and notebook map up to date;
  posting log OK; no hand-off batch folder.
- Determinism: the rebuilt slide and alt text for `vf-0003` are byte-identical to the 2026-12-02
  build; the caption differs only in the card's `entered` and `rev.date` fields (the build date).
- `tools/public_audit.py --url` against the live reader: 16 packages with no findings; three
  findings on the live site. The live build predates the current reader template: an audit of the
  repository's own `site/` build shows neither the alt-text finding nor the empty source-line
  finding, so both clear at the next Edition post. The third is the known one: `p001` is live but
  `release/public.json` is empty (left for the author, as before).

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions:
- The live reader picks up the fixed alt text and source line at the next Edition post
  (`tools/post_poem.py`), which still waits on the author's line confirmations.

## Status

Nothing posted, no line confirmed, no piece sorted. `python3 tools/check.py` and
`python3 tools/ci_local.py` were run; results are in the pull request.
