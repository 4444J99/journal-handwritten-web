# Short links and the link-in-bio index (JHW #316)

Cloud worker session for issue #316: one short address per released piece that opens it in the
reader, and one index page of released pieces to use as the account's profile link.

## Produced

- `tools/short_links.py`: `write()` puts `<short>/index.html` for each released piece into a public
  build (`vf-p001` gives `/p001/`; it sends the browser to the piece's registry address
  `/#piece/<piece>/<version>`), plus `links/index.html`, which lists the released pieces newest
  first. The face of each row is the build's own small scan of the piece's first page when that
  scan is in the build and the page is not visibility-flagged; otherwise it is the identifier. The
  card fields, short link and release date stay closed until tapped. It refuses a short name that
  is malformed, reserved or shared. A CLI rewrites the files for an existing build.
- `tools/build_public.py`: calls it after the feed on every non-empty build and returns `links`.
  `tools/prepare_release_packet.py` expects the new files.
- `tests/test_short_links.py`: only released pieces get a link or a row (unreleased, dated but
  unreleased, and flagged fixtures); the stable address; the newest-first order; the narrowed card
  fields; thumbnails only from a published, unflagged scan; identical bytes from identical input;
  rebuilds; the empty release; the base URL; the packet's file list; the CLI; escaping.
- Docs: `docs/short-links.md`, plus pointers in `README.md` and `docs/feeds.md`.

## Author decisions

None stated in this session. The issue text (#316) set the requirement.

## Plan / next steps

- Suggestion: the issue's "thumbnail only where already published" is read as "the scan is already
  in the public build and its page is not visibility-flagged". If the author meant "posted to
  Instagram" (`release/facsimile/posted.json`), that is a one-line change in
  `short_links.records`.

## Status

`python3 tools/check.py` OK; `tools/ci_local.py` result in the pull request. The release list is
empty, so the live build has no links yet. No line confirmed or corrected, no piece sorted; no poem
text, photo or local path committed.
