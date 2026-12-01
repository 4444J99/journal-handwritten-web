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
  punctuation (`.`, `?`, `!`).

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
  (both resolve with `tools/validate_coord.py`) and the surface forms.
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
