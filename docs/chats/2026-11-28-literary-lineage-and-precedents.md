# Literary lineage and precedents (2026-11-28)

| | |
|---|---|
| Chat | [Issue #202](https://github.com/4444J99/journal-handwritten-web/issues/202) |
| Last activity | 2026-11-29 (America/New_York); the chat itself is dated 2026-11-28, the last comment was posted 2026-11-29 22:36 |
| Repository | 4444J99/journal-handwritten-web |
| Basis of this record | issue body and all comments, read 2026-12-01 |
| Status | Open. Chat filed as an issue; one implementation-plan comment exists; no cluster chosen; no build recorded. |

## Produced
- A three-turn notebook chat (notebook `versforms`), exported verbatim into the issue body. No code or files were produced by the chat itself.
- Assistant mapping of three lineages onto the project: *Leaves of Grass* (perpetual self-variorum), *Ulysses* (coordinate grid, built-in apparatus), *Finnegans Wake* (sub-word atomization, public work in progress, polyphony).
- Assistant survey of wider precedents in four clusters:
  - Perpetual self-variorums and strata books: Montaigne's Bordeaux copy, Pessoa, Dickinson's fascicles, Benjamin's Arcades Project, Pound's Cantos and bpNichol's Martyrology.
  - Apparatus as artwork: Carson's Nox, Pope's Dunciad Variorum, Nabokov's Pale Fire, Danielewski's House of Leaves.
  - Translation, procedural and text-to-music engines: Beckett and the Beckett Digital Manuscript Project, Hofstadter and Weinberger on translation, Queneau and Oulipo, Cage's Roaratorio.
  - Forensic self-archiving and character-addressed software: On Kawara, Ted Nelson's Xanadu, digital scholarly editions (Whitman Archive, Blake Archive, Infinite Ulysses).
- A comment (posted under the repository owner's account, in the form of an automated planning pass) with an eleven-step plan (Steps 0-10) and acceptance checks. Its verification findings, at main `995e8e10`:
  - No consolidated lineage document exists in `docs/`; the precedent material sits in research notes under `claude/`.
  - Precedent names occur only as words in prose, notes and data, not as mechanisms in code; "lineage" in code means data lineage.
  - No transclusion primitive, no Montaigne-style layer labels, no multi-translation comparison view and no daily timestamp ledger exist.
  - Sibling repositories `linguistic-atomization-framework`, `narratological-algorithmic-lenses`, `discourse-of-course` and `hand-script` are live and public.
  - Several code searches were rate-limited and are marked unverified.
  - The 2026-11-28 chat records are issues only and not yet filed under `docs/chats/`.

## Author decisions (stated by him)
**Other** (all 2026-11-28)
- On the three lineages, he did not want to single one out: "To me, it means all three" (Turn 2). His Turn 1 wording was "I won't specify, you tell me how".
- He wants to see what else exists that is like *Leaves of Grass* or like Joyce (Turn 2).
- Instruction (Turn 3): post the chat as a GitHub issue "preserving all data".

## Left open by the author
- He said he is "not tracking the difference" between the three lineages and so did not answer which is closest to the reading experience he wants.
- He did not answer which of the four precedent clusters is the sharpest blind spot or most useful to pursue.

## Plan / next steps
- Suggestion (assistant, comment plan): write `docs/lineage-and-precedents.md` as the consolidated map, one row per precedent naming the live mechanism by path, or "named-but-unbuilt" or "missing".
- Suggestion (assistant, comment plan): file the chat record under `docs/chats/` with an `issues.json`.
- Suggestion (assistant, comment plan): add an optional layer-label field on revisions in `studio/variorum-model.mjs` (Montaigne-style), without introducing a separate stratum model.
- Suggestion (assistant, comment plan): design note only for a transclusion primitive; specify a multi-translation comparison view that depends on the pilot in #201; record the Cage mapping against the audio work; propose (not build) a daily ledger; map the apparatus cluster onto existing planned work; keep `release/public.json` untouched.
- Suggestion (assistant, comment plan): author decisions requested - which cluster to pursue first (recommended Xanadu transclusion plus Montaigne labels); label vocabulary (`[A]`/`[B]`/`[C]` or derived from `r0`/`r1`/`r2`); whether a daily ledger is wanted; whether the Dunciad self-canonization stance goes into `docs/design-principles.md`.

## Status
- Open; the four decisions requested in the comment are unanswered in the issue, and none of the planned documents or fields is recorded as built.
- 2026-12-01: `docs/lineage-and-precedents.md` built (every precedent from the chat, with the repository mechanism by path or "missing"; paths checked by `tests/test_lineage_doc.py`). The layer-label field, transclusion, a multi-translation view and a daily ledger are not built; the first and last wait on his decisions.
