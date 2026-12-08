# Typeset edition

The publication version that sits beside the facsimile (issue #220; author, #207: "we'd want a
publication version"). One static page per piece, `site/edition/<piece>.html`, built by
`tools/build_edition.py` from the same data the reader uses.

```
python3 tools/build_edition.py               # dry run: which pieces get an edition
python3 tools/build_edition.py --verbose     # ... and, for every other piece, the first reason it gets none
python3 tools/build_edition.py --write       # write site/edition/, remove pages that no longer qualify
python3 tools/build_edition.py --check       # exit 1 when site/edition/ differs from a fresh build
python3 tools/check.py --write               # then refresh the manifest shards (site/ is checksummed)
```

## Which pieces get an edition

A piece gets an edition only when all of these hold; otherwise it gets no page at all (never a
partial one):

| Rule | Source |
|---|---|
| The reader does not withhold it: its pool is `series`, or it is unsorted | `site/data/pools.json` (the reader's `isWithheld`) |
| Its top version (`top`, the version the reader opens first) sits on notebook pages | `site/data/j.json` `pieces[].V` |
| Every line of every block of that version has an author review that still matches the line it was made against (`original` equals the line in `j.json`) | `source/canonical.json` `reviews.current` |
| Each review is `confirmed`, or `corrected` with the author's text | same |
| No block is a quotation block (`t: 4`, withheld) | `j.json` |
| No reading holds an unresolved mark: `[[?]]`, `[[? guess]]`, `[[quoted passage: ...]]` | the reading itself |

If the reader's accepted reading for a line (`j.json` `acceptedReadings`) differs from the
author's reviewed reading, the build refuses with exit 2 instead of choosing one.

On 2026-12-01 one piece qualifies: `p001` (top version `p001-diary1-0`, 22 of 22 lines confirmed).

## The page

- The text: a `confirmed` line prints as the line reads in `j.json`; a `corrected` line prints the
  author's text. One manuscript line is one edition line (`div.line`, `id` = the line id); one block
  is one stanza. Leading spaces are kept (`white-space: pre-wrap`); a line too long for the screen
  wraps with a hanging indent, so lineation stays readable. `[[struck: ...]]` prints as `<del>`,
  `[[ins: ...]]` as raised `<ins>`, as the reader's markup parser reads them. Nothing else is added:
  no heading, no title line, no note.
- Beneath it, hidden until tapped (`<details>`), with plain labels only:
  - `facsimile`: the page scan (`../img/i/<page>.jpg`, shown no larger than its pixel size) and a
    `reader` link to the page in the reader (`../index.html#read-<page>`).
  - `card`: the catalogue card of each page, `key  value` lines domain by domain, exactly as
    `tools/facsimile_post.py` `build_card` produces it for the caption. `entered` and `rev.date` are
    the page's current posting day in `release/facsimile/posted.json` (corrected, or its re-post
    day; `tools/release_list.py`), or `null` while the page is unposted or withdrawn (the
    edition build has no clock).
- `<title>` is `<piece> edition`; alt text is the machine template
  `scan of a handwritten notebook page, vf-NNNN`.
- Light and dark colour schemes follow the device. No scripts, no external fonts or requests; the
  serif stack is the device's own.
- Print (`@media print`): the text alone in black on white, 22 mm / 20 mm margins, stanzas kept
  whole; the facsimile and card are not printed. Printing to PDF from a browser gives a clean page
  (p001 fits one Letter or A4 page).

## Determinism and checks

The same inputs give the same bytes: no clock, no environment, no absolute paths. The pages are
content under `site/`, so the manifest shard `manifest/site/edition/<piece>.html.sha256` covers each. `tests/test_build_edition.py` (run by the
`py-tests` suite of `tools/ci_local.py`) holds:

- the committed `site/edition/` equals a fresh build (`--check`), and two builds are identical;
- the p001 page's lines and stanza sizes equal the version's lines in `j.json`;
- the only visible text outside the poem is the three labels and the card, and the card equals
  `build_card`'s output with exactly `facsimile_post.CARD_FIELDS`;
- refusals: a missing review, an unsettled review, a stale review, an unresolved mark, a
  withheld pool, a quotation block; a disagreeing accepted reading raises;
- a correction with struck and inserted words renders as `<del>` / `<ins>`;
- `--write` removes a page that no longer qualifies.

When reviews or readings change (a new verified piece, a correction), run `--write` and then
`tools/check.py --write`; the test fails until the pages match the data.

## Readiness of every piece

`tools/edition_readiness.py` reports, for all 126 pieces, where each stands against the Edition gates
of `tools/post_poem.py` (issue #276). Read-only; it changes nothing in the repository, sorts nothing
and confirms nothing.

```
python3 tools/edition_readiness.py                          # text report on stdout
python3 tools/edition_readiness.py --out edition-readiness  # ... plus readiness.txt and index.html there
python3 tools/edition_readiness.py --db exports/<one export> --pieces p001 p002
```

Per piece, sorted nearest to publishable first (fewest open gates, Series before unsorted, fewest
lines left; Reserve and Archive last):

| Column | Meaning |
|---|---|
| `pool` | gate (a): `series`, `unsorted` (no release document), `reserve`, `archive`, or `unknown` (a value the studio never writes) |
| `verified` | gate (b): lines `confirmed`, or `corrected` with text, out of the piece's lines (every version, as `post_poem.py` counts them) |
| `stale` | reviews made against a line that has since changed (a hard stop in `post_poem.py`) |
| `batch` | gate (c): in a filed or registered batch, or the standing `gruw-policy` decision `skip` (`yes: policy skip`) |
| `shared scan` | `stop: <ids>`: pieces not in Series whose writing is in the same scan; `needs accept: <ids>`: Series pieces or other lines the author must accept with `--accept-shared-scan`; `clear` |
| `edition page` | `site/edition/<piece>.html` exists |
| `next` | the one action that would move the piece forward, in the order `post_poem.py` checks |

Which export: each collection comes from the newest export in `exports/` (by the date in the folder
name) that holds it, and the report's header names the export for each collection; `--db` reads one
export only. The exports committed here are partial snapshots, so a fresh full export
(`studio-cf/export_db.py`) gives the current picture. The page and the text name unpublished pages,
so `--out` must be outside the repository or the git-ignored `edition-readiness/`. No poem text is
in either: every field is an id, a count, a pool or a gate detail. Tests: `tests/test_edition_readiness.py`
(fixture exports made at test time).

## Not in scope

`tools/build_public.py` copies only what the release list names, so `site/edition/` does not reach
the public site through it; `release/public.json` is unchanged. The reader reaches the edition through
its facsimile view (Menu → Pages → Facsimile → reading), from `site/data/cards.json`, which `--write`
and `--check` also cover; see `docs/integration/reader-facsimile.md` (#251).

## Pipeline drill

`tools/edition_pipeline_drill.py` (#738) proves the public-build auditors compose across incremental
releases, offline, on a synthetic repository in a temporary folder (no poem text; `release/public.json`
and the public clone are never read or written). It builds one piece, then two, then tries a rebuild
without the first against the second build with the no-drop guard (`--no-drop-against`, refused unless
`--allow-remove` names it), checks the Coordinates module and that no private text ships, runs
`asset_graph_check`, `origin_audit`, `feed_validate`, `image_metadata_audit`, `public_headers` and
`third_party` over each build, and injects seven regressions that each auditor must catch. `--json`
prints one deterministic report. Tests: `tests/test_edition_pipeline_drill.py`.

## Typeset post

The typeset post is a separate post type with its own look (#253, decision 6); its look is the
author's to choose. `tools/typeset_post_options.py` renders option samples from the same edition text,
none chosen: see [`typeset-post.md`](typeset-post.md).
