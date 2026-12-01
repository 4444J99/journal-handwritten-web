# Cadence options (JHW #420)

Cloud worker session for issue #420: an option sheet for the posting cadence of the facsimile
sets, none chosen.

## Produced

- `tools/cadence_options.py`: writes `cadence-options.html` and `cadence-options.json` to `--out DIR`
  with the next `--sets N` (default 4) sets of three under options A to D (A one set a day at
  09:00 / 12:00 / 15:00; B one post every three hours; C one set every other day; D one set a
  week), each post's date, wall-clock time and UTC offset (America/New_York), `vf-NNNN` and page
  id, the day the last shown set ends, and the days the whole current queue would take. Options
  are rows of one `OPTIONS` table. `--start` (default tomorrow, America/New_York); a bad date
  exits 2. Output refused under `site/`, `studio/`, `studio-cf/` and `release/facsimile/`.
- The queue order comes from `facsimile_post.before_gate` (added by #427 for the same purpose),
  the test `queue` itself applies to each page; this branch first extracted its own `slate_order`
  and dropped it on rebase in favour of `before_gate`.
- `tests/test_cadence_options.py`; "Cadence options" in `docs/facsimile.md` and `docs/release-daily.md`.

## Author decisions

None stated in this session. The issue cites `docs/decisions.md` Left open 7 (cadence and start
undecided; 09:00 / 12:00 / 15:00 not confirmed, #253) and #207 (options before choosing).

## Plan / next steps

- [author] State a cadence and a start; #411 then carries the times into the hand-off batch.

## Status

Tool, tests and docs in the pull request for #420. No cadence chosen; nothing written to
`release/facsimile/`.
