# Typeset post option samples

Technical document. It contains no editorial content.

The author decided (#253, decision 6): "Typeset is a separate post type with its own look, not extra
slides on the facsimile post. Reference given: typeset as the Woolfs would have." The look is his to
choose, and he asked to be shown options first (#207). `tools/typeset_post_options.py` sets the text
of one verified piece several ways as 1080 x 1350 JPEG posts and writes a contact sheet that labels
each option by its parameters only. **None is chosen.** Nothing is posted, and nothing is added to the
facsimile queue or batch.

```
python3 tools/typeset_post_options.py --piece p001                 # -> release/typeset-options/p001/
python3 tools/typeset_post_options.py --piece p001 --out OUTSIDE_REPO/typeset/p001
```

Open `index.html` in the output folder.

| Exit | Meaning |
|---|---|
| 0 | written |
| 2 | the inputs disagree (the reader's accepted reading is not the author's reviewed reading; as `tools/build_edition.py`) |
| 3 | the piece has no verified top version (or is not in the reader data) |
| 64 | refused: usage, or `--out` in a forbidden place |

## Which pieces

Only a piece with a typeset edition: the same test as `tools/build_edition.py` (`edition_of`; see
`docs/edition.md`, "Which pieces get an edition"). On 2026-12-01 that is `p001` alone.

## The text

Exactly the edition's text: each line is the author's reviewed reading (confirmed, or corrected with
his text), one manuscript line per typeset line, one block per stanza, leading spaces kept.
`[[struck: ...]]` is drawn with a rule through it; `[[ins: ...]]` is drawn at 0.8 of the size, raised
0.35 em (as the edition page). The tool writes no caption, title, heading or other words. The only
furniture is a numeral folio (the slide number) and a plain rule, on the options that have them.

A line wider than the measure turns over: the rest continues on a further row indented one em. It is
still one line of the poem; the manifest counts turnovers separately. Stanzas fill a slide in order;
a stanza that does not fit starts the next slide (one taller than a whole text area is split between
lines). At most ten slides.

## The options

The order is not a ranking. Margins are top, right, bottom, left in px of the 1080 x 1350 slide.
`block centred`: flush left, the block's widest line centred on the measure; `block left`: flush left
at the left margin. `vertical centred`: the slide's text is centred in the text area; `top`: it starts
at the top margin. The stanza gap is one leading in every option.

| Key | Typeface | Size / leading px | Margins px | Block | Vertical | Paper | Ink | Furniture |
|---|---|---|---|---|---|---|---|---|
| 01 | Libre Caslon Text | 26 / 36 | 130 150 150 150 | centred | top | `#f3ecdc` | `#231e19` | head rule, folio |
| 02 | Libre Caslon Text | 34 / 50 | 170 170 190 170 | centred | top | `#f3ecdc` | `#231e19` | folio |
| 03 | EB Garamond | 30 / 38 | 140 150 160 150 | centred | centred | `#efe6d2` | `#2b2620` | folio |
| 04 | IM FELL English | 27 / 37 | 130 140 150 140 | centred | top | `#ece2cb` | `#2a241d` | head rule, folio |
| 05 | EB Garamond | 28 / 38 | 120 120 120 120 | left | centred | `#ffffff` | `#000000` | none |
| 06 | Libre Caslon Text | 38 / 54 | 160 140 160 140 | left | top | `#ffffff` | `#000000` | none |
| 07 | DejaVu Sans Mono | 22 / 34 | 120 120 120 120 | left | top | `#ffffff` | `#111111` | none |

For `p001` (22 lines, six stanzas), 02 and 06 run to two slides; the others fit one. No line turns
over and no glyph is missing in any option.

Options 01 to 04 follow hand-press-era book typography (Caslon, Garamond and Fell types; toned
paper; folio and head rule). Options 05 to 07 are plainer (white paper, black ink, no furniture).

## Fonts

All committed in `tools/fonts/` with their licences; the sheet lists each font's file, licence and
copyright line. Variable fonts are drawn at their default instance (wght 400). Layout is Pillow's
basic engine, so the bytes do not depend on whether libraqm is installed.

| Family | File | Licence |
|---|---|---|
| Libre Caslon Text | `LibreCaslonText-Variable.ttf` | SIL Open Font License 1.1 (`LibreCaslonText-OFL.txt`) |
| EB Garamond | `EBGaramond-Variable.ttf` | SIL Open Font License 1.1 (`EBGaramond-OFL.txt`) |
| IM FELL English | `IMFellEnglish-Regular.ttf` | SIL Open Font License 1.1 (`IMFellEnglish-OFL.txt`) |
| DejaVu Sans Mono | `DejaVuSansMono.ttf` | Bitstream Vera licence, DejaVu changes public domain (`DejaVu-LICENSE.txt`) |

The three OFL fonts are from the `google/fonts` repository (`ofl/librecaslontext`, `ofl/ebgaramond`,
`ofl/imfellenglish`), renamed on disk only.

## Output

The default folder, `release/typeset-options/<piece>/`, is git-ignored (the slides carry poem text).
`--out` elsewhere in the repository is refused, and never under `site/`, `studio/` or `release/posts/`.

| Path | Content |
|---|---|
| `index.html` | the contact sheet (`noindex`): each option's slides and parameters, the font licences |
| `<key>/slide-N.jpg` | 1080 x 1350 baseline JPEG, quality 92, 4:4:4; no metadata segments (JFIF APP0 only) |
| `manifest.json` | per option: parameters, each slide's sha256, line ids, rows, stanza gaps, text box and baselines, and the platform-limit results; fonts with sha256 and licence; `"chosen": null`, `"recommended": null`. No line text. |

Each option's slides are held to `facsimile_gate.check_limits` (size, slide count, metadata, caption
and tag counts with an empty caption); the build refuses if one fails. `scale` (no scan is drawn) and
`alt` (alt text is the author's to write; the tool writes none) do not apply and are recorded as such.

Deterministic: the same inputs and Pillow version give the same bytes. Printed output names ids and
counts only.

Tests: `tests/test_typeset_post_options.py` (an unverified piece is refused with exit 3; every sample
is 1080 x 1350 with no metadata and within the limits; the line count of each option equals the
version's, in the record and in the pixels at the recorded baselines; the sheet marks no option
chosen or recommended; nothing in `release/facsimile/` changes).

## Open for the author

Which look, if any, the typeset post takes: typeface, size, measure, margins, paper and ink tone,
furniture, and whether a post runs to more than one slide. Nothing here decides it.
