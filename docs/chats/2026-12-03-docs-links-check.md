# Docs link checker and chat-record completeness check

Date: 2026-12-03 (America/New_York). A scheduled cloud worker run for issue #499.

## Produced

- `tools/docs_links.py`, run by `tools/check.py` as the "docs links" step: every relative Markdown link and anchor (inline, image and reference-definition forms) in README.md, CLAUDE.md and docs/**/*.md must resolve to an existing path and, for a Markdown target, to a heading (GitHub slugs, `-1` suffix for repeated headings). External URLs are not fetched; fenced code and inline code are skipped.
- Chat-record check: each `docs/chats/*.md` except README, PROCESS and PROMPTS must be named `YYYY-MM-DD-slug.md` with a real date, have a row in `docs/chats/README.md` that links to it, and carry Produced, Author decisions, Plan / next steps and Status (a qualifier after the name is accepted). A README row linking to a missing record is reported.
- `tools/docs_links_allow.txt`: the legitimate exceptions, one per line with a reason; a stale entry is itself reported. 27 older backfilled records without a Status section, and the notebook-export master index, are listed.
- Fixed on first run: `docs/plan.md` link to `font-fillin.md`, `docs/share.md` anchor to the treatment 9 heading, the "Plan / open" heading in the T07 record, and a Plan / next steps section in three D1 records.
- `tests/test_docs_links.py`: broken-link and missing-row fixtures, anchors, code and external skips, record sections and names, allowlist, and that the repository passes.

## Author decisions

- None in this session. The ask is issue #499.

## Plan / next steps

- Suggestion: add a Status section to the listed backfilled records when they are next edited, and remove their allowlist lines.

## Status

- `python3 tools/check.py` passes; results of the test suites are in the pull request.

## Review round 3 (2026-12-04)

Cloud worker. Codex and CodeRabbit kept finding edge cases of the regex-based masking, so fences, HTML comments and inline code are now blanked in one left-to-right scan (`mask` in `tools/docs_links.py`) that every check reads. Fixed with a test each in `tests/test_docs_links.py` (`ReviewRegressions`): comment marker inside inline code, fence inside a comment, backtick info strings, fences in block quotes, escaped link openers, character references (destinations and heading slugs), footnote definitions, definitions with the destination on the next line, first definition wins, commented headings, anchors and rows, and a table required before a row counts. Merged main; the checker found three records on main without a README row, which now have one.

## Landing & review round 4 (2026-12-04)

Local Antigravity queue worker for issue #545. Merged `origin/main` into PR #510, regenerated `docs/tools.md` via `tools/tools_index.py`, consolidated `docs/chats/README.md` (moving the four rows appended below the Launch list on `main` into the main table and dropping the three shorter duplicates from the PR branch), and adjusted `docs/chats/2026-12-03-fix-pr-510-review.md` so `docs-paths` does not misread the branch name or syntax example as repository paths. Fixed all three open Codex P2 findings on `b668738` in `tools/docs_links.py` with regression tests in `tests/test_docs_links.py`: stop quoted fences when their blockquote container ends, require fewer than 4 spaces of container-relative indentation on closing fences, and resolve reference-style links against document definitions when generating heading slugs.

## Landing & review round 5 (2026-12-04)

Local Antigravity queue worker for issue #545. Merged `origin/main` into PR #510 via `tools/sync_generated.py` and refactored `tools/docs_links.py` around a unified CommonMark/GFM block scanner to resolve all remaining Codex P2 and CodeRabbit findings: reference definitions in blockquotes and multiline labels; raw HTML block exclusion while preserving explicit anchors; headings inside list items, tab-indented code excluded from headings/sections, indented code inside blockquotes and list items, fences starting list items; block-scoped inline code; GFM tables terminating at interrupting blocks; autolink text and CommonMark underscore emphasis in heading slugs; full multiline Setext headings; `--changed` selecting `docs-links` when a linked target changes in `tools/check.py`; and the 27-record count above.
