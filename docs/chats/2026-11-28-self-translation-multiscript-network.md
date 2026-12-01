# Self-translation, multi-script generative music and collaborator network (2026-11-28)

| | |
|---|---|
| Chat | [Issue #201](https://github.com/4444J99/journal-handwritten-web/issues/201) |
| Last activity | 2026-11-29 (America/New_York); the chat itself is dated 2026-11-28, the last comment was posted 2026-11-29 22:03 |
| Repository | 4444J99/journal-handwritten-web |
| Basis of this record | issue body and all comments, read 2026-12-01 |
| Status | Open. Chat filed as an issue; one implementation-plan comment exists; no pilot language, poem or collaborator chosen; no build recorded. |

## Produced
- A three-turn notebook chat (notebook `versforms`), exported verbatim into the issue body. No code or files were produced by the chat itself.
- Assistant analysis of how other scripts would change the generative audio layers: right-to-left stereo reversal, vertical CJK swapping time and pitch axes, mora-timed versus stress-timed rhythm, quantitative vowel length, agglutinative affix chains as filter modulation, Semitic root templates, grammatical-feature envelopes, and literal versus creative translation as parallel stems.
- Assistant proposal of two schema extensions: stratum codes carrying a BCP-47 language/script tag and a translation mode (literal or creative) linked to a parent stratum; and separating grapheme clusters from phonology at coordinate levels 6-7 (abjads, abugidas, logographs).
- Assistant outline of collaborator tiers (script teacher, native reader, poet-editor), a source-hash staleness check, author/collaborator/public permission tiers, and a per-stratum credit and consent block. It named `hand-script`'s `renderings.py` as the existing pattern.
- A comment (posted under the repository owner's account, in the form of an automated planning pass) with a nine-step plan (Steps 0-8), acceptance checks and a "does not do" list. Its verification findings, at main `995e8e10`:
  - The record's stratum vocabulary (`stratum_id`, `parent_stratum_uid`, `apparatus_notes`) has zero hits in live code; the live variorum model uses parts, composites and revisions (`studio/variorum-model.mjs`).
  - A live `schemas/script-realization.schema.json` (with `tools/script_realizations.py` and `tests/test_script_realizations.py`) already has `language`, `script`, `mode`, `parent` (content hash), `authors[]` and `sourceLineIds`; the real gaps are a literal/creative field, grapheme/phonology coordinates, audio direction/rhythm parameters, and consent/credit fields.
  - `linguistic-atomization-framework` (LingFrame) exists; verified at README level only.
  - `src/hand_script/renderings.py` exists with a `native_reader_reviewed` gate, `source_sha256` staleness and three permission tiers.
  - `audio_build/INTERFACE.md` describes session manifests only, none of the grid inputs the audio table assumes.
  - `release/public.json` is still empty; no TEI export code exists.

## Author decisions (stated by him)
**Other** (all 2026-11-28)
- He wants to do self-translation himself: translate a poem into other languages and scripts, learning those scripts in the process ("this is something I want to do myself").
- Aim stated as translating "into all the other scripts"; he expects the generated music to sound completely different per script.
- He wants to use the translation work to reach out to people who speak the language or write the script (authors, editors) to collaborate and build a network.
- Instruction (Turn 3): post the chat as a GitHub issue "preserving all data".

## Left open by the author
- He said he is "sure there's other things" he is not considering yet about what this enables; no further specification.
- He did not answer the assistant's questions: which first target language and script to pilot, and which kind of collaborator to invite first.

## Plan / next steps
- Suggestion (assistant): pilot one existing poem in one script as literal and creative twins, designing the multi-script schema extension around that example.
- Suggestion (assistant): back-translate the creative rendering into English as a further draft (the "boomerang").
- Suggestion (assistant): hand-write the translation on practice sheets and scan it as a physical witness.
- Suggestion (assistant): feed original-versus-translation differences to the critic operators in `discourse-of-course`; pair translated strata with `vox` and `speech-score-engine`.
- Suggestion (assistant): per-stratum credit block recording who owns a translated text, how they are credited, and consent to public audio scores.
- Suggestion (assistant, comment plan): extend the existing script-realization schema additively with a `fidelity` field (literal/creative), grapheme-cluster and syllable-weight fields, a `direction` field, and `audio_score_consent` and `credit` fields; extend the validator, tests and `tools/ci_local.py`.
- Suggestion (assistant, comment plan): pilot p001 into Japanese kana with literal and creative twins sharing one parent hash, then the back-translation; kana practice sheet and native-reader gate; script-aware mapping in `audio_build` after reading `render.py` and `dsp.py`; collaborator packet; LingFrame divergence map; nothing published.
- Suggestion (assistant, comment plan): author decisions requested - pilot language/script (recommended Japanese kana), pilot poem (recommended p001), fidelity as a new field or a `mode` value (recommended new field), first collaborator type (recommended native poet-translator).

## Status
- Open and unplanned beyond the comment; the four decisions requested in the comment are unanswered in the issue.
