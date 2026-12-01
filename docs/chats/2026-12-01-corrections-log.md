# Corrections log (JHW #279)

Cloud worker session for issue #279: the author's fixes to a transcription, recorded once and
carried everywhere.

## Produced

- `source/corrections/` (with a README; no entry): one append-only file per piece,
  `<pieceId>.json`. Each entry: `n`, `date`, `at` (UTC), `line`, `was`, `now`, `source`
  (`notebook`, `studio`, `message`, `recording`, with an optional short reference), `by: author`,
  `prev` (digest of the entry before it). Shape in `schemas/corrections-log.schema.json`.
- `tools/corrections.py`:
  - `validate`: closed shape, numbering, digest chain (append-only), line belongs to the piece,
    is transcribed and is not a quotation, one piece per line, the file's own layout.
  - `add`: appends one entry; `was` is filled from the reading shown, `now` only from the
    author's `--now`/`--now-file`. No command suggests a reading.
  - `apply`: writes each unapplied entry into `source/canonical.json` as an author review
    (corrected, or confirmed when it returns to the transcribed line) with the log as provenance,
    then rebuilds `site/data/j.json`, `studio/data/review.json`, `studio/data/notes-versions.json`,
    `source/prosody/<page>.json`, `site/edition/`, `site/data/cards.json`, `site/data/search.json`
    and, with `--db`, unposted facsimile packages (caption, alt text, card). Posted packages are
    never rebuilt. A reading changed outside the log is never overwritten. Idempotent.
  - `report`: per piece, every surface out of date with the log (source, reader, card,
    edition, search, package, Studio export), by line id and file; no line text is printed.
- `tools/facsimile_post.py`: `page_halves`, `package_texts`, `page_texts` factored out of
  `build` (same bytes) so a package's text files can be compared without building slides.
- `tools/check.py`: a `corrections` step (log valid, committed surfaces show its readings).
- `tests/test_corrections.py` (temporary copies, synthetic text only); `docs/corrections.md`;
  README and `docs/facsimile.md` pointers.

## Author decisions

None stated in this session. The issue text (#279) cites the author: the transcription is used
with uncertain readings marked and corrections logged as they arrive.

## Plan / next steps

- Suggestion: the five corrected reviews already in `source/canonical.json` (from the Studio,
  2026-10-25) stay as they are; the log starts with the author's next correction. Whether to
  record those five in the log is the author's call.
- Suggestion: uncertain-reading marking (#280) can name the log entry that settles a mark.

## Status

`python3 tools/check.py` OK; `tools/ci_local.py` result in the pull request. The log ships
empty; no correction was made or proposed; no poem text is in the log, tests, commit or PR.
