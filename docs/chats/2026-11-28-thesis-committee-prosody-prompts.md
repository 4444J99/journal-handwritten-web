# Thesis committee of eleven poets: prosody dossier protocol and research prompts

| | |
|---|---|
| Chat | [Issue #203](https://github.com/4444J99/journal-handwritten-web/issues/203) (chat held 2026-11-28; filed as an issue 2026-11-29) |
| Last activity | 2026-11-29 (America/New_York); the issue's last update was 2026-11-30T04:09:35Z, the implementation-plan comment |
| Repository | `4444J99/journal-handwritten-web` |
| Basis of this record | issue body and all comments, read 2026-12-01 |
| Status | Open - prompts written and filed; no dossier has been run and no committee files exist in the repository. |

## Produced

All of this is assistant output. The author's turns in the chat are five short messages.

- **Turn 1 (assistant):** a mapping of the eleven named poets (Frost, Dickinson, Stevens, Eliot, Larkin, Shakespeare, Dante, Chaucer, Cummings, Whitman, Joyce) to craft instincts and to parts of the variorum and LingFrame architecture. It sorted them along three axes: spoken meter and architectural scale, typographic and sub-word fracture, and self-revision and apparatus. It listed three tensions inside the group, and four revision "passes" (Frost, Larkin, Dickinson/Cummings, Chaucer/Shakespeare). It also suggested giving `S` (Supplementum) slots formal anchors and adding public-domain texts to a LingFrame benchmark corpus.
- **Turn 2 (assistant):** a six-part standardized dossier protocol per author: body of work, prosodic mechanics, multi-level diction profile, craft axioms/algorithms/diagnostics, holdout scansion proof, committee seat and pairings. It also gave a four-wave research roadmap for the eleven (Wave 1: Chaucer, Dante, Shakespeare, Frost; Wave 2: Dickinson, Larkin; Wave 3: Whitman, Cummings, Stevens; Wave 4: Eliot, Joyce). It proposed a split between committee members (`role: "craft_peer"`, inside the studio) and critics (`discourse-of-course`, outside it), serializing through a shared operator-profile schema.
- **Turn 3 (assistant):** one reusable "Universal Author-Operator & Prosody Deep Research Prompt".
  - It takes five input parameters: target author, language and era, focal works, contrasting committee peer, and writing context.
  - It carries five epistemic rules: no anthology clichés, empirical separation of rules from proof, edition and copyright precision, honest uncertainty, workshop utility.
  - It requires a 7-section dossier, the seventh being a machine-readable YAML operator-profile stub.
  - A quick-fill matrix gives parameter presets for all eleven authors, each with a contrasting peer.
- **Turn 4 (assistant, in comment 1):** eleven standalone per-author prompts (Frost, Dickinson, Stevens, Eliot, Larkin, Shakespeare, Dante, Chaucer, Cummings, Whitman, Joyce). Each has an author-specific research mandate and the same 7-section structure and YAML stub. Suggested save location: `docs/committee/<author_slug>.md`, with each stub extracted to an operator-profile directory.
- **Turn 5:** the author's request to file the chat as an issue; the issue body (Turns 1-3) and comment 1 (Turns 4-5) are the result.
- **Comment 2 (2026-11-30, implementation plan, assistant-written under the author's account):** a ranked-queue plan with verification findings, 7 steps (0 to 6) and 8 acceptance checks. Findings recorded there, as stated by that comment:
  - `docs/committee/` does not exist.
  - The three schemas the record cites (`operator-profile.v1`, `apparatus-event.v1`, `variorum-ast.v1`) exist nowhere in the estate.
  - The variorum coordinate layers (`.s`, `.m`, `.p`, `.c`) are not implemented machinery; no AST builder or `check_parts.py` exists yet.
  - The LingFrame corpus confirms only 4 of the 11 authors (Chaucer, Dante, Shakespeare, Joyce).
  - The two pattern sources (`AUTHOR_DEFINITION` in chaucer-canterbury, Axioms in narratological-algorithmic-lenses) are real.
  - The filing step: the plan reads the issue as a chat record and proposes filing it under `docs/chats/` in the repository's existing shape.
  - The discourse-of-course code search for `craft_peer` was rate-limited, so that one claim is unverified.

## Author decisions (stated by him)

**Other**
- The eleven poets are his inspiration for his verse writing (Turn 1, 2026-11-28). He listed them as such without further instruction.
- Beyond "inspiration", he wants the poets to act as "touchstones", "spirit guides", "like my thesis committee" and "my peers that are the people I'm working towards" (Turn 2).
- Critics are a separate group that creates discourse; the poets are to help him shape the work, "not just talk about the criticism of it" (Turn 2). This is the committee (craft peers) versus critics split.
- He said yes "to everything you're suggesting" from Turn 1 (Turn 2): the `S` formal anchors, the LingFrame benchmark, the revision-lens passes and the other operationalizing suggestions in that turn.
- He wants individual author research per poet: deep research on prosody and "an analysis of just their bodies of work" (Turn 2).
- He asked for one universal prompt for carrying out the per-author research (Turn 3). He then asked for one prompt per author (Turn 4), so the eleven prompts are the form he chose to receive.
- He wants the full chat posted as a GitHub issue "preserving all data" (Turn 5).

## Left open by the author

- Which committee member opens as Dossier #1. The assistant asked him to choose among Frost, Dante and Dickinson (end of Turn 2); his next message asked for the universal prompt instead and did not answer.
- Nothing else is worded by him as undecided.

## Plan / next steps

- Suggestion (assistant, Turn 2): run the dossiers in the four-wave order above rather than all eleven at once.
- Suggestion (assistant, Turn 3): run the prompts in a deep-research tool, save each dossier as `docs/committee/<author_slug>.md` and extract each YAML stub.
- Suggestion (assistant, Turn 3): once two dossiers exist (for example Frost and Dickinson), feed both stubs and one `r0` draft into a two-voice Script Doctor pass.
- Suggestion (assistant, comment 2, Step 0): file the chat verbatim under `docs/chats/2026-11-28-thesis-committee-prosody-prompts/` with an `issues.json`.
- Suggestion (assistant, comment 2, Step 1): create `docs/committee/` with a charter stating the `craft_peer` / `critic` split and 11 seat stubs marked not-started.
- Suggestion (assistant, comment 2, Step 2): create `schemas/operator-profile.v1.schema.json` from the Section 7 YAML shape, with `role` limited to `craft_peer`; keep it in the journal repository rather than moving it to the schema-definitions repository without the author's call.
- Suggestion (assistant, comment 2, Step 3): execute Dossier #1 for Frost first, then Dante, then Dickinson, validate its stub against the new schema, and mark metric steps blocked on #198 (the AST builder) as not run.
- Suggestion (assistant, comment 2, Step 4): add a `committee` suite to `tools/ci_local.py` that validates stubs against the schema, checks all 7 section headings, and asserts `role` is `craft_peer`.
- Suggestion (assistant, comment 2, Step 5): write `docs/committee/corpus-gaps.md` listing the 4 present and 7 absent corpora and stating that Larkin, still under copyright, stays out of the calibration corpus. This is a worklist only; no ingestion.
- Suggestion (assistant, comment 2, Step 6): a Frost-versus-Stevens two-voice consultation on a real `r0` draft, only if the Stevens dossier exists; otherwise record an explicit deferral.
- Suggestion (assistant, comment 2): out of scope for this issue are #198 to #202, TEI export, critic machinery and LingFrame corpus ingestion.
- Author-directed: none beyond filing the chat (Turn 5); the plan comment states it is one take that needs further hardening.

## Status

Open. The protocol, universal prompt and eleven author prompts exist only as text in issue #203. No dossier, schema, committee directory or validation suite has been created in the repository, and the choice of first dossier is unanswered.
