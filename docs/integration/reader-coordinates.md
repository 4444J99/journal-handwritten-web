# Reader coordinates: the loupe, the notes drawer and stable addresses (JHW #216)

This is the reader side of the variorum coordinate system. The owner's design is in issue #200
(the Sub-Word Loupe and Apparatus Drawer). The grammar is in `variorum-coordinates.md`, and the
builder and its store are in `variorum-ast-store.md`. This page covers what the public reader
(`site/index.html`) now does with that work.

## What it is

- **Coordinates** is a button in the reader's Versions menu (`#v-coords`). It appears only for a
  version the reader can address (see below). A single-version piece has no version controls,
  so for it the Versions menu shows this button alone. It opens a full-screen dialog with that version's
  lines as tappable words, in the handwriting face.
- **Loupe.** Tapping a word opens a small panel for it. The panel shows the word's address
  (`P01.S02.L02.W03`), its characters (`C01`…), its punctuation (`p1`…), and buttons that select
  its sentence, line or stanza. Tapping a character or a punctuation mark narrows the address to
  `….C02` or `….p1`. On a phone (narrower than 768 px, or a landscape screen at most 500 px high;
  `PHONE_QUERY` in `site/reader-coords.js`) the loupe docks to the bottom of the screen, just above the bar.
- **Phone layout** (issue #315). On a phone the dialog fills the screen inside the safe area (notch,
  status bar, home bar), and the bar with Close, Labels, Notes and Copy link sits at the bottom, where
  the thumb reaches it. Every button is at least 44 px; the words of the poem are inline and keep the
  line's own height.
- **Notes drawer.** **Notes (n)** opens a side panel (on a phone: a bottom panel above the bar in
  portrait, a right-hand column in landscape). It lists
  the author's notes on this version from `site/data/notes.json`: line marks with their word
  selectors (offsets in code points, as the studio stores them), and version-level critical notes. The panel has kind filters (Footnotes, Endnotes,
  Critical notes) and a **Go to** button that selects the note's word or line. Words that carry
  a note are dotted-underlined, and the note for the selected word is highlighted.
- **Labels** turns the line numbers on in the gutter. They are off by default, so the work shows
  alone until a reader asks for more.
- **Copy link** copies the current address URL.

All interface text is plain labels. Apart from those, the dialog shows only the work's own text
and the author's own notes.

## Stable addresses

Every version already has `#piece/<piece>/<version>`. An optional fourth segment now addresses
a part of that version:

| Fourth segment | Names |
|---|---|
| `P01.S02.L03.W04` | a word |
| `P01.S02.L03.W04.C02` | a character of that word (letters only, as in the grammar) |
| `P01.S02.L03.W04.p1` | a punctuation mark attached to that word |
| `L03`, `P02`, `S04` | a line, a stanza, a sentence |
| `part:<partId>:<occurrence>` | a variorum part from the piece's public variorum projection |

Example: `#piece/p001/p001-diary1-0/P01.S01.L02.W01.C02`.

- Opening such a URL opens the version and the Coordinates dialog with that part selected and
  focused. Every selection writes its address back to the URL (with `history.replaceState`,
  so the Back button does not fill up). Closing the dialog returns the URL to the version's own
  address.
- An address that is well formed but names nothing in this version, or one that is not an
  address at all, opens the dialog with nothing selected. Neither crashes the reader.
- An address on a version the reader cannot address opens only the version.
- `.m` and `.s` (morphemes and syllables) are valid grammar, but the reader data has no
  enrichment, so they never resolve in the reader. They are not shown.
- A full `JHW.…:` piece prefix is refused in the URL, because the piece and version are
  already in the path.

The words, sentences and lines are numbered by the canonical rules (poem-total `L`,
poem-global `S`, stanzas = blocks in document order). Because of this, the same address means
the same word in the reader and in `tools/variorum_ast.py`.

## Where the coordinates come from

`site/reader-coords.js` is one zero-dependency ES module with two halves:

1. Pure functions, with no DOM and no fetch: a JavaScript port of the canonical core of
   `tools/variorum_ast.py` (tokenizer, sentence tracker, characters, punctuation, leading
   punctuation) and of `tools/validate_coord.py`'s `parse_coord`. Markup in transcripts
   (`[[struck: …]]`, `[[ins: …]]`, `[[? …]]`, `[[quoted passage: …]]`) is tokenized literally, as
   the tools do, so later `W` and `S` numbers match. The markup keywords are counted but never
   shown. As in the reader's transcript view, an illegible passage `[[?]]` shows as a dotted gap
   and an uncertain reading `[[? …]]` keeps a dotted underline (named "uncertain reading" to
   assistive technology; docs/uncertain-readings.md).
2. `openCoordinates(opts)`: the dialog. `site/index.html` loads the module lazily
   (`loadCoords()`), and keeps the open dialog's state on `B.coord`, which `setHash()` reads.

**Addressable versions.** A version gets coordinates only when its displayed text is exactly the
text the tools tokenize. That means a journal version over transcribed pages, with no derived
(`derivedRender` / `xv`) pages, no composite `lines`, and no accepted reading that differs from
the stored line. In any other case the button stays hidden. The reader shows no coordinates
rather than wrong ones. Today this hides one version: the reader shows accepted readings, while
the tools tokenize `originalText`.

## Tests (run by `tools/ci_local.py`, suite `node-tests`)

- `tests/test_reader_coords.mjs`:
  - **Port parity.** The JavaScript tokenizer equals `tools/variorum_ast.py`, line by line, over
    every line of every version in `site/data/j.json` plus an edge-case set.
  - **Canonical parity.** Every addressable version's reader AST equals the tool's AST built from
    `source/canonical.json`. Exactly the versions with a differing accepted reading are left
    unaddressable.
  - **Grammar parity** with `validate_coord.parse_coord`.
  - Address parse, format and resolve, markup hiding, and the `addressable` rules.
- `tests/test_variorum_properties.mjs` (JHW #395): generated lines from a fixed seed segment
  losslessly, tokenize exactly as the Python tool (including whitespace the two languages'
  regex classes disagree on, such as U+0085 and U+FEFF), round-trip every word, `.C` and `.p`
  address, and keep every existing version's coordinates when an unrelated version is added.
- `tests/reader-coords-dialog.test.mjs`: headless Chrome over the real `site/`, with one fixture
  note served as `data/notes.json`. At 1280px and 390px wide it checks:
  - an address URL opens the selection;
  - keyboard use (arrows, Enter, Escape);
  - line addresses, and the URL written back and restored on close;
  - the notes drawer and its Go to button;
  - no horizontal scroll;
  - the dock button;
  - unknown and malformed addresses;
  - a version that cannot be addressed.
  
  It needs Chrome: set `CHROME_BIN`, as the other reader browser tests do.

No poem text is written into either test file. Real lines are read at run time.

## Keyboard

- Words are a single tab stop.
- Arrow keys move between words: left and right in reading order, up and down by line.
  Home and End jump to the first and last word.
- Enter or Space opens the loupe.
- Escape closes the loupe first, then the drawer, then the dialog.
- Keys inside the dialog never reach the reader underneath.

## Cite

For a released version (one listed in a public build's `data/cite.json`), the bar also has a Cite
button. It opens the reader's Cite dialog for the selected address, or for the version when nothing
is selected (`opts.onCite`, [../cite.md](../cite.md)).

## Public build

`tools/build_public.py` copies `reader-coords.js` into a public build (2026-12-06). The public data
folds the author's accepted readings and any explicit corrections into the lines and carries no
`acceptedReadings`, so the module could not tell a corrected line from a stored one on its own.
The build therefore marks every published version with a line whose published text differs from
its stored line `"noCoords": true`, and `addressable()` refuses a version so marked. A public
reader addresses exactly the versions the private reader addresses; only the flag is published,
never the stored text. `tests/test_build_public.py` (`CoordinatesTests`) checks the flag, that
no stored text leaks, and that the public and private answers agree.

`notes.json` and `notes-layer.mjs` are not copied, so a public build passes no notes source and
the dialog shows no Notes button. The change reaches the live site only with the next Edition
post (`tools/post_poem.py`).

## Not done here

- **No enrichment.** Morpheme and syllable chips need enrichment data that the reader does not
  have.
- **No `r0`/`r1` diff view.** The variorum dialog already compares versions.
