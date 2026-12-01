# Uncertain readings: one marking (JHW #280)

Cloud worker session for issue #280.

## Produced

- `docs/uncertain-readings.md`: the one marking (`[[?]]` illegible, `[[? reading]]` uncertain), the
  survey of every place the repository records one, how each surface shows it, and why the `u`
  notes are not converted.
- `tools/uncertain_readings.py`: grammar, `check` (wired into `tools/check.py` as the step
  `uncertain readings`) and `report` (per-piece counts on the current text).
- `studio/verify-flow.mjs`: the same grammar for the Studio and the readiness report; the Verify
  and Review editors refuse a malformed mark.
- Rendering made consistent: the Studio reads only `[[? x]]` as uncertain (as the reader does);
  the reader and the coordinates view name the uncertain reading for assistive technology; the
  edition says "an uncertain reading" instead of "a guessed reading".
- `tools/release_readiness.mjs`: `uncertain U illegible I` per piece (`review.uncertain`,
  `review.illegible` in `--json`).
- Tests: `tests/fixtures/uncertain-readings.json` shared by `tests/test_uncertain_readings.py`
  and `tests/test_uncertain_readings.mjs`.

- After merge (#297), the full gate found that a code comment added to `site/index.html` quoted
  the short-form markup, which is also the whole text of an unpublished line, so the release
  packet's leak check (`tools/post_poem.py` `leak_check`, run by `tests/test_release_packet.py`)
  failed. The comments in `site/index.html` and `site/reader-coords.js` no longer quote markup.
- Review of #297 (Codex) found two problems, both fixed before merge: problem messages echoed
  part of the line, and the short form `[[struck: ?]]` / `[[ins: ?]]` was missed by the counts and
  read differently by the reader and the Studio.

## Author decisions

None stated in this session. Relevant earlier statements: the transcription and the author's
corrections are part of the work (#207); alt text is uniform and generated from metadata (#207);
no READINGS line with an uncertain count on the card (docs/decisions.md, 2026-11-29).

## Plan / next steps

- Open for the author: whether the 312 machine `u` notes should become inline marks. It would
  rewrite about 300 machine readings and make every review of those lines stale, so it was not
  done (docs/uncertain-readings.md).

## Status

`python3 tools/check.py` OK; `tools/ci_local.py` compared against `main` in the pull request. No
reading, review or release record was changed.
