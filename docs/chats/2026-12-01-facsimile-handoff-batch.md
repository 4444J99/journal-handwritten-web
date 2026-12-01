# Facsimile hand-off batch (JHW #253)

Cloud worker session for issue #253, decision 13 ("Hand-off test").

## Produced

- `tools/facsimile_batch.py`: `write` gathers the ready packages (built, unposted, gate and limits
  pass, unaltered) in slot order into one folder with the images, `manifest.json`, `manifest.csv`
  and `HANDOFF.md`, numbered in sets of three; `check` re-reads a batch from its files.
- `tests/test_facsimile_batch.py`.
- Docs: `docs/facsimile.md` ("Hand-off batch"), `docs/release-daily.md`.

## Author decisions

From #253: prepare the whole first set in one format so it can be checked as a batch and handed to
Meta's Muse agent to post on a schedule; release in sets of three.

## Plan / next steps

- Waiting on the author: posting times and cadence (`time` stays null), and the hand-off itself.

## Status

`python3 tools/check.py` OK. Nothing posted; no time set.
