# Variorum coordinate system: 7-layer addresses, C/S delineation, tokenizer, validator and loupe prototype

| | |
|---|---|
| Chat | [Issue #200](https://github.com/4444J99/journal-handwritten-web/issues/200) (notebook-style transcript, 5 turns, filed 2026-11-28 America/New_York) |
| Last activity | 2026-11-28 (America/New_York) for the chat turns; the issue was last updated 2026-11-29 (America/New_York) by an implementation-plan comment |
| Repository | `4444J99/journal-handwritten-web` (cross-cutting with `4444J99/versforms`) |
| Basis of this record | issue body and all comments, read 2026-12-01 |
| Status | Design and draft code only in the chat; later work landed the frozen grammar, `tools/variorum_ast.py` and `tools/validate_coord.py`. The `check_parts.py` rules, `ci_local.py` wiring and Loupe/Drawer UI are not built (see Plan). |

## Produced

The transcript has the author (User) and an assistant (Gemini). Everything below is the assistant's output unless marked otherwise.

- **Issue structure.** Body = Turns 1-2 (23,909 characters); comment 1 = Turn 3 (49,129 characters); comment 2 = Turns 4-5 (65,261 characters). Split only to stay under GitHub's per-post limit. A fourth item (comment 3, 2026-11-29) is an implementation plan written in first person by an assistant but posted from the author's account (see Plan).
- **7-layer coordinate system** ("Variorum Dewey Decimal"): a macro-address (collection, slot, genesis siglum, stratum) and a micro-address, for example `JHW.042-A28.r1 : P02.S03.L07.W04.m2.C03`. Layers: Collection (`JHW` or `VF`), Piece, Paragraph/stanza `P`, Sentence `S`, Line `L`, Word `W` with sub-word `.m` (morpheme) or `.s` (syllable), Character `C`.
- **First numbering scheme (Turn 1).** Slot 001-100 plus genesis `A` (autograph/original) or `I` (interpolated) plus revision strata `r0`, `r1`, `r2` (or `r[epoch].[edit]`). Footnotes anchored to the immutable coordinate of the stratum they comment on.
- **C/S delineation (Turn 2).** Replaces `A`/`I` with `C` (Codex, original notebook, assistant's estimate `C01`-`C64`, pages `p001`-`p064`) and `S` (Supplementum, filled-in poems, estimate `S01`-`S36`). Two sequencing models: interleaved/suture (recommended by the assistant) and bifurcated (slots 001-064 originals, 065-100 supplement). Sub-strata of ink `r0.i1`, `r0.i2`.
- **Schema (Turn 2).** SQLite/D1 tables `pieces`, `strata`, `apparatus_notes` (note types variant, gloss, erasure, prosody, citation) and a per-stratum JSON AST with hash `ast_sha256`.
- **Live test (Turn 2).** The system applied to one of the author's actual poems (slot 001, stratum r0 and a hypothetical r1) and to a bridge piece `JHW.002-S01`; the poem text is not reproduced here.
- **`tools/variorum_tokenizer.py` (Turn 3, draft code).** Emits `versforms.variorum-ast.v1`; poem-total lines, poem-global sentences, punctuation clitics `.p`, morpheme projection onto character spans, syllables via optional prosody libraries with offline fallbacks.
- **UI design (Turn 3).** Three-zone layout (left rail with scan for `C` pieces, centre reading plate, right apparatus drawer), a `C` vs `S` visual token table, interaction rules (quiet by default, sentence highlight across enjambment, click-to-inspect sub-word loupe, copy-citation, mobile bottom sheet, studio-only gate badges), and a 4-slide Instagram carousel layout (artifact, redline, clean revision, sub-word apparatus).
- **`tools/check_parts.py` rules R1-R8 (Turn 3, draft code).** R1 siglum and slot lock; R2 schema and SHA-256; R3 orthogonal monotonicity; R4 sub-word span bounds; R5 no dangling footnotes; R6 stratum parentage; R7 N:M line-box parity; R8 shared-surface and release gates.
- **Wiring diff (Turn 4).** Adds a `check-parts` suite to `tools/ci_local.py` and a `--repo` mode for `tools/check_parts.py`. Its stated premise (that `ci_local.py` already runs a `variorum-ast` suite) was later found wrong (see Plan).
- **Sub-Word Loupe and Apparatus Drawer prototype (Turn 4).** A zero-dependency HTML/CSS/JS component for `site/index.html` with demo data, plus a three-item integration checklist (regenerate `MANIFEST.sha256`; pin the engine in `4444J99/versforms` via `site/shell.html` and `shell.json`; replace the demo bundle with public-filtered output from `tools/build_public.py`).
- **Implementation plan (comment 3).** A six-step plan with acceptance checks; it records that the record's `tools/variorum_tokenizer.py`, `tools/check_parts.py`, `docs/schemas/variorum-ast-v1.schema.json` and the builder/diff modules named in Turn 4 did not exist in `main` at the time (`995e8e10`).
- **Later built from this chat.** `docs/integration/variorum-coordinates.md` (grammar frozen 2026-11-29, C/S only, six tightening points), `tools/variorum_ast.py`, `tools/validate_coord.py`, and the validator wired into `tools/check.py` (see `2026-11-30-variorum-coordinate-gate.md`). Not present in the repository when this record was written: `tools/variorum_tokenizer.py`, `tools/check_parts.py`, the Loupe/Drawer prototype.

## Author decisions (stated by him)

**Release and posting**
- 2026-11-28 (Turn 1): "My instinct right now is to, on Instagram at least" release all the originals as posts, one at a time. He did not name other platforms ("I don't know what else").
- 2026-11-28 (Turn 1): a second round of posts pairs each original with its revision. Stated as the plan, with the specifics left to the assistant.
- 2026-11-28 (Turn 1): the social release of each piece is to be tracked by the system too, as he does the work.
- 2026-11-28 (Turn 1): the poems are returned to, reviewed, revised and released on "the platforms that we're building" and also on social.

**Archive model**
- 2026-11-28 (Turn 1): the original sequence comes from a journal written through in order, over ten years ago; the journal no longer exists.
- 2026-11-28 (Turn 1): the original number is to be filled out to 100 poems, and all of them numbered; he wants a "sort of Dewey Decimal System" for the poems.
- 2026-11-28 (Turn 1): the original set gets "revisions upon revisions"; the filler-in set (to reach 100) also gets revisions; revisions continue indefinitely ("maybe I'll return to it again in 10 years").
- 2026-11-28 (Turn 1): in-text citations, notes and footnotes are part of the project.
- 2026-11-28 (Turn 1): the system must reference every level: collection, piece, paragraph, sentence, line, each part of each word, and each character.
- 2026-11-28 (Turn 2): the original set and the filled-in set are different to him ("bc they're different to me"); he asks whether they should be delineated. The question is not a decision; the C/S answer was given by the assistant and he went on to ask for the schema and numbering built on it.
- 2026-11-28 (Turn 2): he asked for three things, all of which he selected from the offered options: the JSON and database schema for the 7-layer coordinates, the 100-poem numbering and interpolation strategy, and a test of the citation system on one of his actual poems.

**Studio / tooling**
- 2026-11-28 (Turn 3): he selected all three offered next steps: write the Python tokenizer for the JSON AST; design the UI layout for rendering coordinates and footnotes; draft the `check_parts.py` validation rules. He approved tool execution.
- 2026-11-28 (Turn 4): he selected both offered next steps: wire `tools/check_parts.py` into `tools/ci_local.py` alongside `tools/variorum_ast_builder.py`, and prototype the interactive HTML/CSS component for the Sub-Word Loupe and Apparatus Drawer against `site/index.html`.

**Other**
- 2026-11-28 (Turn 5): "Post this chat as an GitHub issue preserving all data" (the instruction that produced issue #200).

## Left open by the author

- Which platforms besides Instagram: "I don't know what else"; "for all of my non my unknowns, this is part of what you'll be helping me decide."
- How many original poems there are: "I forget what it is. It might be 60 something. It might be 50 something." (The 64 / 36 split in the transcript is the assistant's estimate.)
- How to release and number the poems generally: he asked for help deciding ("how to release them").
- Whether the original set and the filled-in set are numbered as separate ranges or interleaved: he only stated that they differ for him; no choice between the two sequencing models is recorded from him.

## Plan / next steps

- Suggestion (assistant, Turn 1): number Round 1 originals with their final 001-100 slots, leaving visible gaps for the filler poems; or release in 10-poem batches; Round 2 as a 4-slide carousel; filler poems revealed as "Interpolations".
- Suggestion (assistant, Turn 1): three surfaces: the web hub (interactive variorum), Instagram plus Threads/Bluesky (carousels and micro-citations), and Substack or Ghost plus Are.na (serialized dispatches and an index channel).
- Suggestion (assistant, Turn 2): interleaved/suture sequencing so `C01`-`C64` stay in notebook order while filler poems occupy slots between them.
- Suggestion (assistant, Turn 4 checklist): regenerate `MANIFEST.sha256` after embedding the component; engine update in `versforms` as a reviewed change to `site/shell.html` with its hash in `shell.json`, verified with `node --test tests/public-reader.test.mjs`; replace demo data with compiled AST and public-filtered notes from `tools/build_public.py`.
- Suggestion (assistant, comment 3, 2026-11-29): a ranked-queue plan: (0) resolve the builder name and store (one builder, `tools/variorum_ast.py` per #198; ASTs as `vf_docs` collections, no new D1 tables); (1) write `docs/schemas/variorum-ast-v1.schema.json`; (2) land `tools/check_parts.py` R1-R8 with `source/parts.json` parity as skip-with-warning; (3) wire a `check-parts` suite into `tools/ci_local.py` with a test of its presence and absence; (4) build the Loupe/Drawer in `site/index.html` reusing the existing `#loupe` and `.apparatus` patterns; (5) tests and acceptance on a p001 fixture, local CI as the gate. It states that the C/S siglum is locked and does not re-plan #198. This comment's attribution (author or assistant) is not certain; it is treated here as an assistant plan.
- Author-directed: the Turn 3 and Turn 4 selections above (tokenizer, UI layout, check rules, wiring, loupe prototype). Per the plan comment these were not built as drafted: the draft's imports of missing modules and its premise about `ci_local.py` do not hold against `main`.
- Next (from later records): the Loupe/Drawer UI and the AST store note (`docs/integration/variorum-ast-store.md`) remain open; the validator work already landed is recorded in `2026-11-30-variorum-coordinate-gate.md`.

## Status

- Chat finished as a design session; its draft code was never committed from the transcript. The coordinate grammar and validator were rebuilt in the repository under issue #198; `check_parts.py`, its `ci_local.py` suite and the sub-word loupe UI are unbuilt.
- Related issues: #198 (architecture review), #199 (archival witnesses).
