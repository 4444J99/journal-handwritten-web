# Lineage and precedents: where the repository has a counterpart

Technical reference for issue #202 (chat record `docs/chats/2026-11-28-literary-lineage-and-precedents.md`).
In that chat the author said the work follows *Leaves of Grass*, *Ulysses* and *Finnegans Wake*
("To me, it means all three") and asked what else exists like it. The assistant named the
precedents below and, for each, the feature it said the project shares with it. This page lists those
features **as the chat stated them** and records, for each, whether the repository has a mechanism
for it, with the path. It adds no reading of the poems and no new literary claim. Nothing here is a
decision: the chat's closing question (which cluster to pursue) is still open for the author.

Two senses of "lineage" occur in this repository. This page uses the literary one. Everywhere else
(`docs/contracts/cut-workflow.md`, `docs/contracts/source-regions.md`, source provenance in tools)
"lineage" means data lineage: where a derived file came from.

States: **built** (a mechanism exists, path given); **partial** (some of the feature exists, the
missing part named); **missing** (nothing in the repository yet).

## The three named by the author

| Precedent | Feature the chat names | Mechanism here | State |
|---|---|---|---|
| Whitman, *Leaves of Grass* | one vessel kept open to revision for life; earlier versions never erased | versions per piece and revision ids in the variorum model: `studio/variorum-model.mjs`, `docs/integration/variorum-operations.md` | built |
| Whitman, *Leaves of Grass* | later material interleaved into the original order (new poems, phone notes placed in the timeline) | witness register and chronology: `tools/witnesses.py`, `docs/witnesses.md`, `tools/build_chronology.py` | built |
| Whitman, *Leaves of Grass* | the author starting the critical discourse himself | labelled commentary scaffold: `tools/discourse.py`, `docs/discourse.md` | partial: structure and labelling only; no commentary has been generated |
| Joyce, *Ulysses* | forensic reconstruction of a lost object from dated documentary witnesses | witnesses and date ranges with their evidence: `tools/witnesses.py`, `tools/date_range.py`, `docs/dates.md` | built |
| Joyce, *Ulysses* | a coordinate grid over the whole text | coordinate grammar and its validator: `docs/integration/variorum-coordinates.md`, `tools/validate_coord.py` | built |
| Joyce, *Ulysses* | a built-in synoptic apparatus in TEI P5 genetic markup | variorum AST store: `tools/variorum_ast.py`, `docs/integration/variorum-ast-store.md` | partial: no TEI P5 export exists |
| Joyce, *Finnegans Wake* | meaning indexed below the word (morpheme, syllable, character, glyph) | sub-word selectors in the coordinates and AST; reader loupe: `tools/variorum_ast.py`, `site/reader-coords.js`, `docs/integration/reader-coordinates.md` | built |
| Joyce, *Finnegans Wake* | a public work in progress, scans first, released over time | facsimile release in notebook order and its log: `tools/facsimile_post.py`, `docs/facsimile.md`, `tools/posting_log.py`, `release/facsimile/posted.json` | built |
| Joyce, *Finnegans Wake* | language as music: the record's metadata compiled into a score | audio and MIDI from a page's measurements: `tools/poem_audio.py`, `docs/audio/poem-audio.md` | built |

## Perpetual self-variorums and strata books

| Precedent | Feature the chat names | Mechanism here | State |
|---|---|---|---|
| Montaigne, *Essays* (Bordeaux copy) | revision layers printed inline with labels (`[A]`, `[B]`, `[C]`) | revisions carry ids (`r0`, `r1`, ...) in `studio/variorum-model.mjs` | partial: no human-readable layer label on a revision; the label vocabulary is an open author decision (#202) |
| Pessoa, heteronyms | distinct personas writing criticism of each other | commentary scaffold with declared methods: `tools/discourse.py`, `docs/discourse.md` | partial: no personas defined |
| Dickinson, fascicles | alternative words left standing on the page | versions per piece (`studio/variorum-model.mjs`); transcription uncertainty notes (`docs/uncertain-readings.md`) | partial: no in-line alternative-word marker within one version |
| Benjamin, *Arcades Project* | an immutable coordinate on every fragment | permanent ids and coordinates: `docs/contracts/permanent-ids.md`, `docs/integration/variorum-coordinates.md` | built |
| Pound, *Cantos*; bpNichol, *Martyrology* | open-ended growth; words split to sub-word and letter level | versions per piece; sub-word selectors: `tools/variorum_ast.py` | built |

## Apparatus as artwork

| Precedent | Feature the chat names | Mechanism here | State |
|---|---|---|---|
| Carson, *Nox* | facsimile plus word-by-word dissection of one poem | facsimile reader and loupe: `docs/integration/reader-facsimile.md`, `site/reader-coords.js` | partial: no lexical or etymological entries per word |
| Pope, *Dunciad Variorum* | a variorum apparatus published by the author alongside the poem | variorum publication and commentary scaffold: `tools/variorum_publication.py`, `tools/discourse.py` | partial: commentary not generated |
| Nabokov, *Pale Fire* | line-numbered commentary bound to the poem | notes layer keyed to the text: `site/notes-layer.mjs`, `docs/notes-workflow.md` | partial: notes exist as a layer; no commentary corpus |
| Danielewski, *House of Leaves* | layered editors, footnotes to footnotes, typography as space | none | missing |

## Translation, procedural and text-to-music engines

| Precedent | Feature the chat names | Mechanism here | State |
|---|---|---|---|
| Beckett; Beckett Digital Manuscript Project | self-translation as revision; facsimiles linked to bilingual drafts word by word in TEI | translation contributor files and reader view (`tools/translations.py`, `docs/translations.md`); script realizations (`schemas/script-realization.schema.json`, `tools/script_realizations.py`) | partial: no translations entered yet (the author's own work); no TEI export |
| Hofstadter, *Le Ton beau de Marot*; Weinberger, *Nineteen Ways of Looking at Wang Wei* | many translations of one short poem side by side, with commentary on each divergence | the reader shows one translation at a time beside the source: `site/translations-layer.mjs`, `docs/translations.md` | partial: no view of several translations at once |
| Queneau and Oulipo | one text rewritten in many modes; lines recombined combinatorially | cut workflow and cut-up method records: `docs/contracts/cut-workflow.md`, `tools/backfill_cut_up_method.py` | partial: no combinatorial recombination tool |
| Cage, *Roaratorio* | a score compiled from data extracted from the text | `tools/poem_audio.py` (measurements to MIDI and a JSON score naming every mapping), `docs/audio/poem-audio.md` | built |

## Forensic self-archiving and character-addressed software

| Precedent | Feature the chat names | Mechanism here | State |
|---|---|---|---|
| On Kawara, *Today*, *I Got Up*, *I Met*, *I Read* | relentless dated records of ordinary days | the release log records each posted page by date: `release/facsimile/posted.json`, `tools/posting_log.py` | partial: a log of releases, not of each day's work; whether a daily ledger is wanted is an open author decision (#202) |
| Nelson, Project Xanadu | permanent character-level addresses | coordinates down to character and glyph: `docs/integration/variorum-coordinates.md`, `tools/validate_coord.py` | built |
| Nelson, Project Xanadu | visible version differences, non-destructive revision | versions kept behind the newest; variorum workbench: `studio/variorum-model.mjs`, `studio/variorum-workbench.mjs` | built |
| Nelson, Project Xanadu | transclusion: a live link into another text that survives revision of either side | none | missing |
| Whitman Archive, Blake Archive, *Infinite Ulysses* | facsimile, diplomatic transcription, regions and markup in one edition | facsimile packages, typeset edition, deposit bundles: `tools/facsimile_post.py`, `tools/build_edition.py`, `docs/edition.md`, `tools/deposit.py`, `docs/deposit.md` | partial: no TEI markup |

## Open for the author (from #202)

- Which cluster, if any, to pursue first. The chat asked; he has not answered.
- A layer-label vocabulary for revisions (Montaigne-style letters, or labels derived from `r0`/`r1`/`r2`), if wanted.
- Whether a daily ledger is wanted.

`tests/test_lineage_doc.py` checks that every repository path named on this page exists.
