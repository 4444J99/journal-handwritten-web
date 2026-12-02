# Codex merged-review sweep, part 1 (2026-12-02)

Unattended workforce session, issue #467.

## Produced
- Audited every Codex review comment on merged pull requests #229, #233, #260, #261, #262, #265, #266, #267, #271 and #272 against the current tree.
- Added regressions and completed the remaining accessibility, release procedure, external-input provenance, posting-log, sample provenance, Studio publication, deposit validation and discourse-validation fixes.

### Merge with main (issue #479, cloud worker, Claude)

- Merged origin/main into the branch. The conflict in `docs/chats/README.md` kept both rows.
- The gate failed on the branch before the merge: 17 studio-cf node tests. Since the branch, the publish compiler adds `data/cards.json` and `reader-facsimile.mjs` to a candidate, but the static pre-render (`studio-cf/prerender_release.mjs`) refused both paths as `unsafe_path`. The browser publish path also refused the extra generated file (`unapproved_file_list`). Fixed: the pre-render allows the same paths as the R2 reader (`lib/public-reader.js`), and `.mjs` is typed as JavaScript. The server path's asset check (`lib/publish-api.js`) accepts `reader-facsimile.mjs`. The compiler writes `data/cards.json` only when the source carries cards: `prepare_publish.py` does, and the browser catalogue does not, so a browser publication has no cards.
- After the merge, main's `tests/test_flagged_review.py` (#461) expected a flagged page ruled public (`vis-diary19`) to stay held. The branch's `facsimile_post.before_gate` lifts that hold once the page is ruled public, as `facsimile_gate.check_people` does, so the test now expects only diary37 (held for its copied passage).

## Author decisions
- None new in this session.

## Plan / next steps
- None. The pull-request record lists each review finding and its disposition.

## Status
- Complete; the repository gates pass.
