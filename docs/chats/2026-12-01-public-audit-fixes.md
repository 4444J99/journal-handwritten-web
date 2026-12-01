# Public audit fixes

Date: 2026-12-01 (America/New_York). Cloud worker run for issue #221. Follows PR #215.

## Produced

- Ran `tools/public_audit.py` against the live site (`index.html`, `data/j.json`) and against
  the 16 queued facsimile packages rebuilt outside the repository; then read the live page for
  links and reader-visible strings.
- Fixed in the reader template (`site/index.html`):
  - the About panel's scans source line printed an empty link, an empty commit and an empty path
    once the public build removes `prov.repo` / `commit` / `path`; it now prints only the parts
    that are present and omits the clause when none are;
  - image alt text is one template per kind of image, filled from the record: `Page <label>`,
    `Spread, page <label>` (was `Spread`) and `Photograph, version <n>` (was `Composite
    photograph`).
- `tools/public_audit.py` now reports any image alt outside those templates and an unguarded
  scans source line; `post_poem.audit_strings` reports the omitted clause instead of an empty one.
  Tests in `tests/test_public_audit.py` and `tests/test_post_poem.py`.
- After the fix, a dry-run public build of p001 audits with one finding (below); all 16 packages
  are clean.

## Author decisions

None stated in this session.

## Plan / next steps

- Needs the author (not decided here): `release/public.json` is empty although p001 is live on
  the site, so the next Edition post would rebuild the site without p001.
- Needs the author (listed, not judged): view names in aria labels such as "Spiral of time" and
  "Return to the constellation"; whether they are plain functional labels is the author's call.
- Suggestion: the live site keeps the old About line and alt text until the next Edition post
  rebuilds it from this template.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` result in the pull request.
