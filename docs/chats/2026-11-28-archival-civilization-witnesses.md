# Archival civilization, witness triangulation, composition vs. digitization clock, critic-operators and macOS harvester

| | |
|---|---|
| Chat | [Issue #199](https://github.com/4444J99/journal-handwritten-web/issues/199) (notebook chat held 2026-11-28; filed 2026-11-29) |
| Last activity | 2026-11-29 (America/New_York); last comment 2026-11-29 21:37 |
| Repository | `4444J99/journal-handwritten-web` |
| Basis of this record | issue body and all comments, read 2026-12-01 |
| Status | Chat externalized as a verbatim record; a plan comment found most of the pipeline already built and listed the author-gated items; no build from this issue itself. |

## Produced
- The issue body is a verbatim export of a six-turn notebook chat (the `versforms` notebook). Turn 6 has no recorded assistant answer.
- Assistant framing (turn 1): three layers, namely the material archive (`journal-handwritten-web`, `versforms`), a rhetorical and multimodal engine (`linguistic-atomization-framework` and generative projections), and a parameterized critical apparatus (`discourse-of-course`, `chaucer-canterbury`, `narratological-algorithmic-lenses`).
- Witness-source table (turn 1): diary scans give relative page order; library photos give a hard terminus ante quem through EXIF date; notes give a parallel composition window. Proposed a `stratum_witnesses` join table with witness roles (`codex_scan`, `photo_witness`, `os_note_fragment`), and two ways to classify original-era notes in the C/S taxonomy.
- Minimum standard before posting (turn 1): stable piece and witness IDs with SHA-256 of every scan and photo, raw EXIF harvest then a scrubbed public export, the shared-surface safety check (a page holding two poems), and a date-confidence object (`date_earliest`, `date_latest`, `date_basis`). Full AST population and TEI export may be deferred.
- Critic-operator method (turn 1): calibrate a `CRITIC_DEFINITION` from a critic's primary texts, validate on held-out essays in the pattern of the `chaucer-canterbury` operator work, and feed the operator the AST, rhetoric metrics and revision diffs.
- Chronological model (turns 2-3): physical codex order plus amalgamated chronological order. A three-part date record (hard bound, interpolated window, chronological cohort) with a proportional interpolation formula. After the author's correction in turn 3, the scan date is a digitization timestamp only (`digitized_at`) and never a drafting bound ("Two clocks": composition clock from photos and notes, digitization clock from scans). Unanchored head and tail are extrapolated from observed days-per-page and tagged `extrapolated_head` / `extrapolated_tail`.
- A per-piece witness and chronology JSON block (turn 3), with fields for scan, photo witnesses (including a textual-state value), linked notes (with a relation value) and a chronology block with an amalgamated sort key.
- A claimed EXIF trap in `tools/variorum_social_projection.py` (scan day stamped as photo day); the plan comment later found that script does not exist.
- A four-stage local pipeline (turn 4), with a harvester script that reads Apple Photos through `osxphotos` and Apple Notes through JXA, writing into `archive/intake/`: Stage 1 harvest (`tools/harvest_macos_witnesses.py`), Stage 2 OCR and candidate matching (`tools/match_witnesses.py`, all links `pending_review`), Stage 3 chronology (`tools/build_chronology.py` writing `source/chronology.json`), Stage 4 Instagram Round 1 projection. The assistant stated it cannot reach the local machine from the notebook.
- Chat externalization options (turn 5): one branch and PR per chat under `docs/chats/` with merge to `main`, and a table of four notebook chats with completeness of each. Two execution paths were offered.
- Comment 2026-11-30 02:37 (posted under the owner's account; plan text is assistant-style, see Status), "Implementation plan, ranked-queue loop", verified against `main` at `995e8e10`:
  - Already exist: `tools/match_witnesses.py` (1,223 lines), `tools/build_chronology.py` (512 lines, with both sort orders and the two-clock rule in code), `tools/export_round1_projection.py` (the real projection script, metadata-free JPEG rebuild, co-tenant isolation), and tests for each plus `tests/e2e_witness/`.
  - Wrong or superseded in the record: `tools/variorum_social_projection.py` does not exist; `archive/` does not exist; the harvester is not to be written in this repository (per the 2026-11-25 decisions, device capture stays in a private capture repository and raw exports stay in non-git custody).
  - Not yet existing: `source/chronology.json`, `source/witness_links.json` (no harvest or confirmation has run), the `stratum_witnesses` table and the `witness_role` taxonomy.
  - Repository figures confirmed: 126 pieces in `source/canonical.json`, 123 scans in `site/img/p/`, shared surface `diary62a` (p001 and p126).
  - Plan steps 0-7: reconcile with the Nov 24-25 implementation; externalize this chat (`docs/chats/` file with a provenance header, PR, merge); resolve the siglum question as an author decision; check the link schema for the role, textual-state and relation values; the harvest is author-gated human work; run the pipeline end to end once intake exists; test the two-clock rule and caption honesty; acceptance (`tools/check.py`, `tools/ci_local.py`, public-safe outputs).
  - Out of scope: critic-operator calibration (separate repositories), the #198 and #200 builds, any harvester code here.

## Author decisions (stated by him)
All dates are 2026-11-28 (the chat's turns); the comment of 2026-11-30 holds no statement of his.

**Release and posting**
- First thing to release on Instagram: "per post, for now, the original scans of the poems along with any photos I have of the poems".
- Metadata for every image must reach a standard before he starts posting the original scans. It "can get corrected or changed later", it only needs to reach a standard.

**Archive model**
- Sources to combine: the diary scans, photos from his photo library, and his notes app. Take metadata from the photos, take the timeline of when the scans were made, and compare when each photo was taken with where the page sits in the scan sequence to amalgamate dates.
- Concept: build an "archival civilization" around the work (in the manner of a canonical work whose growth is traced). Three avenues: the work itself, the archiving process (used for rhetorical experiments), and the academic literature and critique around it.
- Notes-app poem pieces should be collected and worked into the hand-written poems, since they were made around the same time as the originals and belong to the project.
- Each photo's and poem's metadata should generate music, visual and other content, and each version (revision, change of canvas) generates different content.
- Dating basis (turn 2): all scans were made on the same day, once the journal was completed, so they only amalgamate dates. Phone photos are spread apart and indicate when a poem may have been drafted (not every poem has one); "we could take our best guesses". Notes are "slipped in chronologically" by their creation dates against the amalgamated dates.
- Turn 3 (corrects the scan-date assumption in turn 2): "Both the notes and the photos are going to greatly predate the scans." The assistant then separated the composition clock from the digitization clock.
- Turn 4: the photos and notes are local on his laptop, and he expects to interact with both apps, pull and process them.

**Critical apparatus**
- The critical work lives in the repository `discourse-of-course` and pairs with the `chaucer` repository work. It "can't be just AI-generated reviews and critiques".
- Method: look at writers in those disciplines and derive "through sort of mathematical statistics and algorithms" how they write criticism. The example he gave was Harold Bloom, with Pauline Kael mentioned first and then set aside because she is not a poet. Take the critic apart, then give the author's work to the algorithmic version, which generates pieces in conversation with the literary tradition.
- Conceptual aim (turn 2): looking backward is studying someone who is dead. Give the unknown author the attention the canon's writers receive; here the unknown happens to be himself.

**Other** (chat externalization)
- Turn 5: he wants all the notebook's chat sessions externalized on GitHub so other agents can use the brainstorming and research. His thought, worded tentatively: "we commit each chat as separate branches perhaps, or something".
- Turn 6: "proceed with most logical and most complete path. Always allow". He answered the assistant's two offered paths (Chat 4 only, or all four chats as a baseline with partial ones tagged) without naming either; no assistant response was recorded.

## Left open by the author
- Which genesis class the original-era notes take: a third siglum `N`, or counting inside the C/S classes with a source-medium tag, and whether they count in the 100-poem slots. The assistant asked at the end of turn 2; his reply (turn 3) answered only about dates. The plan comment confirms the question is still open.
- Which Photos album or date range and which Notes folder to harvest: asked at the end of turn 4; not answered in this issue.
- Whether he wants the harvest script written: asked at the end of turn 3 (exports already local or not); his turn-4 answer said only that the data is local and processable.
- The "most logical and most complete path" in turn 6 left the choice between the two externalization paths to the assistant.
- Turn 1 phrasing left tentative: "Does this make sense?" (a question, not a decision).

## Plan / next steps
- Suggestion (assistant, turn 1): lock the minimum metadata standard before the first post; define a JSON schema and an ingestion pass pairing scans with photo EXIF and note timestamps.
- Suggestion (assistant, turns 3-4): split witness metadata into a geometry witness and a chronological witness; four-stage local pipeline with human confirmation of every link before the chronology is built.
- Suggestion (assistant, turn 5): branch per chat under `docs/chats/` in this repository, merge to `main`, optional tags; start with chat 4, or push all four as baselines.
- Suggestion (assistant, plan comment): externalize this chat (step 1); present the siglum question to the author and record his answer in `docs/plan.md` (step 2); verify the link schema carries the roles and relations (step 3); harvest as an author-gated task outside this repository (step 4); then run `match_witnesses.py`, the link confirmation, `build_chronology.py` and `export_round1_projection.py` (step 5); add two-clock and caption-honesty tests (step 6).
- Author-directed: externalize the notebook chats to GitHub for other agents (turn 5); proceed on the most complete path (turn 6).

## Status
- Open: siglum question and harvest scope await the author; confirmed witness links and chronology data do not exist yet; the externalization step was planned but not recorded as done in this issue.
