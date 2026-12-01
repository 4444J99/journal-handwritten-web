# Separate identity: facsimile packages never name the music project (JHW #4)

Cloud worker session for issue #4 (exchange 02 of the 2026-10-24 release-methods chat).

## Produced

- `tools/facsimile_post.py`: `names_music_project()` (any letter case, Unicode-folded text,
  ASCII / UTF-16BE / UTF-16LE bytes; spelling shared with `tools/build_public.py` `OLD_NAME`).
  `build()` refuses, before writing anything, a caption, alt text, tags or `card.json` that would
  carry the name, and slides whose bytes would (their files are removed); an earlier package in the
  folder is left as it was. The refusal never repeats the name.
- `tools/public_audit.py --posts`: reports any package file that carries it.
- `release/facsimile/set-C.json`: `scan_provenance.archive` names the zip and its folder, not the
  source repository (which belongs to the music project); the field reaches `card.json` only.
- `docs/facsimile.md`: the rule, beside the card record table.
- `tests/test_facsimile_name_guard.py`.

## Author decisions

None stated in this session. The record's own (#4, 2026-10-24): this work is not the music project;
it gets its own account and existence, focused on writing and handwriting, mentioned from his
personal profile.

## Plan / next steps

- Already in place before this session: the public build (`tools/build_public.py`) and
  `tools/post_poem.py` refuse the name and rename the handwriting font for public output.
- Open for the author (docs/decisions.md, "Left open" 22): handles and a domain beyond the account
  `vers.forms`; claiming them and linking the account from his personal profile are his.
- Suggestion (Claude), not done: the source tree's `site/index.html` still names its typeface after
  the music project; it is renamed only in built output, by design of `build_public.py`.

## Status

`python3 tools/check.py` OK; `tools/ci_local.py` run before merge. No reading, review, release
record or post was changed.
