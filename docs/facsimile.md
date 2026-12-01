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
