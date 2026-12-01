# Facsimile: pages with copied passages held until the author clears each

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #409.

## Produced

- `tools/facsimile_post.py`: a page whose transcription holds a copied passage
  (`[[quoted passage: SOURCE; ..]]`) is held from `queue` until the author's Studio decision
  `quoted-<page>` is exactly `post`, read from `--db`; without an export every such page is held. The
  skip line names the sources only (`copied passage, held until the author clears it (SOURCE · ...)`).
  New `quoted` command lists every such page in notebook order with its sources, flag and decision.
  `page` builds a held page by hand with a note; `queue --rebuild-queue` reports `held:`.
- `tools/facsimile_batch.py`: `write` never takes a held page; `check` fails a row whose page is held
  (`--db` reads the author's decisions; without it every such row fails). `HANDOFF.md` names `--db`.
- `tools/notebook_map.py`: a `copied` column and count; `docs/notebooks/` regenerated.
- `tools/prosody.py`: `page_quoted_sources`, shared by the card, the hold and the map.
- `studio/index.html`: Decisions → "Pages with copied passages", one row per page with its sources
  and Post / Hold (nothing preselected), writing `quoted-<page>`; test in
  `tests/test_waiting_browser.mjs`. Added after the Codex review on the pull request.
- Docs: `docs/facsimile.md` ("Pages with copied passages", "Hand-off batch"), `docs/release-daily.md`.
- Tests: `tests/test_facsimile_quoted.py` (new); five queue tests and the notebook-map fixture moved
  their example page from `diary2` (now held) to `diary2a`, or record the clearance as a fixture.

On the repository's data, 26 pages hold a copied passage (2 of them also flagged); all 26 are held.
`diary2`, the next page in notebook order, is one of them. A 30-slot queue from 2026-12-02 at three a
day slates no page with a copied passage.

## Author decisions

None stated in this session. The hold follows his 2026-10-26 decision (copied passages need his review
before release) and #253 (the pages with copied passages are his to check).

## Plan / next steps

- Author: clear or keep each held page in Studio → Decisions → "Pages with copied passages"
  (`python3 tools/facsimile_post.py quoted --db EXPORT` lists them with his decisions from an export).

## Status

`python3 tools/check.py` OK; `python3 tools/ci_local.py` result in the pull request for #409.
