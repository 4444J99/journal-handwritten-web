# Profile text: template and limits check

Date: 2026-12-02 (America/New_York). Scheduled cloud worker run for issue #454.

## Produced

- `release/profile/profile.template.json` (`versforms.profile.v1`): empty `name`, `bio`, `links`
  (list of `{url, label}`), and `username` = `vers.forms` (already decided). Each field carries a
  `_doc` note on where Instagram uses it and its limit. No `category`: Instagram offers one only on
  professional accounts (secondary sources), noted in `docs/profile.md`. No profile text written.
- `tools/profile_check.py [FILE] [--json OUT]`: reads `release/profile/profile.json`; without it
  prints `no profile text yet` and exits 0. Reports facts only: name, username and bio length
  against 30 / 30 / 150 characters (UTF-16 count, code points shown when they differ), username
  characters, link count against 5, each link's address form (link-in-bio index from
  `tools/short_links.py`, the public site, or an address he entered; format only, no network), and
  `tools/public_guard.py`'s text rules on every line of the file. Exit 0 / 1 (breach or guard
  finding) / 2 (unreadable or not the schema).
- `tools/check.py`: a `profile:` report line; fails only on a limit breach, a guard finding or an
  unreadable file.
- Studio Waiting tab: `tools/author_waiting.py` `DECIDED_ASKS` adds "Profile Name, Bio and Links"
  (source: the 2026-12-01 decision in `docs/decisions.md`) with Copy command
  `python3 tools/profile_check.py`, Open profile.md and Open #253; reversible like the Left open
  items. `studio/waiting-list.mjs` labels the source `docs/decisions.md, <date>`.
- `docs/profile.md` (template, checks, limits with sources and their kind), linked from
  `docs/release-daily.md`; `docs/waiting.md` updated.
- Tests: `tests/test_profile_check.py`, `DecidedAsks` in `tests/test_author_waiting.py`, one test in
  `tests/test_waiting_list.mjs`.

Sources found for the limits (checked 2026-12-02): 5 links, primary (Meta Help Center, Meta One
link page article, read via the search index); bio 150, name 30, username 30, secondary only
(Buffer, Later, Bitly, NapoleonCat). Issue #453 is checking the facsimile limits against Meta's
documentation.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions:
- When #453 finds a primary source for the bio, name or username limits, update `LIMITS` in
  `tools/profile_check.py` and the table in `docs/profile.md` together.
- The author copies the template to `release/profile/profile.json`, fills it in and runs the check.

## Status

Issue #454 is closed by this record's pull request. `python3 tools/check.py` and
`python3 tools/ci_local.py` were run; results are in the pull request.
