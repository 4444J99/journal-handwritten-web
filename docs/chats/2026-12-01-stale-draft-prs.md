# Chat record — stale draft pull requests #195, #193, #192 (issue #228)

Date: 2026-12-01 (America/New_York)
Lane: vers.forms
Repo: 4444J99/journal-handwritten-web
Session: cloud worker (scheduled), https://claude.ai/code/session_015ajDsiu6sgDwhBicWVV14a

## Produced

- **#192** `docs/notebook-chat-01-variorum-coordinates`: already merged on 2026-11-30 (closeout record `2026-11-30-finish-pr-192-variorum-chat-record.md`, PR #210). Nothing to do.
- **#195** `post-poem-hardening-wip`: closed, content already on `main`. `main` was rewritten at #149, so the branch shares no merge base with it; checked file by file instead. All 17 tests added by the WIP commit `c78e903` (second push URL, two `remote.origin.url` values, environment-injected config, failed post-checkout hook, `GIT_DIR`, `GIT_INDEX_FILE`, follow-tags, mirror, clean filter, whole spread, straddling secret, unreadable release document, workdir that is a file, data without pieces, release list write failure, PR text ids, password redaction) are in `tests/test_post_poem.py` on `main`, and the release-document check from `15cad30` (`p0001.json`, `.DS_Store`) is in `tools/post_poem.py` on `main`. `tools/cdp_client.mjs` and `tests/test_cdp_client.mjs` are identical. The one branch test absent from `main` (`test_info_panel_sentences_from_prov_are_listed_as_warnings`) asserts behaviour `main` later changed on purpose (prov-derived info panel text is no longer printed as a warning). The branch's chat records and `docs/posting.md` are older versions of the files on `main`.
- **#193** `docs/notebook-export-index-20261122`: its one commit (master index and `PROVENANCE.md` for the 2026-11-22 notebook export) carried onto current `main` with authorship kept, then finished: links to the chat 02 to 05 files, whose branches were never pushed, replaced by plain names marked "not in the repository"; a dated "Repository state" section added (what is in the repository, where it merged, that issue #207 and `docs/plan.md` take precedence over the notebook's "locked" list, and that only `diary1` has author-verified lines, not 126 pages); the provenance ledger states which rows exist. In PR #243, not merged (see Status); #193 stays open until #243 merges.

## Author decisions

None. This session carried out issue #228; no author decision was requested or made.

## Plan / next steps (suggestions)

- Merge #243 and close #193; the `tools/ci_local.py` failures listed under Status are on `main` too and need their own fix.
- If chats 02 to 05 of the 2026-11-22 notebook export are wanted in the repository, they need a fresh export; their branches do not exist on GitHub.

## Status

Open — #192 already merged; #195 closed as superseded; #193 finished in PR #243, left unmerged. `tools/check.py` passes. `tools/ci_local.py` fails: py-tests (1, `test_actual_upload_tree_omits_optional_font_provenance_and_status`), node-tests (1, cdp handshake timeout test) and studio-cf-node (8 failed, 27 cancelled). An untouched `origin/main` worktree (`dc4d328`) fails the same way, so the failures are not from this docs-only change, but the issue's gate is not green, so the PR was not merged.
