# Release packages: platform limits (JHW #278)

Cloud worker session for issue #278: prove each facsimile package fits Instagram's limits before
the author opens it.

## Produced

- `tools/facsimile_gate.py`: `check_limits` and its seven checks (`size`, `scale`, `caption`,
  `tags`, `slides`, `alt`, `metadata`), `limits_lines`, `limits_passed`, `limits_failures`. The
  metadata check reuses the gate's JPEG parser; slide size is read from the JPEG frame header.
  The author's four-check lighter gate is unchanged.
- `tools/facsimile_post.py` (tool `facsimile-post/3`): the build records each page slide's
  geometry (scan's true size, part drawn, size on the slide, backdrop size) in `manifest.json`
  `slides`, writes `limits.txt`, and sets `manifest.json` `limits`. `page` prints the limits and
  exits 2 with `limits FAIL  <check>: <detail>` on stderr; `queue` skips a page over a limit with
  the check named; `queue --rebuild-queue` reports it; new `limits DIR` re-checks a built package
  from its files, taking the scan's true size from the repository scan.
- `tools/posting_log.py`: a package with `"limits": "fail"` is held like a gate failure.
- `tools/public_audit.py`: requires `limits.txt` with every limit `PASS` and re-checks the files.
- `tests/test_facsimile_limits.py`: each limit failing on its own, the CLI exit codes and
  messages, queue/rebuild/posting-log/audit wiring, byte-identical rebuilds (two-block and
  one-block pages, and in place).
- Docs: `docs/facsimile.md` ("Platform limits"), `docs/release-daily.md`.

## Author decisions

None stated in this session. The issue text (#278) set the requirement.

## Plan / next steps

- Suggestion: building a package for `diary62a` with the test export
  (`exports/studio-db-delta-2026-11-14`) is refused because `source/prosody/diary62a.json` is stale
  against that export's reviews (`tools/check.py` reports no prosody problem against the
  repository). Seen while testing the queue over the whole order; left alone, outside #278.

## Status

`python3 tools/check.py` OK; `tools/ci_local.py` result in the pull request. No package was
posted, no line confirmed, no piece sorted; no poem text, photo or local path is committed.

Follow-up: `tests/test_facsimile_branches.py` (merged alongside #278) expected the page and
rebuild-queue output from before the limits report; its two assertions now expect the seven limit
lines and `limits pass`. No tool change.
