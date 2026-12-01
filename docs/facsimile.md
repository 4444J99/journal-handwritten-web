# Facsimile posts

Technical document. It contains no editorial content.

The author decided on 2026-11-29 (issue #207, "Author decisions") that release means the
**facsimile**: the scanned notebook page posted as an Instagram carousel with its catalogue
card, on a **lighter gate**, in notebook order from `diary1`, one to two a day. Line-by-line
verification and copyright filing gate the later typeset **Edition** (`tools/post_poem.py`,
`docs/posting.md`); they do not hold a facsimile. Reserve is dropped.

## Commands

```
python3 tools/facsimile_post.py page diary1 --date 2026-11-30 [--db EXPORT] [--out DIR]
python3 tools/facsimile_post.py queue --start 2026-11-30 --per-day 2 --count 16 [--db EXPORT] [--out-root DIR] [--json FILE]
```

`page` builds one package and exits 2 when the page fails the lighter gate. `queue` walks the
notebook order (`source/canonical.json` `order.pages`), skips pages already posted, skips the
visibility-flagged pages (held until the author rules on them) and any page that fails the
gate, and slates the rest `--per-day` (1 or 2) per day from `--start`. `--db` is a Studio
export (`studio-cf/export_db.py`) and is required for a passing gate: with it the gate reads the Studio sort and the
author's `vis-<page>` decisions, and the card's `confirmed` count comes from the live reviews.

Packages go to `release/posts/<date>/vf-NNNN/` by default (git-ignored: they are rebuilt, never
committed). A page counts as posted when `release/facsimile/posted.json` names it or its package
folder holds a file named `POSTED`.

After a post, record it in the release list the queue reads:

    python3 tools/facsimile_post.py posted --out-root DIR                     # sweep POSTED markers
    python3 tools/facsimile_post.py posted --page diary1 --date 2026-12-01    # the author's word

A marker's date is its own text when that is `YYYY-MM-DD`, else the day the file was made
(America/New_York). Existing entries are never overwritten; commit the changed `posted.json`.

Until something is posted the schedule slips a day at a time. Each `queue` run moves the
unposted packages it no longer slates (an earlier date for the same page, or past the new
count) to `<out-root>/_superseded/<start>/`, intact, so every page has one dated folder. A
folder holding `POSTED`, one for a page already in `posted.json`, or one the tool did not
build, is never moved; an existing archive is never overwritten (a repeat is `vf-NNNN-2`). A
`POSTED` marker in a retired folder still counts, for both `queue` and `posted`.

## The package

| File | What |
|---|---|
| `vf-NNNN_01.jpg` … | 1080 x 1080 slides. 01 is the full page; 02 and 03 are the halves cut at the block gap nearest the middle (a one-block page has none); then one card per domain: object, time, text, state |
| `caption.txt` | The catalogue card as `key  value` lines, domain by domain, then the tags |
| `alt.txt` | One line per slide, generated from the metadata alone, the same wording for every page |
| `tags.txt` | `#manuscript #handwriting #poetry #archive` (the record's proposal without `#versforms`) |
| `card.json` | The card record |
| `gate.txt` | The four-line gate report |
| `manifest.json` | sha256 of every file and input, the tool and Pillow versions; no paths outside the repository |

`vf-NNNN` is the page's 1-based position in notebook order (`diary1` = `vf-0001`, `diary62a` = `vf-0121`).

## Look (treatment 9)

From the 2026-11-29 record's v6 specification, on a square canvas: page slides have the
page itself, scaled to cover the square (never above true size), inverted, dimmed to 0.55 and
blurred (radius 6) as the backdrop (v6 enlarged the handwriting 3.2x; the author asked for no
enlargement past true size, so the backdrop is the whole page instead), and a hard red `rgb(214,52,40)` offset shadow (14 px; halves 22 px with an 8 px amber
or pink sliver). Card slides: flat grey `rgb(128,128,128)`, a black panel 900 px wide fitted to
the text, DejaVu Sans Mono 29 px (vendored in `tools/fonts/` with its licence), white text,
grey row numbers, a shared cyan shadow with an 8 px sliver per card. The page itself is the
repository scan `site/img/p/<page>.jpg` and is never scaled above its true size.

## Card values

Every value is metadata, a measurement or a set value in `release/facsimile/set-C.json` (the
2026-11-29 record's findings): `frame.page` from the page's crop box on its spread; `fixity` is
the first 16 hex digits of the sha256 of `site/img/p/<page>.jpg`; `scanned` is the file time where
the record gives one (`diary1`, `diary11` spreads) and otherwise the set's file date; words,
characters and lines use the author's corrections where a review holds one; syllables are
vowel-group counts (the card says so); `ink.cover` is the share of pixels darker than 120/255 in
the repository scan; `open` is the number of uncertain-reading notes; `meter` and `prosody` are
`null` until measured. `entered` and `rev.date` are the slated day given with `--date`, never the
clock, so the same inputs give the same bytes.

## The lighter gate (`tools/facsimile_gate.py`)

1. **exposure**: the slide image is this page's own crop (not a whole spread, not byte-identical to another page's scan), and no piece on the page is in Reserve, Archive or an unreadable pool in the Studio export.
   Without `--db` the exposure check fails.
2. **people**: the page is not visibility-flagged in `studio/data/review.json` unless the author's Studio decision `vis-<page>` is `public`; `private` fails. A record check, not a visual one.
3. **metadata**: every slide JPEG is parsed; Exif/XMP (APP1), ICC (APP2), IPTC (APP13), other APPn and comment segments fail it.
4. **caption**: byte-identical to the caption rendered from `card.json` and `tags.txt` as written to disk, `written` a year range or an estimate with a `written.basis` key, at most five tags, no `#versforms`, no URL, at most 2,200 characters.

Tests: `tests/test_facsimile_post.py` (builds `diary1` twice and compares every byte).

## Flagged pages (`tools/flagged_review.py`)

`studio/data/review.json` flags 32 pages for visibility with no recorded reasons, and the queue
holds them until the author rules (issue #207, open decision 7: post, withhold, or remove from the
public repository). This tool reports checkable facts and decides nothing.

    python3 tools/flagged_review.py report --db EXPORT [--date YYYY-MM-DD] [--pages A,B] [--json FILE]
    python3 tools/flagged_review.py sheet  --db EXPORT [--date YYYY-MM-DD] [--pages A,B] [--out FILE]

For each flagged page, in notebook order:

- **share**: the pieces and non-poem items written on the page (id and kind), the other pages
  each piece also appears on (and whether those are flagged), the facing page of the same spread
  and its pieces, and the flag keys naming the page or its spread (`vis-<page>`, `vis-<page>-spread`).
- **gate**: the four lighter-gate checks, from a real package built for the page into a temporary
  folder and deleted. `people` fails for every flagged page until the author's Studio decision
  `vis-<page>` is `public`; without `--db`, `exposure` fails (the Studio sort is not read).
- **files**: for `site/img/p`, `site/img/i`, `site/img/m` and `studio/img/thumbs`: pixel size,
  bytes, the first 16 hex digits of the sha256, and any Exif/XMP, ICC, IPTC, other APPn or comment
  segments; plus the image-lineage status of the archival original.
- the author's `vis-<page>` decision when the export holds one.

`sheet` writes one self-contained HTML file, by default `release/review/flagged-pages.html`
(git-ignored, `noindex`, no external requests, nothing links to it). It refuses to write under
`site/`, `studio/`, `studio-cf/`, `playground/` or `release/posts/`. One row per page: the
thumbnail (embedded), the facts, and three choices: post, withhold, remove from the public
repository. None is preselected. Marks are kept in that browser; **Save choices** downloads
`flagged-pages-choices.json` (`{"choices": {"<page>": "post" | "withhold" | "remove" | null}}`).
Acting on the choices (Studio `vis-<page>` decisions, removing files) is a separate, author-run step.

No poem text is read into the report or the sheet. Exit codes: 0 written, 3 inputs unreadable,
64 usage. Tests: `tests/test_flagged_review.py`.

## Auditing what readers see (`tools/public_audit.py`)

A read-only check of the author's rule that nothing a reader sees is AI-written creative or
interpretive text. It never corrects a line, changes a review or release list, or prints poem
text (lines are named `page-block-line` and counted).

    python3 tools/public_audit.py --db EXPORT --url https://versforms.pages.dev --workdir OUTSIDE_REPO/live \
        --posts OUTSIDE_REPO/posts --out OUTSIDE_REPO/public-audit.txt
    python3 tools/public_audit.py --db EXPORT --site BUILT_DIR      # a build_public.py / post_poem.py build

- Site: every published line is compared with the reading the repository would publish now
  (`author`, `superseded`, `unreviewed`, `differs`, `withheld`: a quotation block must keep its
  placeholder); a version carrying its own text (typeset, composite) is reported, not compared; page reading notes must be
  absent; `prov.verified` is checked against the line results; the pieces on the site are
  compared with `release/public.json`; reader-visible strings are listed with
  `post_poem.audit_strings` for the author to judge.
- Packages: file hashes against `manifest.json`, `card.json` fields exactly
  `facsimile_post.CARD_FIELDS`, caption = card + tags, tags = the set's list, alt text = the
  machine template filled from the card, four PASS lines in `gate.txt`. `_superseded/` is skipped.
  The card's `fixity` must be this repository's scan of the manifest's page. Other card values are
  not re-derived from the record: the audit catches edits after the build, and a package that is
  in doubt is rebuilt with `facsimile_post.py page` and compared byte for byte.

Exit codes: 0 no findings, 2 findings, 3 inputs unreadable, 64 usage. Tests: `tests/test_public_audit.py`.
