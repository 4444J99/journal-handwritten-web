# Translations: data model, validation, reader view (JHW #227)

The author asked (#201) for literal and creative self-translations, published, with room
for collaborators, and said "this is something I want to do myself". This is the structure
for that work and nothing more: **the repository holds no translated text**, and no tool
here writes, suggests or generates any. Every translated line is typed by its translator.

## Where things live

| Path | What |
|---|---|
| `source/translations/<versionId>/<id>.json` | contributor files: one translation of one version, of one type, by one translator (source of record) |
| `source/translations/README.md` | the procedure a translator or collaborator follows, ending in a pull request |
| `tools/translations.py` | `show`, `template`, `validate`, `build` |
| `site/data/translations.json` | the reader sidecar, generated from the contributor files (never edited by hand) |
| `site/translations-layer.mjs` | the reader's pure functions over the sidecar (validation, lookup, row pairing) |
| `tests/fixtures/translations/` | placeholder fixtures for tests only (language `zxx`, text `[placeholder L01]`) |

## The contributor file (`versforms-translation`, version 1)

```json
{
  "format": "versforms-translation",
  "formatVersion": 1,
  "id": "p001-diary1-0.el.literal.author",
  "pieceId": "p001",
  "versionId": "p001-diary1-0",
  "sourceFingerprint": "sha256:…",
  "language": "el",
  "direction": "ltr",
  "type": "literal",
  "translator": {"id": "author", "name": "Name to credit", "role": "author"},
  "date": "2026-12-01",
  "status": "draft",
  "lines": [
    {"source": ["L01"], "text": "…"},
    {"source": ["L02"], "text": "…"}
  ]
}
```

| Field | Rule |
|---|---|
| `id` | `<versionId>.<language>.<type>.<translator.id>`; the file is `<id>.json` in a folder named `<versionId>` |
| `pieceId`, `versionId` | an existing version in `source/canonical.json`, and the piece it belongs to |
| `sourceFingerprint` | the version's current source fingerprint (`site/data/j.json` → `sourceBindings`); `translations.py show` prints it |
| `language` | BCP 47: language, optional script, optional region (`el`, `ja-Jpan`, `sr-Cyrl-RS`, `es-419`); never `en`, the source language |
| `direction` | `ltr` or `rtl` (sets the reader cell's `dir`) |
| `type` | `literal` or `creative` (the author's two kinds; one file each, so both can exist for one language) |
| `translator` | `id` (lowercase slug, used in the file name), `name` (the credit, shown in the reader), `role` (`author` or `collaborator`) |
| `date` | the translation's date, a real `YYYY-MM-DD` |
| `status` | `draft`, `preview` or `public` — the variorum's three-state `pub_status` |
| `lines` | the translation in its own reading order; each line has `source` (line coordinates) and exactly one of `text` (one line, no line breaks) or `transclude` |

### Line alignment to the variorum coordinates

`source` lists variorum **line coordinates** of the version: `L01`, `L02`, … poem-total, numbered
exactly as `tools/variorum_ast.py` numbers them (frozen grammar, point 3: `L07` is unambiguous on
its own; see `docs/integration/variorum-coordinates.md`). A test holds the two numberings equal.

- `literal`: each line names at least one source line; source order is kept; a source line is used
  once. At `preview` or `public` every source line must be covered; a partial literal translation
  stays `draft`.
- `creative`: a line may name several source lines (merged), none (`[]`, a line the translation
  adds), or source lines out of order.

### Build-time transclusion

A version or translation line can reuse an existing version line without copying it by replacing
`text` with `transclude`, for example `"transclude": "vf-p001.2/L01"`. The prefix is the target
version's permanent identifier from `site/data/ids.json`; the suffix is the same poem-total `Lnn`
coordinate used everywhere else. This wrapper does not change the frozen coordinate grammar.

The build resolves the reference before writing the reader sidecar. A matching contributor line
(same language, type and translator) is followed first, which permits reuse chains; otherwise the
target version's reader line is used. Missing versions or lines fail with the full coordinate, and
a chain that returns to a line fails as a transclusion cycle with that coordinate. Contributor
files remain the source of the reference; generated output contains the resolved line only.

A line that transcludes must still say which source line it answers: `source` may not be empty on a
`transclude` line (it would be an unattributed copy), and that fails with the file id, the line and the
reference. Written text (`text`) with `source: []` stays a creative translation's own added line.

### Side-by-side comparison

The Translation dialog (opened only on a tap) shows the original and up to two translations in one
shared line grid, each column headed by its language, type (`literal` or `creative`), translator,
role and date. With one or two translations the view is unchanged. With more, two choosers appear in
the dialog toolbar (default: the first two; the same one chosen twice shows once), each option
labelled with the same attribution. `selectTranslations` and `translationAttribution` in
`site/translations-layer.mjs` do this; nothing is generated, and source text still comes from the
reader's own lines. Tests: `tests/test_translations_layer.mjs`.

### Staleness

A translation is bound to the source fingerprint of the reading it was made from. When a reading of
that version changes (a review correction, a new transcription), the fingerprint changes and:
`validate` and `tools/check.py` report the file as stale; `build` refuses; the reader hides it; the
public build leaves it out. The translator re-checks each line against the current reading and then
records the new fingerprint.

## Validation and the gate

- `python3 tools/translations.py validate` checks every contributor file (fields, enumerations,
  dates, ids and file names, version and piece, fingerprint, coordinates, the literal rules).
- `python3 tools/translations.py build --write` regenerates `site/data/translations.json` from the
  valid files with status `preview` or `public`; `draft` never leaves `source/`. The sidecar adds the
  canonical line ids (`lineIds`) for each `source` coordinate so the reader needs no coordinate
  logic, and drops the translator `id` (only `name` and `role` are shown).
- `tools/check.py` runs the same validation and fails if the sidecar is not exactly what `build`
  would write.
- Tests: `tests/test_translations.py` (Python) and `tests/test_translations_layer.mjs` (node), both
  run by `tools/ci_local.py` (`py-tests`, `node-tests`).

## Reader view

The Versions menu has a **Translation** control that exists only when the sidecar holds a translation
of the version in view whose fingerprint equals that version's current binding. This includes a piece
with a single version: the menu then shows only this control. With none, there is no control and
nothing else changes. Tapping it opens a full-screen view: Close, one button per
translation labelled `<language> <type>` (for example `el literal`), the translator's name, role and
date, then one coordinate grid with the original followed by every available translation, side by side:

- every translation line sits in its own column beside the source line or lines it names;
- a source line no translation line names gets its own row with an empty translation cell, in place;
- a line the translation adds sits beside an empty source cell.

Source text always comes from the reader's own lines (accepted readings included), never from the
sidecar. Translation cells carry the translation's `lang` and `dir`. The handwriting font has Latin
glyphs only; other scripts fall back to the system's fonts.

## Public build

`tools/build_public.py` writes `data/translations.json` into the public site only for translations
whose status is `public`, whose version is released in that build, and whose fingerprint equals the
build's own binding for it. `translations-layer.mjs` is one of its `READER_ASSETS`, and
`tools/prepare_release_packet.py` adds both files to its exact-file whitelist (the sidecar only when
the build wrote it). `preview` translations stay in this repository's reader. The site's
release list (`release/public.json`) is not changed by any of this.

## Audio from a translation

The author expects a poem's generated music to "sound completely different" in each script he
translates it into (#201). `tools/translation_audio.py` writes, for one contributor file, the same
measurements file that `tools/poem_audio.py` renders every audio option from
(`docs/audio/poem-audio.md`), so each option plays from the translation:

```
python3 tools/translation_audio.py measure source/translations/<versionId>/<id>.json \
    --out OUTSIDE_REPO/translation-audio/<id>.json
python3 tools/poem_audio.py options OUTSIDE_REPO/translation-audio/<id>.json --out OUTSIDE_REPO/...
```

| Measured on the translation's text | Kept from the source page |
|---|---|
| syllables per line (the pulse grid, the line and stanza layers), words, characters, stanzas, line count | line boxes, ink and 64-column ink profiles (aligned by `source`), the scan checksum, page ink cover |

- **Clusters**: a base character with its combining marks, variation selectors, characters joined
  by U+200D, and an Indic consonant after a virama joined to the cluster before it.
- **Syllables, by writing system**: alphabets (Latin, Greek, Cyrillic, Armenian, Georgian) one per
  run of vowel letters in a word, at least one per word; abugidas one per letter cluster not
  ending in a virama; kana one per mora (small kana join the mora before them; っ and ー count);
  Hangul, other syllabaries and Han one per character; abjads one per letter with a vowel mark or a
  long-vowel letter, else half the word's letters rounded up. These are counting rules, not a
  pronunciation; the measurements file states them in `definitions`.
- **Words**: whitespace tokens holding a letter; each Han character counts as one word.
- **Alignment**: a translated line's box is the union of its source lines' boxes, its ink their
  mean; a line the translation adds takes the box of the nearest anchored line and no ink, and the
  stanza of the line before it. `direction: rtl` mirrors every box and reverses every ink profile,
  so the page-reading layer reads right to left and the geometry pan swaps sides.
- The file carries numbers only. The tool refuses a file that would carry a translated line, and
  refuses a test fixture unless `--allow-fixture` is given. Translations from `source/translations/`
  are measured whatever their status, since nothing is published.

`tests/test_translation_audio.py` covers each writing system with neutral sample words, the
alignment and mirroring, and rendering every option from a fixture.

## Not done here

No translated text, no choice of language, script, poem or collaborator, no outreach. Studio editing
of translations and translations at word level (micro-addresses) are not built; the line
coordinates leave room for word-level anchors later. Vertical writing is not a direction the
contributor format has.
