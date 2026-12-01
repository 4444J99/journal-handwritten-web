# Variorum AST store (JHW #198, step 0)

Decision recorded 2026-11-29 (ranked-queue-build 22:15 EST, loop PR for
journal-handwritten-web#198, steps 0–2 of the plan in comment 7266313753).

## The decision

ASTs, anchors and captures live as **`vf_docs` collections**, the same pattern
as the Nov 7 variorum builder's `parts` / `composites` (see
`docs/integration/variorum-operations.md`): immutable `r.<operationUUID>`
revisions, mutable `h.<recordId>` pointers, promotion documents
`promotion.<operationUUID>`. **No new D1 tables are required**, and none are
created by this work.

Why: the record's Expansion B SQL (`CREATE TABLE captures`,
`ALTER TABLE strata ...`) contradicts the Nov 7 handoff ruling, and the
`pieces` / `strata` / `apparatus_notes` schema it assumes does not exist in
this repo (0 hits at main `995e8e10`). Building on the wrong store would
produce dead code. The store equivalent of Expansion B is:

- `captures` → a `vf_docs` collection (one document per `capture_id`,
  `source_page` as its key), holding EXIF datetimes, camera, dimensions and
  the raw EXIF dump. Photo bytes stay in the private `source/external/` store
  (per the Nov 7 ledger); only derived metadata lands in the repo.
- `pub_status` (`draft` / `preview` / `public`) → a field on the stratum
  document in its `vf_docs` collection, not a column.
- `diff_from_parent_json` → a cached field on the stratum document, produced
  by the deterministic token-level diff in `tools/variorum_diff.py` (step 4;
  see "The inter-strata diff" below).
- `apparatus_notes` → documents in their own `vf_docs` collection, each
  carrying `anchor_start` / `anchor_end` / `target_coord` as micro-addresses
  (see `variorum-coordinates.md`); the validator in
  `tools/validate_coord.py` is what guarantees they resolve.

## What the builder reads

`tools/variorum_ast.py` builds an AST **in memory from
`source/canonical.json`** (`versforms.canonical-source.v1`, 126 pieces). It
does not invent a store: the AST JSON it emits is the document that lands in
the `vf_docs` collection when the Studio write path is wired (a later step,
not this one).

## Mapping rules the builder uses (record them here, not in code alone)

- **Piece identity.** Piece `pNNN` maps to slot `NNN`; diary-page pieces are
  genesis class `C` (Codex). The canonical label is therefore
  `JHW.001-C01.r0` for `p001` — the record's own running example. The
  builder takes `--slot` / `--genesis` overrides; if the author later
  distinguishes pieces that are not diary pages, the mapping moves to an
  explicit table instead of the piece-number rule.
- **Stanzas.** `source/canonical.json` has pages → blocks → lines and no
  stanza table. The builder reads **blocks as stanzas (`P`) in document
  order** (p001's six diary1 blocks become P01–P06). If the author later
  distinguishes blocks from stanzas, the mapping moves to an explicit stanza
  table; the coordinate grammar itself does not change.
- **Lines.** `L` is poem-total (L01… across the whole piece, never restarted
  per stanza), per the frozen grammar in `variorum-coordinates.md`.
- **Sentences.** `S` is poem-global (S01… across the whole piece, never
  restarted per stanza); the builder advances the counter after terminal
  punctuation (`.`, `?`, `!`), at most once between two words, so
  "a. . b" puts `b` in S02 and S stays contiguous.
- **Words and punctuation (lossless, JHW #395).** `line_segments()` splits a
  line into word, punctuation and whitespace runs that join back to the
  exact line; nothing is dropped. A word starts at a letter or digit (any
  script: Unicode categories L*/N*), an apostrophe (`'` or `’`) or a hyphen,
  and continues over those and over combining marks, so hyphenated compounds
  stay one word and a mark stays on its letter. Every other non-space
  character is punctuation (including `_`, emoji and format characters): it
  becomes `.p[n]` of the word before it, or `leading_punct` before a line's
  first word. Punctuation written directly after a word also takes the
  apostrophes, hyphens and marks that follow it (`x#-y` is `x` with `.p1`
  `#` and `.p2` `-`, then `y`). Whitespace is `str.isspace()`.
- **Characters.** `.C[nn]` units are code points, except that combining
  marks stay with the character before them (`e` + U+0301 is one `.C`).
  A `.C` after `.m` / `.s` counts inside that morpheme or syllable.
- **Property tests.** `tests/test_variorum_properties.py` and
  `tests/test_variorum_properties.mjs` generate lines from a fixed seed (odd
  punctuation, hyphenation across lines, empty lines, mixed scripts,
  combining marks, very long lines, repeated words) and check lossless
  tokenization, address round-trips, validation, deterministic builds,
  JavaScript parity, and that adding an unrelated version moves no
  existing coordinate.

## Known limitations (not silently built)

- The record's example poem (`JHW.001-C01`, "When is it for? … for—this
  unmasked iron") does **not** exist in `source/canonical.json` (0 hits at
  main `995e8e10`). It is the spec's own example: the tests use its lines as
  the spec fixture, and the p001 golden fixture uses p001's real lines
  (the Minotaur poem on diary1). No example text is presented as canonical
  data.
- Lines carrying `[[ins: …]]` / `[[struck: …]]` editorial markup (the
  diary62a version of p001) tokenize literally — brackets as punctuation,
  marked words as words. Markup-aware tokenization (struck text excluded,
  inserted text kept) is a follow-on, not silently built here.
- MorphSeg / spaCy / pronouncing / pyphen enrichment runs only when the
  stack is installed (see `tools/variorum_ast.py`). The canonical core —
  tokenization, coordinates, chars, punctuation — is stdlib-only and always
  runs. A word node with empty `morphemes` means "not enriched", never
  "has no morphemes".

## The inter-strata diff (step 4)

`tools/variorum_diff.py` compares a parent stratum's AST with a child's and
writes `versforms.variorum-diff.v1`, the `diff_from_parent_json` field. It
records what changed and nothing else: no commentary, no judgement. Human
apparatus notes stay a separate layer on top.

- **Matching.** Words are matched on their text with
  `difflib.SequenceMatcher` (autojunk off), so the result depends only on
  the two word sequences and is identical on every run.
- **Operations.** `substitute`, `insert`, `delete` over `W[nn]` units, in
  the parent's reading order; `repunctuate` when a matched word's attached
  punctuation differs. Each op lists the `parent` and `child` coordinates
  (both resolve with `tools/validate_coord.py`), the surface forms, and
  `at`: the index of the parent word where the op starts, counting from 0
  across the whole piece (an insertion's `at` is the parent word it
  precedes).
- **Morphemes.** A one-for-one substitution where both words carry
  morphemes also gets a `.m[nn]` breakdown. Unenriched words (empty
  `morphemes`) get none, because an empty list means "not enriched".
- **Relineation.** Lines are not compared directly. A word that moves to
  another line keeps its match; `summary.relined` counts such words.
- **Guards.** Different pieces, or a child whose `parent_stratum_id` names
  another stratum, are refused (exit 2).

```
python3 tools/variorum_diff.py --piece p001 --parent-version p001-diary1-0 --version p001-diary62a-0 --out diff.json
python3 tools/variorum_diff.py --parent-ast r0.json --child-ast r1.json --embed r1-with-diff.json
```

Output contains line text, so write it outside the repository. Versions
carrying `[[ins: …]]` / `[[struck: …]]` markup are compared as tokenized,
literally, as the builder's known limitation above states.

## TEI P5 export (step 5)

`tools/tei_emit.py` writes one TEI P5 document per piece from its AST. TEI
is an export target only; the working store is unchanged. The emitter adds no
prose: every string is line text, an identifier, a coordinate or a capture
value. The `publicationStmt` carries the fixed technical line "Unpublished
export.", as TEI requires one.

- **Text.** `div type="poem"` (`n` = slot, `subtype` = Codex or
  Supplementum), one `lg` per stanza (`P`), one `l` per line (`n` =
  poem-total line number). Each word is a `w` whose `xml:id` is its
  micro-address, so `P01.S01.L01.W01` in the AST is `#P01.S01.L01.W01` in
  TEI. Attached punctuation is a `pc` inside the `w` (`…W01.p1`). Morphemes
  become `seg type="morpheme"` only when they rebuild the word exactly.
- **Apparatus.** With `--compare-version`, the diff of step 4 becomes
  parallel segmentation: `app` / `lem wit="#r0"` / `rdg wit="#r1"`, with the
  two versions listed in `listWit`. A change spanning lines is split per
  parent line, so the base lines stay whole, and the child words go with
  the first part. Reading the plain `w`s plus every `lem` gives back the
  base version, and the plain `w`s plus every `rdg` give back the other one
  (tested). Human apparatus notes are not emitted.
- **Facsimile.** With `--capture`, a record of derived metadata only
  (`graphic`, `width`, `height`, `lines: {L01: [ulx, uly, lrx, lry]}`)
  becomes `facsimile/surface/graphic/zone`. Each line with a box gets
  `@facs` pointing at its zone. Boxes outside the surface, or lines the
  piece lacks, are refused (exit 2).

```
python3 tools/tei_emit.py --piece p001 --version p001-diary1-0 --compare-version p001-diary62a-0 --out p001.tei.xml
```

Output contains line text, so write it outside the repository.
