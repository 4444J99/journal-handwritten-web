# Feeds: Atom feed and sitemap

Issue #281. `tools/feeds.py` writes two files into the public build, beside `index.html`:

| File | What it lists |
|---|---|
| `feed.xml` | Atom 1.0. One entry per released piece that has a recorded release date, newest first |
| `sitemap.xml` | sitemaps.org 0.9. One address per released piece, with `<lastmod>` when it has a release date |

## When they are written

`tools/build_public.py` calls `feeds.write()` on every non-empty build, after it has written
`data/j.json` and `data/cards.json`, so the two files always describe the build they sit in and
cannot go stale. An empty release list builds blank paper and no feed. To rewrite them for an
existing build directory: `python3 tools/feeds.py OUT_DIR [--base-url URL] [--root REPO]`.
`tools/prepare_release_packet.py` expects both files in a non-empty build.

## What goes in

Only what the public build already carries. Nothing is read from the private site data.

- **Pieces:** exactly the pieces in the build's `data/j.json`, in its order: the release list
  (`release/public.json`) as `build_public.py` applied it. A piece with a release date recorded
  anywhere but no place in the release list is not released and does not appear.
- **Address:** `<base>/#piece/<piece>/<version>`, the version the reader opens first (the piece's
  `top` in the public data). This is the address the registry (`site/data/ids.json`) gives the
  piece. The Atom entry id is `<base>/id/<permanent identifier>` (for example `/id/vf-p001`,
  [contracts/permanent-ids.md](contracts/permanent-ids.md)). It never changes, even if the reader
  address does. The entry title is the permanent identifier.
- **Release date:** the earliest of `published_on` in `release/schedule-log.json` and the `date`
  of a `production` exposure in `studio/data/poem-records.json`. Staging exposures do not count.
  Dates are calendar dates in `release/schedule.json` `_timezone` (America/New_York when unset),
  written as midnight in that zone. A malformed date stops the build.
- **Catalogue card:** for each page the piece's published versions sit on, the card rows from the
  build's `data/cards.json`. Two rows are narrowed so a shared page never names unreleased work:
  the text domain's `piece` keeps only released piece ids, and its `related` keeps only identifiers
  of published pages (`null` when nothing is left).

A released piece with no recorded release date is in the sitemap without `<lastmod>`. It is left
out of the feed, because an Atom entry needs a date. The build prints a note naming it. A feed with
no dated entry gives `1970-01-01T00:00:00+00:00` as its `<updated>`.

## Fixed values

- Base address: `https://versforms.pages.dev` (`feeds.BASE_URL`; `build(..., feed_base=...)` or
  `--base-url` to change it).
- Feed title `versforms`; author and rights from the README's "Rights" section.

The feed and sitemap contain no transcription text. Neither changes `noindex` ([noindex.md](noindex.md)):
the `_headers` rule covers both files.

## Note on fragment addresses

The reader is one page that is addressed by its hash. Crawlers may treat every `#piece/...` address
in the sitemap as the site root. Path addresses (`/id/<ID>`) would need the resolver and a filtered
registry in the public build, which that build does not ship yet (see permanent-ids.md, "Public build").

The short links and the link-in-bio index are made from the same records: [short-links.md](short-links.md).

## Validation (`tools/feed_validate.py`, JHW #694)

A broken feed fails silently in readers and search engines, so every build's `feed.xml` and
`sitemap.xml` are checked offline against the format rules: `python3 tools/feed_validate.py BUILD_DIR
[--base-url URL]`. Exit 0 is clean, 1 findings, 2 could not run.

- **Both:** well-formed XML, strict UTF-8.
- **Atom:** feed `id`, `title`, `updated`; an author on the feed or on every entry; a `link rel="self"`; each entry has `id`,
  `title`, `updated` and a link. Ids are absolute, unique and carry no query or fragment (an id with one cannot be stable). Every date
  is RFC 3339 with a zone. The feed's `updated` is the newest entry's. Every link is absolute and under the site origin.
- **Sitemap:** the sitemaps.org `urlset` namespace; at most 50,000 URLs and 50 MiB; each `loc` absolute, under the origin, at most
  2,048 characters, unique; `lastmod` a W3C datetime. A piece with no release date has no `lastmod` and passes.
- **Resolution:** each `loc` opens a built page, and a `#piece/<piece>/<version>` fragment names a piece and version in the build's `data/j.json`.
- **Unreleased:** no feed entry or `loc` names a piece outside `data/j.json`, the release list as `tools/build_public.py` applied it.
- **Stability:** `--fixture` builds `tests/fixtures/image-audit-release.json` twice and requires identical feed ids. It runs as the
  `feed-validate` suite of `tools/ci_local.py` and as its own job in `.github/workflows/suites.yml`.

`tests/test_feed_validate.py` breaks each rule one at a time over a clean fixture build (a dated piece and a piece with no release date).

Tests: `tests/test_feeds.py`, `tests/test_feed_validate.py`.
