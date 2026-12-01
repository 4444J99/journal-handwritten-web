# Repository ecosystem interaction map (2026-11-29)

| | |
|---|---|
| Chat | [Issue #206](https://github.com/4444J99/journal-handwritten-web/issues/206) |
| Last activity | 2026-11-29 (America/New_York), 07:23 |
| Repository | 4444J99/journal-handwritten-web |
| Basis of this record | issue body and all comments, read 2026-12-01 |
| Status | Research map only; filed as an issue with no comments; the assistant's closing question is unanswered. |

## Produced
- A two-turn notebook chat (notebook `versforms`), exported verbatim into the issue body. The only output is a map; no code or files.
- A table of the nine repositories the author listed, grouped into four layers:
  - Material archive and publication: `journal-handwritten-web`, `versforms`. The only hard build pipeline is `journal-handwritten-web` to `versforms` via `tools/build_public.py`, `release/public.json` and R2 snapshots; page scans come from the scan repository.
  - Script, phonology and prosody: `hand-script` (split from `chaucer` on 2026-11-15), `chaucer`, `chaucer-canterbury`.
  - Computational analysis and criticism: `linguistic-atomization-framework`, `narratological-algorithmic-lenses`, `discourse-of-course`.
  - Knowledge substrate: `atomic-substrata` (dormant, marked plan-merge into a corpus hub).
- Assistant-noted seams and drift: overlap of Middle English phonology and scansion between `chaucer` and `chaucer-canterbury`; a practice-sheet module in `chaucer` that arguably belongs in `hand-script`; a scope description of `versforms` in the `chaucer-canterbury` README that does not match its role; the `journal-handwritten-web` README still describing the repository as private; the multi-lane expansion from a closed 100-poem `C`/`S` set to an open Grand Chronology.
- Additional interacting repositories the assistant listed, by cluster:
  - Upstream capture: the scan repository and its siblings `generative-multimedia-spatial-environment` and `timed-text-navigation-loop`; `tool-notes-docs-capture`; `media-ark`.
  - Theory and language siblings: `narratological-algorithmic-lenses--private`, `sema-metra--alchemica-mundi`, `ivi374ivi027-05`, `krypto-velamen`, `chthon-oneiros`.
  - Audio and voice: `vox`, `speech-score-engine`, `tool-audiovisual-postproduction`.
  - Contracts, governance and publishing: `schema-definitions`, `multi-repo-governance-toolkit`, `portvs`, `conversation-corpus-engine` (with `knowledge-corpus` and `doc`), `editorial-standards`, `essay-pipeline`, `public-process`.
- Tooling note in the issue: raw repository URLs were rejected by the GitHub tool, so links were normalized in the export.

## Author decisions (stated by him)
- None stated in the issue as decisions. His Turn 1 message lists nine repositories he sees interacting and says "there could be more"; this is a scoping statement, not a decision.
- Instruction (Turn 2, 2026-11-29): post the chat as a GitHub issue "preserving all data".

## Left open by the author
- He said there could be more interacting repositories than the nine he listed.

## Plan / next steps
- Suggestion (assistant): choose the next area among three: lock the JSON Schema contracts in `schema-definitions` (for the multi-lane Grand Chronology and `operator-profile.v1`); consolidate `chaucer` into `chaucer-canterbury` and `hand-script`; or define how the audio and media repositories plug into the variorum AST. The issue records no answer.
- Suggestion (assistant): correct the README scope and visibility drift noted above.

## Status
- Open as a reference map; no action recorded and no comments on the issue.
