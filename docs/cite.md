# Cite

Issue #394. The reader has a **Cite** control. It gives a copyable reference for a released piece:
the version in view, or a line or sub-word span selected in Coordinates. The reference is built
from metadata only, and there are no titles. Every word in it is one of the record's own values
or a fixed functional label.

## What a reference holds

| Part | From |
|---|---|
| Author credit | the recorded credit: the Studio's credit field (`studio/notes.html`), the value `tools/public_guard.py` checks every credit against. `tools/feeds.py` `AUTHOR` is used when that file is absent |
| Catalogue identifier | the piece's permanent identifier, `vf-p001` ([contracts/permanent-ids.md](contracts/permanent-ids.md)) |
| Version | the version's permanent identifier, `vf-p001.2`; if the registry has none, the reader's version id |
| Date of writing | the version's computed range from `site/data/dates.json` ([dates.md](dates.md)), else the piece's range, else open. An open bound stays open. Conflicting bounds are shown as they are and marked `(conflict)` |
| Stable address | the public site (`base`) plus the version's reader address `/#piece/<piece>/<version>`, plus `/<coordinate>` when one is selected |
| Coordinate | the address selected in Coordinates: a line `L03`, a stanza or sentence, a word `P01.S02.L03.W04`, a character or punctuation mark of it (`.C02`, `.p1`), or a variorum part ([integration/reader-coordinates.md](integration/reader-coordinates.md)) |
| Access date | the reader's local calendar date when the dialog opens |

## The two formats

Prose, one line:

```
A. Fixture. vf-p001, version vf-p001.2. Date of writing: 2014-06-14. versforms. https://versforms.pages.dev/#piece/p001/p001-pg2-0/L03 (coordinate L03). Accessed 2026-12-01.
```

BibLaTeX `@online`, for reference managers:

```
@online{vf-p001.2:L03,
  author = {A. Fixture},
  title = {vf-p001},
  version = {vf-p001.2},
  date = {2014-06-14},
  organization = {versforms},
  url = {https://versforms.pages.dev/#piece/p001/p001-pg2-0/L03},
  urldate = {2026-12-01},
  addendum = {Coordinate L03},
}
```

(The credit above is a test fixture. A real reference carries the recorded credit.)

- Dates in the prose are written as `2014-06-14` (one day), `2014-01-01 to 2015-12-31` (a range),
  `open to 2015-12-31` and `2014-01-01 to open` (one open bound), `open` (both open), or
  `2016-01-01 to 2014-01-01 (conflict)`.
- In BibLaTeX, `date` is an ISO 8601-2 (EDTF) interval, with `..` for an open end
  (`../2015-12-31`). If both ends are open or the bounds conflict, there is no `date` field.
  `note = {Date of writing: …}` carries the prose wording.
- The entry key is the version identifier, plus `:<coordinate>` when there is one. TeX special
  characters in the credit are escaped. The URL is written as is.
- The same input gives the same bytes (`citation()` in `site/cite-layer.mjs`).

## Where it is

- **Dock:** the Versions dock has a Cite button. It shows only when the version in view is
  released, and it cites that version.
- **Coordinates:** the Coordinates bar has a Cite button for a released version. It cites the
  selected address, or the version when nothing is selected. The Cite dialog opens over
  Coordinates; Escape closes Cite and leaves Coordinates open.
- **Dialog:** the dialog shows each format in a read-only text box with a Copy button. Copy tries
  the clipboard first, then the browser's copy command. If both fail, the dialog selects the text
  for a manual copy and says so in its status line. Nothing opens until tapped.

## What counts as released

The reader cites only what `data/cite.json` lists. `tools/cite.py` writes that file into a public
build (`tools/build_public.py` calls it after the feed, for every non-empty build). It is made
from the build's own `data/j.json`: exactly the released pieces and the versions that build
published. The source tree's own `site/data/cite.json` lists no pieces (`tools/cite.py --source
--write`; `tests/test_cite.py` keeps it in step), so a reader served from `site/` shows no Cite
control. A missing file means the same. If a piece or version is missing from the record, or its record entry is malformed,
`citation()` refuses it with `not released`. `tools/prepare_release_packet.py` expects
`data/cite.json` and `cite-layer.mjs` in a non-empty build.

To rewrite the record for an existing build directory:
`python3 tools/cite.py OUT_DIR [--base-url URL] [--root REPO]`.

### Coordinates in a public build

A public build does not ship `reader-coords.js` yet
([integration/reader-coordinates.md](integration/reader-coordinates.md), "Not done here"). On the
public site, Cite therefore cites versions; line and sub-word coordinates are available wherever
Coordinates is. `cite-layer.mjs` keeps its own copy of the coordinate grammar so that it does not
depend on that module. `tests/cite-layer.test.mjs` checks that the copy accepts and writes the same
addresses as `reader-coords.js`.

## Files and tests

| File | Role |
|---|---|
| `tools/cite.py` | writes `data/cite.json` into a public build |
| `site/cite-layer.mjs` | validates the record, builds both formats, copies |
| `site/index.html` | loads the record, the dock control and the dialog |
| `site/reader-coords.js` | the Cite button in the Coordinates bar (`opts.onCite`) |
| `tests/test_cite.py` | the record holds only released pieces; identifiers, versions, dates, credit; identical bytes; empty release; node reads the built record |
| `tests/cite-layer.test.mjs` | both formats byte for byte; line and sub-word coordinates; refusal of unreleased pieces and versions; open and conflicting ranges; escaping; copy fallbacks; grammar parity with `reader-coords.js` |
| `tests/reader-cite.test.mjs` | the live page in headless Chrome: control only for a released version, the dialog, Copy and its fallback, Cite from Coordinates with a line and a span, no control for an unreleased piece or without the record |
