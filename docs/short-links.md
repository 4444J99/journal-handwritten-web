# Short links and the link-in-bio index

Issue #316. Each Instagram post needs one short address that opens that exact piece in the reader,
and the account needs one profile link. `tools/short_links.py` writes both into the public build:

| File | Address | What it is |
|---|---|---|
| `<short>/index.html` | `https://versforms.pages.dev/p001/` | one per released piece; sends the browser to the piece in the reader |
| `links/index.html` | `https://versforms.pages.dev/links/` | every released piece, newest release first; the profile link |

## When they are written

`tools/build_public.py` calls `short_links.write()` on every non-empty build, right after the feed
([feeds.md](feeds.md)), so the links always describe the build they sit in. An empty release list
writes none. To rewrite them for an existing build directory:
`python3 tools/short_links.py OUT_DIR [--base-url URL] [--root REPO]`.
`tools/prepare_release_packet.py` expects them in a non-empty build.

## What goes in

The same records as `feed.xml` (`feeds.entries`), so nothing appears that the public build does not
already carry:

- **Pieces:** exactly the pieces in the build's `data/j.json`: the release list
  (`release/public.json`) as the build applied it. A piece with a recorded date but no place in the
  release list is not released and has no link.
- **Short link:** the piece's permanent identifier without `vf-` (`vf-p001` gives `/p001/`). The
  identifier never changes ([contracts/permanent-ids.md](contracts/permanent-ids.md)), so a link
  printed under a post keeps working. The page goes on to `/#piece/<piece>/<version>`, the
  registry's address for the piece (the version the reader opens first), with a meta refresh and a
  plain link for browsers that do not follow it. A name that is not lower-case letters, digits
  and hyphens, or that is a name the build already uses (`data`, `img`, `links`, ...), stops the
  build. So does a short link that two pieces would share.
- **Order:** newest release date first (release dates as in [feeds.md](feeds.md)). Pieces released
  the same day keep the build's order, and pieces with no recorded date come last in the build's order.
- **Face of each row:** the small scan (`img/m/<page>.jpg`) of the first page of the version the
  reader opens first, if that scan is already in this build and the page is not visibility-flagged
  in `studio/data/review.json`. Otherwise the row shows the permanent identifier. No image is
  copied or made for the index. The image's alt text is the page card's own `alt`.
- **Text:** under each face, closed until tapped: the permanent identifier, the short link, the
  release date (`null` when none is recorded) and the catalogue-card rows as `feed.xml` carries them
  (the text domain's `piece` and `related` narrowed to released work).

Both pages carry the noindex robots tag, and the build's `_headers` covers them too
([noindex.md](noindex.md)). They contain no transcription text and no words other than the records'
own. The same inputs give the same bytes.

Tests: `tests/test_short_links.py`.
