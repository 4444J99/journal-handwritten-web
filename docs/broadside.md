# Broadside

A printable single sheet of a released piece (issue #343): the facsimile beside or above the typeset
text, and the catalogue card as the colophon, on US Letter and on A4. Built by `tools/broadside.py`
from the reader's own data.

```
python3 tools/broadside.py                     # dry run: which pieces get a broadside
python3 tools/broadside.py --write             # write site/broadside/, remove sheets no longer released
python3 tools/broadside.py --check             # exit 1 when site/broadside/ differs from a fresh build
python3 tools/broadside.py --piece p001        # only these pieces; each must be released (else exit 3)
python3 tools/broadside.py --out DIR           # write elsewhere (image links follow DIR; see below)
python3 tools/broadside.py --release FILE      # another release list (default release/public.json)
python3 tools/check.py --write                 # after --write: refresh the manifest shards (site/ is checksummed)
```

Open a sheet in a browser and print it (or print to PDF). The sheet sets its own paper size and
margins (`@page`), so choose the matching paper and leave scaling at 100% / "default".

## Which pieces

Only released pieces: those named in `release/public.json`, the list `tools/build_public.py`
publishes from. A piece not in it is refused (`--piece`: exit 3, `build(..., pieces=)`: `Refused`).
A release list that is missing, has no `pieces` field, or names a piece the reader data does not
hold, or a released piece whose top version
is not on a notebook page (so has no facsimile), is refused with exit 2. The list is empty on
2026-12-01, so `--write` writes nothing and `site/broadside/` does not exist yet. A release list that
is not valid JSON is refused the same way (exit 2, `not valid JSON` with the line and column, no
traceback).

Images: a sheet in `site/broadside/` links its scans as `../img/p/<page>.jpg`. With `--out DIR` the
link is the relative path from DIR to `<root>/site/img/p/` (`img_base()`), so the facsimiles still
load wherever the sheets are written on the same drive. The path is always relative, never absolute, and
URL-encoded (a space is `%20`). An output directory on another drive (Windows) has no relative path
to the scans and is refused with exit 2 (#401).

## The sheet

Two files per piece: `site/broadside/<piece>-letter.html` (215.9 × 279.4 mm) and
`<piece>-a4.html` (210 × 297 mm). Margins 18 mm top and bottom, 16 mm at the sides.

| Part | Source |
|---|---|
| Facsimile | `site/img/p/<page>.jpg` of every page of the piece's top version (the version the reader opens first, `top` in `site/data/j.json`) |
| Text | every line of that version as the reader shows it: the accepted reading (`j.json` `acceptedReadings`) where one is recorded, else the line in `j.json` |
| Colophon | the catalogue card of each page, row for row as `tools/facsimile_post.py` `build_card` makes it (the same card the typeset edition shows) |

**Size of the facsimile.** At its true size or smaller, never enlarged. True size is the notebook
page's own size: the page's crop box on its flatbed spread (`source/canonical.json` `reader.sp.cb`,
the card's `frame.page`) at the set's recorded scan resolution (`release/facsimile/set-C.json`
`scan_provenance.resolution`, 300 dpi). For a page with no crop box (diary25, diary25a) it is the
reader scan's own pixels at 96 to the inch. Each image carries `data-true` (true size, mm),
`data-mm` (printed size, mm) and `data-basis` (`paper` or `pixels`).

**Layout.** Chosen so every manuscript line prints on one row (`plan()`). A single portrait page:
the facsimile in a left column (56% of the printable width), the text beside it, when the longest
line fits that column. Otherwise, and for a landscape page or a version on two or more pages: the
facsimiles side by side across the printable width, up to 60% of the printable height, the text
below them at full width (in two columns when it runs past 30 lines including stanza gaps and its
longest line fits half the width). The text is set at the largest of 10.5, 10, 9.5, 9, 8.5 and 8 pt
at which the longest line fits. A line's width is estimated generously from its visible characters
(0.52 em each), its illegible gaps and its indent; a line wider than the full width even at 8 pt
would continue on a second row under a 2 em hanging indent and the sheet is marked
`data-fits="no"`. On 2026-12-01 every piece fits at 10.5 pt on both papers (124 beside or below in
one column, 2 in two columns), and Chromium sets each line of the widest pieces on one row. The card's seven domains sit in four columns at
the foot. A long poem continues onto a second sheet, each stanza kept whole where it fits on one.

**Text.** One manuscript line is one printed line (an empty one keeps a row's height, as in the reader), one block one stanza; indentation follows the
reader (0.3 em per leading space). Struck words print as `<del>`, inserted words as raised `<ins>`.
Uncertain readings keep their marking exactly as the reader draws it
([uncertain-readings.md](uncertain-readings.md)): `[[?]]` (and `[[struck: ?]]`, `[[ins: ?]]`) is a
dotted gap named `illegible` for assistive technology; `[[? reading]]` is the reading with a dotted
underline described as `uncertain reading`. A quoted passage (another author's words) prints as a
short rule, as in the reader, never as text.

Nothing is added: no heading, no title line, no label, no note. The visible text is the poem and
the card. `<title>` is `<piece> <paper>`; alt text is the machine template
`scan of a handwritten notebook page, vf-NNNN`. No scripts, no external fonts or requests.

## Determinism and checks

The same inputs give the same bytes: no clock, no environment, no absolute paths; every
dimension is computed in millimetres by the build. `tests/test_broadside.py` (the `py-tests`
suite of `tools/ci_local.py`) builds sheets for a test release list (p016, p020, p023) without
touching `release/public.json` and holds:

- two sheets per released piece, identical across builds;
- each paper's `@page` size and margins, and its sheet width;
- every facsimile no larger than its true size and inside the printable area; a small page
  (p023) prints at exactly its true size; true size from the crop box at 300 dpi, and the pixel
  fallback;
- the text's line ids and words equal the reader's lines of the top version;
- the counts of `illegible` and `uncertain reading` marks equal the marks in the text;
- the colophon equals `build_card`'s rows, and no other visible text;
- every piece's longest line fits its column at the chosen size; a too-long line moves the
  facsimile above, then shrinks the text, then is marked `data-fits="no"`; in Chromium (when
  node and Playwright are installed, else the test skips) the six widest pieces print every line on
  one row at each paper's printable width;
- refusals: an unreleased piece (`Refused`, exit 3), an unknown piece in the release list
  (exit 2), a missing, malformed or non-JSON release list (exit 2, no traceback, no sheet removed; `{"pieces": []}` is
  valid and removes them all), a released piece with no notebook facsimile; `--write` removes sheets no longer
  released, and the committed `site/broadside/` equals a fresh build (`--check`);
- `--out` in another directory: every image resolves to the scan in `site/img/p/`, by a relative path.

When the release list changes, run `--write` and then `python3 tools/check.py --write`.

## Not in scope

`tools/build_public.py` does not copy `site/broadside/` into the public site; publishing the
sheets there is a separate decision. The sheet carries no QR code, link or address.
