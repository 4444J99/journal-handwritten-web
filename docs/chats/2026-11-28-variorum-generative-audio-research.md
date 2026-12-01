# Variorum generative audio: research dive and filed chat record

| | |
|---|---|
| Chat | [Issue #204](https://github.com/4444J99/journal-handwritten-web/issues/204) (chat date 2026-11-28; notebook `versforms`) |
| Last activity | 2026-11-29 (America/New_York; the issue's last update is 2026-11-30 04:38 UTC) |
| Repository | 4444J99/journal-handwritten-web |
| Basis of this record | Issue body and all comments, read 2026-12-01 |
| Status | Research filed as an issue; an implementation plan was posted as a comment; no code, schema or audio from it exists in the repository yet. |

The issue holds four author turns and three large assistant-generated posts (a mapping proposal, a deep-research report, a workbench summary), plus a later plan comment written by the assistant. Only the four author turns are the author's own words.

## Produced
- Turn 1 (assistant): a proposal mapping the variorum's 7-layer coordinates, capture geometry and apparatus notes onto a deterministic generative-audio engine. Six areas: macro-timbre by genesis class and stratum; spatial sonification from line bounding boxes; dual-axis counterpoint (spatial line clock vs sentence clock); sub-word rhythm and harmony from syllable, morpheme, punctuation and character nodes; stems for the r0/r1 witnesses with erasure and insertion events; a score-compiler pipeline from AST to score JSON keyed to canonical loci. It ended by offering a Python score-compiler for p001; the author did not answer that offer in the chat.
- Turn 2 (assistant): a research plan card for a deep-research dive; the author started it unchanged.
- Turn 3 Part 1 (issue body): deep-research report, executive synthesis, historical precedents (c. 1025 to 1986), contemporary systems (2012 to 2026), psychoacoustic guardrails from auditory-display theory.
- Turn 3 Part 2 (comment 1): benchmarks and failure modes of aligned tools (morpheme segmentation, syllabification, forced alignment), a tooling stack mapped to a five-layer architecture, 2026 web-audio constraints, and a five-point strategic blueprint:
  - dual-tier audio contract (offline bit-exact renders published to R2, plus an interactive browser tier; seeded PRNG from `ast_sha256`);
  - sub-word indexing upgrade;
  - forced-alignment standardization for the private voice repositories;
  - IIIF 3.0 and TEI timeline manifests alongside the AST;
  - separate Analytic Audit and Generative Score listening modes.
- Turn 3 Part 3 (comment 2): a 221-entry bibliography and a summary of an interactive `index.html` workbench. The workbench source exists only in the chat's canvas artifact, not in the transcript or the repository.
- Comment 3 (assistant-written plan, 2026-11-30): an "implementation plan, ranked-queue loop" with ten verification findings and steps 0 to 8, stated by its own text to be "one take, not a solidified plan". Findings recorded there:
  - the record was not yet filed under `docs/chats/`;
  - `audio_build/` exists as a voice and acquisition pilot, not a score compiler;
  - no variorum AST builder was found at the verified heads of the three repositories checked;
  - no `audio_realization` schema medium exists;
  - `tools/build_public.py` has no audio or R2 step.
- Nothing in this chat was posted publicly or merged.

## Author decisions (stated by him)
**Audio**
- 2026-11-28 (Turn 1): wants the information derived from the metadata and logistics of the poetry collection's variorum pieces used "to create generative scores of audio for the work". Stated as a direction; no parameters, tools or formats were specified by him.
- 2026-11-28 (Turn 2): wants a deep research dive on "systems like this" that existed in the past, exist now, and "all the tools that align with it".
- 2026-11-28 (Turn 3): "Start research" (accepted the assistant's research plan as proposed).

**Other**
- 2026-11-29 (Turn 4): instruction to post the chat as a GitHub issue "preserving all data". Carried out as this issue.

## Left open by the author
- Nothing was stated as open by him. The chat records no author reply to the offer to build a p001 score compiler, and no author statement on any tool, license or architecture choice.
- The plan comment says several calls remain "his": license decisions on Strudel (GPL-3.0) and RNBO (commercial licence), any work in the private voice repositories, and the choice of fixture poem. These are the assistant's framing, not his words.

## Plan / next steps
- Suggestion (assistant, Turn 1): build a Python score compiler that turns the p001 AST and bipartite diff report into a deterministic WebAudio, Tone.js or MIDI event schedule.
- Suggestion (assistant, blueprint): the five-point blueprint above, applied across the journal, `versforms`, the linguistic framework and the private voice repositories.
- Suggestion (assistant, plan comment), ranked steps:
  - Step 0: file this chat under `docs/chats/2026-11-28-variorum-generative-audio-research/` with the workbench's external-artifact status noted.
  - Step 1: `audio_build/score_compiler.py` with a schema and a determinism test.
  - Step 2: dual-tier audio contract (seeded PRNG, offline render in `tools/build_public.py`, interactive WASM tier in `versforms`).
  - Step 3: sub-word upgrade (MorphSeg and Morfessor, Prosodic 3 instead of pyphen) where that module is located.
  - Step 4: a handoff note only for the private voice repositories.
  - Step 5: IIIF 3.0 and TEI timeline manifests, with the shared-surface region masked.
  - Step 6: Analytic Audit and Generative Score modes in the reader.
  - Step 7: name the `audio_realization` medium in the schema.
  - Step 8: an `audio` suite in `tools/ci_local.py`.
- Suggestion (assistant, plan comment): explicitly out of scope are issues #198 to #203, corpus ingestion, voice-bank work, and adoption of Strudel or RNBO.
- Author-directed: none beyond the research and the filing already done.

## Status
- Research complete and filed; implementation plan posted but not started; no author decision on building any of it is recorded in this chat.
