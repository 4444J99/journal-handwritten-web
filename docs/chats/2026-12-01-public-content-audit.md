# Public content audit

Date: 2026-12-01 (America/New_York). Scheduled vers.forms lane run (5h). Follows PR #214.

## Produced

- `tools/public_audit.py`: a read-only audit of what readers see. On the public site (a build
  directory, or the live site's `index.html` and `data/j.json` fetched with `--url`) it compares
  every published line with the reading the repository would publish now and sorts it as
  `author`, `superseded`, `unreviewed`, `differs` or `withheld`; it reports page reading notes,
  `prov.verified` against the line results, and the pieces on the site against
  `release/public.json`, and lists the reader-visible strings with `post_poem.audit_strings`.
  For facsimile packages it checks file hashes against the manifest, the card's fields, the
  caption (card + tags), the tags, the alt text (machine template from the card) and the gate
  report. It prints no poem text.
- `facsimile_post.CARD_FIELDS`: the card's fields per domain, held to `build_card()` by a test.
- Tests: `tests/test_public_audit.py` (synthetic lines; one real `diary1` package for the
  package checks). Usage in `docs/facsimile.md`.
- Outside the repository: the first report, against the live site and the 16 queued packages
  (all 22 public lines of p001 are the author's reading; every package clean; one finding:
  `release/public.json` is empty although p001 is live).

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: the author decides whether `release/public.json` should name p001. While it is
  empty, the next Edition post (`tools/post_poem.py`) rebuilds the public site without p001.
- Suggestion: run the audit after every Edition post and before each day's facsimile posts.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py --python <venv>` PASS (856 py tests, node, studio-cf, release-gate unchanged).
