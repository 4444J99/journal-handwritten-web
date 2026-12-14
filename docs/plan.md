# Handwritten journal: plan and state

## Chat records and decisions digest — 2026-12-01

Every open `chat` issue now has a record in `docs/chats/` (new: #198 to #204, #206, #207), and `docs/decisions.md` is the consolidated, dated list of what the author has stated and what he has left open. Agents read it instead of asking him again; a new chat that adds or changes a decision updates it in the same change as its record. No issue is closed by this work.

Next steps the records imply (suggestions unless marked author-directed; none is a decision):
- Facsimile lane (author-directed, #207): continue posting the notebook in notebook order from `diary1` on the lighter gate; record each post in `release/facsimile/posted.json`. Still the author's: whether any flagged page is removed from the public repository (posting them was ruled 2026-12-01, confirmed 2026-12-14, `release/facsimile/rulings.json`), posting pace, tags, cover slide, and the reel, tempo and MIDI choices listed in `docs/decisions.md` under "Left open".
- Genesis sigla (#198, #200): `C` and `S` are standardized; put the author's answer on the original-era Notes (a third siglum `N` or a source-medium tag inside `C`/`S`, #199) into this file and into `docs/sigla.md` (the lanes and the genesis sigla side by side, #455) once he gives it.
- Variorum build (#198, #200): the validator and coordinate rules are in place; the Loupe and notes drawer are in the reader (#229) and ship in the public build without notes (2026-12-06, see `docs/integration/reader-coordinates.md`); the AST store note and the ingestion of capture metadata are the open build items. A merge decision on the builder draft rests with the author.
- Witness harvest (#199): author-gated; needs his choice of Photos album or date range and Notes folder before any harvest runs outside this repository.
- Generative audio (#204, #207): a score compiler from the variorum data, and the audio options sheet in `docs/media-options.md`, wait on his tempo and track choices; the licence choices named in the #204 plan are his.
- Translation and scripts (#201): the pilot language and script, pilot poem and first collaborator type are his to choose before the schema extension is built.
- Craft committee (#203): the choice of the first dossier is his; no dossier work starts before it.
- Lineage and precedents (#202): the assistant's proposed design notes (transclusion, revision-layer labels, daily ledger) wait for his choice of cluster.
- Ecosystem map (#206): README scope and visibility drift noted in the record is a documentation fix; the choice of the next area among the three proposed is his.
- Keep `docs/decisions.md` and the chat records current at the end of every session (`CLAUDE.md`).

## Facsimile release — 2026-11-30

Author decisions (issue #207, 2026-11-29): release means the facsimile (scanned page as an Instagram carousel with its catalogue card), on a lighter four-check gate, in notebook order from `diary1`, one to two a day; Reserve is dropped; verification and copyright filing gate the later typeset Edition only. Tooling: `tools/facsimile_post.py` (package per page, queue in notebook order) and `tools/facsimile_gate.py` (the four checks); see `docs/facsimile.md`. Suggestions (Claude, not decided): square 1080 x 1080 slides; cover slide is the full page; flagged pages held in the queue until the author rules; location at city and device precision, never coordinates.

Facsimile launch (author, #253, 2026-11-30 / 12-01): page 1 posted 2026-11-30 (recorded in `release/facsimile/posted.json`). Posts only, one image per page on flat mid grey with a soft shadow, metadata in the caption only, five tags derived from the record, released in sets of three (cadence undecided). See `docs/decisions.md` and `docs/chats/2026-12-01-facsimile-launch-decisions.md`.

Translations (author, #201: literal and creative self-translations, published, with room for collaborators; "this is something I want to do myself"): structure only, no translated text. Contributor files in `source/translations/` align each line to the version's variorum line coordinates and bind to its source fingerprint; `tools/translations.py` validates them and builds `site/data/translations.json`; the reader's Versions menu shows a translation beside its source only when one exists. `tools/translation_audio.py` measures a translation's own text by writing system so every audio option of `tools/poem_audio.py` renders from it. See `docs/translations.md`. Open for the author: which poem, language and type come first, and who else translates.

Public content audit (WANTED, "show the work alone"; author's rule: no AI-written creative or interpretive text a reader sees): `tools/public_audit.py` checks the live or built site's lines against the author's readings and the facsimile packages' card, caption, tags and alt text against the record; report only. First run 2026-12-01: all 22 public lines of p001 are the author's reading; finding: `release/public.json` is empty while p001 is live (left for the author, since a later Edition post rebuilds the site from that list).

Card record (#222; author, #207: card as uniform textual data that will drive audio and visuals, wants meter, prosody, weather and planetary charting, dates estimated "like archaeologists"): `tools/card_fields.py` adds a computed `record` to each package's `card.json` (prosody, scan, planets, weather from a cache only, date estimate with evidence, provenance on every field); no slide shows it. See `docs/facsimile.md`, "The card record".

Verify tab (gate b of the typeset Edition): the Studio's **Verify** tab lists pieces by fewest lines left to verify and walks one piece line by line beside its scan region, one keypress per confirmation, writing the same review documents as the Review tab; see `docs/verify-flow.md`. Nothing is confirmed automatically or in bulk there.

Reel and audio options (author, #207: "i need to see them all"; options before design; tempo is the author's to decide): `tools/media_options.py` renders every reel movement A–E and V (versions in sequence, #38) x card placement (end, between stanzas, start) x 15 and 30 s as playable silent reels (the 1/4 metadata is a share of duration, #223), each audio loop, one stack per tempo and the MIDI files for a page, with none chosen; see `docs/media-options.md`. Open for the author: which reel options go further, where the card sits, reel length, tempo, which loops make the stack.

Reel and audio pairings (#255): `tools/reel_audio_pairs.py` lays each audio option (1–4, `tools/poem_audio.py`) at two tempos (30 and 60 BPM by default) under each reel movement A–E at 30 s and each card placement, as playable MP4s with one index page listing every pairing's parameters (poem 3/4 and card 1/4 of the running time, which ticks and pulse steps sound under the card); none chosen; see `docs/media-options.md`, "Pairings". Open for the author: which pairing goes further.

Sharpness options (author, #207 open decision 10; "High quality, no pixelation"): `tools/sharpness_options.py` renders never above true size, ink traced to vector outlines, and enlarged only as the blurred backdrop, for a page at 1080 x 1080 and 1135 x 1600 with pixel dimensions, none chosen; see `docs/sharpness-options.md`. Open for the author: which approach.

Audio and MIDI from a page's measurements (#219; #207 "Audio": every loop completes more than once, the syllable pulse ducks and pans and makes no sound, tempo is the author's, MIDI with every parameter): `tools/poem_audio.py` writes numbers-only measurements, then a JSON score, MIDI at 20/30/40/60/100 BPM and a standard-library WAV preview for four OPTIONS, none chosen; diary1 outputs in `audio_build/options/diary1/`; see `docs/audio/poem-audio.md`. Open for the author: tempo, which option or layers go further, pulse mode.

Prosody (#256): `tools/prosody.py` writes one measurements file per transcribed page, `source/prosody/<page>.json` (syllables per line by stanza, CMU stress per syllable with stated confidence, line and stanza counts, rhyme letters, caesura candidates; measurements only, no text). The card, its record, `tools/poem_audio.py` and `tools/media_options.py` read it and count nothing themselves; `tools/check.py` fails on a missing or stale file. See `docs/prosody.md`.

Pronunciation (#35 Phase 3; author: voice and ambience only from his own recorded voice): `tools/pronunciation.py` looks up every transcribed word in the CMU dictionary and never guesses; words with several pronunciations, unknown words, illegible readings and non-word tokens go to a Sound review queue that only his `audio_build/pronunciation/author.json` entries resolve. The committed `summary.json` is text-free (counts, forward and reversed diphone needs); the queue and the renderer's lexicon are local files. See `docs/audio/pronunciation.md`. Open for the author: the queued pronunciations (D03, D07, D13), and phones for "Minotaur" (respelled MIN-uh-tor in #207).

Facsimile colour system (#249; author, #207: page set red with a smaller sliver for the halves; card set one shared colour plus a smaller sliver per card): the colours are data in `release/facsimile/palette.json` with a `by_position` sliver rule, read by `tools/facsimile_post.py`; slides unchanged with the defaults. `tools/palette_options.py` renders the open choices (the grey value; cyan as the card-set colour) as labelled samples beside the default, none chosen; see `docs/facsimile.md`, "Colour system". Open for the author: the grey and the card-set colour.

Typeset edition (author, #207: "we'd want a publication version"; issue #220): `tools/build_edition.py` writes `site/edition/<piece>.html` for pieces whose top version has every line confirmed or corrected by the author (today `p001`), from the reader's data only, with the facsimile and catalogue card beneath, hidden until tapped, and a print stylesheet; pieces with any unverified line get no edition. See `docs/edition.md`. Suggestion (Claude, not decided): a link from the reader to the edition page.

Typeset post options (author, #253 decision 6: typeset is a separate post type with its own look; reference: typeset as the Woolfs would have; #207: options first; issue #414): `tools/typeset_post_options.py --piece p001` sets a verified piece's edition text seven ways as 1080 x 1350 JPEG posts (Libre Caslon Text, EB Garamond, IM FELL English, DejaVu Sans Mono; toned and white paper; folio and head rule or none), with a contact sheet labelling each by its parameters and font licences, none chosen; output git-ignored; see `docs/typeset-post.md`. Open for the author: the typeset post's look.

Piece census (author, #10: how many complete poems): `tools/piece_census.py` counts the catalog in `studio/data/review.json` by kind and status (54 complete poems, 4 complete songs, 42 drafts and fragments, 7 prose and letters, 19 note pieces; drafts of one piece counted once), lists the ids in any group with `--list`, and never reads poem text. The counts are the catalog's calls; the borderline calls (a final version against drafts, possible pairs, lines that may echo other sources) remain the author's.

Goal of 100 full poems (author, #63: edit the journal poems and write new ones, every edit kept as a version behind the newest): `tools/hundred_goal.py` counts toward the goal from `studio/data/review.json` and `source/canonical.json` (54 full poems, 46 still needed; fragments split into those with a later handwritten version over the journal page and those with the journal page only; new poems once they exist), and checks that every journal version still sits below the later versions of its piece (exit 2 if not). Ids and counts only, never poem text; the 100 is a goal, not a ceiling or a numbering (2026-11-25). Which version is final and when a fragment is a full poem remain the author's.

Edition readiness (#276): `tools/edition_readiness.py` reports every piece against the Edition gates (pool, lines verified, filed batch, shared scan) from the newest Studio export, nearest to publishable first, with the one next action for each, as text and a private HTML page; read-only. See `docs/edition.md`, "Readiness of every piece".

Stable addresses (author, #207: "URLs can change and that must be solved"): every page, piece, version and card has a permanent identifier (`vf-0001`, `vf-p001`, `vf-p001.2`; a card carries its page's), kept in `site/data/ids.json`; `site/data/redirects.json` holds every address the site has given out, append-only and checked against git history; `/id/<ID>` resolves (`site/id/`) and the reader forwards listed addresses. Tooling: `tools/permanent_ids.py`; see `docs/contracts/permanent-ids.md`. Suggestion (Claude, not decided): ship a copy filtered to published pieces with the public reader so `/id/` also resolves there.

Reel and audio options (author, #207: "i need to see them all"; options before design; tempo is the author's to decide): `tools/media_options.py` renders every reel movement (A–E, card placement and time/space layouts), each audio loop, one stack per tempo and the MIDI files for a page, with none chosen; see `docs/media-options.md`. Open for the author: which reel options go further, where the card sits, reel length, tempo, which loops make the stack.

## Public-by-design repository and multi-lane corpus — 2026-11-25

The author has locked two architectural decisions. `journal-handwritten-web` is public by design;
safety comes from custody separation: device capture stays in the private
`tool-notes-docs-capture`, raw exports stay outside all git repositories at
`/Volumes/Archive4T/Media/intake/versforms-witnesses/`, and only public-safe metadata enters this
repository. The corpus is multi-lane and unbounded: `C` is the physical notebook, `N` standalone
original-era Apple Notes, `P` unmatched photo witnesses, with further lanes possible.
`source/chronology.json` is the Grand Chronology across lanes; curated 100-piece arrangements and
Instagram Round 1 schedules are downstream projections, not a fixed `001..100` ceiling.
`digitized_at` remains scan provenance and never a composition-date bound.

This supersedes the older "private repository" and "100 full poems, numbered n/100" framing in
earlier sections without rewriting their history. See the
[session record](chats/2026-11-25-public-multilane-readme.md).

## Repository closeout (7 November 2026)

Source housekeeping/Variorum PRs143–148 and readerPR4 are merged. All runnable tests pass; the previous timeout fixture is corrected. Original branch histories are preserved, completed branches retired, and the active playground branch synchronized with main. [Closeout evidence](verification/repository-housekeeping-2026-11-07/README.md) records exact tested/integrated OIDs and recovery. GitHub Actions runner startup remains account-billing-blocked (#111); no checks are suppressed. No source verification, filing, physical-device acceptance or new poem release is inferred.

## Variorum implementation (7 November 2026)

The author's explicit implementation handoff supersedes earlier pending-decisions language. Variorum, author Builder, immutable history, promotion, publication parity and fenced recovery are implemented on feat/variorum-builder. [Delivery and verification](verification/variorum-2026-11-07/README.md) records package hashes, browser evidence and the pre-existing timeout-test failure. No live deployment or poem clearance was performed. Historical reconciliation below remains evidence, not a request to repeat resolved decisions.

## Reader navigation and About — November 6, 2026

The author reported poor menu discovery, triggering and control hierarchy, and asked to write an About explanation. The initial engineering proposal used a permanently visible text-labeled Menu launcher; it was not an approved visual design. He subsequently asked for three options before implementation, specified a mainly hidden menu with a small icon/drawing, and supplied a crown and heavy hamburger photograph for assessment. He accepted the assistant's recommendation of the bold hamburger launcher with a small handwritten `menu` label and the crown inside Menu/About, and approved a small backing with canvas/text color roles reversed. His later instruction to proceed resumes the original menu/About work. This dated update supersedes the earlier launcher proposal while preserving it as history.

The current implementation plan keeps full controls hidden until the compact launcher is opened and groups and labels them clearly. Separate About and How to explore destinations are an implementation choice within the accepted approach. The author's description belongs in `#about-author`, initially hidden and genuinely empty. Technical help may be maintained with the interface; no creative or interpretive About text is supplied on his behalf. See [the session record](chats/2026-11-06-reader-navigation-and-about.md), [design](superpowers/specs/2026-11-06-reader-menu-design.md) and [private writing brief](audience/about-writing-brief.md).

The inspected main is `9c0e9c565fb9d7bef3a68b21faa744010a401f60`; the local working folder is a snapshot, not a Git checkout. At this documentation pass, browser/integration results, generated-engine hash, manifest checks and remote delivery remain pending the integrator's closeout evidence. Existing poem clearance and exact-engine/Studio-pin activation requirements remain; this update does not select or publish a poem. Shared packet `2026-10-16-v1.1` / `2026-10-16-v1.1-r2` and its original files remain inaccessible. Earlier dated status and proposal sections below remain history.

## Author-directed publication fixes - November 6, 2026

This update supersedes earlier deferral/decision wording for three public metadata items and diary1 block 2. The author instructed removal of unpublished page IDs, blank optional handwriting-font provenance, omission of the global transcription status and completion of the four-line scan mapping before posting. The real posting builder already filters PAL/HF by exact selected membership. Public font name IDs 0/10 are now blanked, the global claim omitted, and diary1 block 2 canonical geometry repaired with original geometry retained for archival reconstruction. Existing release classification, filing and exact-output clearance gates remain. See [the session record](chats/2026-11-06-publication-metadata-diary1.md) for implementation and verification.


## Private integration update — November 6, 2026

This dated update supersedes earlier statements that the source foundation and
reader adapters were unimplemented. The integration reconstructs the missing
source/review/rebuild path, applies all 38 preserved reviews without changing raw
originals, retains 123 pages / 126 pieces / 156 versions / 2,190 line IDs, and
provides independent source and nine-collection database recovery. Original
missing generators and the reported T04 local patch were not recovered; their
bounded replacements are identified as new implementation.

Current source bindings include stanza boundaries and are checked against exact
selected versions. Reader, private notes/artifact workbenches, media provenance,
source regions and script/audio adapters share these identities. Exact-output
clearance binds files and revisions; fixture approval and outward execution are
separate. The private public-build candidate now excludes withheld PAL/HF
metadata. Missing geometry stays unavailable, with page/text fallback.

The release whitelist is still empty. The author retains classification, final
version, filing, public metadata/wording, device acceptance and final output
clearance. Creative choices, author recordings, new glyphs, avatar treatment and
clips remain unfulfilled. Historical dates do not create a new posting schedule.
Hosted Access/write checks and runner/account decisions remain separately owned.
No public deployment, new service, account change or retained-ref cleanup is part
of this integration.

The current evidence and issue-by-issue dispositions are linked from
[the integration closeout](chats/2026-11-06-integration-closeout.md). Earlier dated claims below remain historical evidence.

## Launch code reconciliation — 2026-11-06

This dated update supersedes the repository-status assertions in older sections, while retaining their history. Live private main was `ef3d263c455788c769547df9e1e6010a54b7719a`: PR #131 posting hardening and #119 T03 release packet had already merged. #119's account attribution does not establish an explicit owner keep/discard decision. The final alive work and README fix exist remotely at `eece4f56ffaae81500aaf94fd18852b2038e06d6`; #102 is now updated at `0561f712e0061db5317115097af72e874c9652d9`, retained as a draft private prototype with byte-identical atom reproduction and a passing 12-case local rendering matrix.

During final verification, PR #132 also merged as `6d5b34f77432a0aaeaaefef5ca0ee5762bb24169` and closed #123. The completion branch preserves its additional privacy/configuration fixes while retaining detached verification, conditional branch updates and immutable-SHA pushes. Both histories are retained.

The Release browser checks now have a passing, isolated local D1 run: Mark posted, Exposure, save/reload, touch-phone and desktop light/dark layouts, and refusal of a signed unlisted email. Exposure URL validation was corrected. These checks do not establish hosted save behavior or live Access policy. The live public page is blank/noindex and the studio presents Access login; authenticated Cloudflare runtime/bindings and deployed acceptance remain unverified. No publication or live poem classification was performed.

The [completion record](chats/2026-11-06-launch-completion.md) preserves exact commit IDs, PR #119 provenance, inaccessible sources and the verified owner-issue mapping. #104–#109, #111–#113 and #121 remain open. #110 is closed in GitHub, but receipt/ingestion of the optional photos is unverified. Missing original builders (#107), owner source correction (#121), publication choices, noindex, name/date, spending and account creation remain gated. Repository conflict markers were repaired without dropping historical plan content or unique session records.

Working document for the journal-handwritten-web project. Last updated 2026-11-06; dated earlier sections are historical.

## T06 identity and audience update — 2026-11-05 (America/New_York)

This dated addendum narrows the historical identity/audience items below; it does not approve a release or replace T03's clearance procedure. The current author-directed identity is `vers.forms`, public title `versforms`, public font `ajp-scribbles`; earlier naming candidates remain history. Account/email control and a custom domain are not established by an old availability result. The existing `versforms.pages.dev` endpoint is the no-spend destination option.

T06 prepared a private identity/status record, avatar provenance/T07 handoff, weekly posting/reply/review SOP, finite decision register, inactive optional-tool brief, later press criteria and a disposition for #4/#43/#49–#51/#57–#61/#70. See [the T06 packet](audience/README.md). The existing #61 research is retained; the first-12-poems no-analytics rule was proposed, not accepted, and #59's older scheduled-agent proposal is superseded. No optional automation is active.

The author still chooses account separation, slot/reply window, observation thresholds, all public copy, exposure response, exact scan use and optional tools. Avatar arm treatment awaits author/T07 review; inaccessible original/v2 sources are identified rather than regenerated. One future release consumes T03's exact version/output clearance and T07's approved media manifest. No account change, spending, outreach, issue closure, merge, deploy or public posting is authorized by this addendum.


> Repository copy of the claude.ai Project doc `claude/plan.md` as of 2026-10-28 (synced 2026-11-05). The Project doc is the working copy; this file is versioned here so each revision of the plan is kept. Per-chat plans and their status: `docs/chats/`.

## T03 preparation addendum — 2026-11-05

The [T03 release procedure](releases/t03-release-procedure.md), [author-decision packet](releases/t03-author-decisions.md), [sourced policy](releases/t03-policy-and-disposition.md) and [clearance contract](releases/release-clearance-contract.md) now use PR #101 head `e5ae157ef556690e73047e30225cad61c5484cf9`. The original `5d111c1` / `e0177fa` eight-file rehearsal is preserved at `release/packets/2026-11-05-t03-baseline/`; current output is at `release/packets/2026-11-05-t03-current/`. Baseline counts and hashes are not current acceptance.

The bounded private preview selects `p001-diary1-0`; both p001 and that version remain derived candidates awaiting the author. Journal-page order is preserved; `as-posted` and participation `around` remain derived defaults. The author-selected title and font are versforms and ajp-scribbles.

The genuine preserved export has 38 reviews and zero release records. The current posting CLI stops at **exit 3** in the empty-release loader. The private helper uses `studio-cf/import_export.scan` and separately evaluates the existing gates: reviews pass, Series false, batch false. No fake release record is added. Keep the documented filed/registered-batch gate, distinguishing workflow confirmation and actual filing evidence. Older skip-filing advice is not policy.

Content exclusion (text/version data and images) passes, but 13 withheld-page identifiers and PAL/HF block structures remain in `index.html`; **complete technical exclusion is false**. An explicit author metadata rule or a T04/builder fix and a new check remains required. The private comparison shows p126 on diary62a; no shared-scan flag provides clearance.

Reserve-size and launch-bank proposals remain unresolved. Weekly cadence and existing-resource/no-spend constraints remain. Replace elapsed dates with an author-confirmed T0 after clearance and weekly intervals; no future date is committed. Both Site/social false values are UI enum classifications, not stored `pub` event fields. Event semantics remain an author/integrator decision. The local D1 receipt's 12 passing checks include a narrow desktop 390-pixel viewport; separate release-browser touch emulation is not physical-phone acceptance. No physical-phone pass is claimed.

Both this versioned plan and its repository counterpart now carry the addendum. PR #103 restored the historical `claude/plan.md`; the matching addendum patch has already been applied in this checkout and is retained only as a reproducible historical handoff. The underlying October 28 plan remains historical. Source/deposit and phone interfaces remain with T02/T04; shared studio changes go through T01. PR #101 review [4487062599](https://github.com/4444J99/journal-handwritten-web/pull/101#discussion_r4487062599) remains a non-dry-run execution gate.

No live state, private whitelist, publication, filing, merge or deployment is changed. The private shared memory packet remains inaccessible; the addendum uses accessible repository evidence and the current integrator receipts.

## Source
- 123 scanned journal pages, c. 2014–2015, from github.com/4444J99/etceter4 (commit dfcbf0f, `img/photos/diary/`); 63 two-page spreads scanned September 2015 (`diary_originals.zip`).
- The published page crops cut off writing on 8 pages (37, 37a, 43, 48, 53a, 59, 59a, 60a). That text was recovered from the 2015 spreads.
- `diary6` in the zip duplicates the 8/8a spread; `diary25`/`25a` are a partly covered second scan of `26a`. No text is missing.

## What exists
| Thing | State | Where |
|---|---|---|
| Transcription | All 123 pages + recovered spread text; machine transcription, **not yet verified by the author**; 306 uncertain-reading notes | `archive/data/journal.json`, `transcripts/` |
| Copied reading notes | Recorded by source and opening words only (Lowry, Homer, Emerson, Bryant, Frost, Robinson, Bradstreet, Aeschylus, Shelley, Bowie, Manson, Talking Heads, etc.) | same |
| Piece catalog | 126 pieces: 54 complete poems, 4 complete songs, 42 drafts/fragments, 7 prose/letters, 19 note pieces (plus 32 non-piece items on pages); the catalog's calls, not yet confirmed by the author. Recount any time: `python3 tools/piece_census.py` (#10) | `archive/data/pieces.json`; in this repository `studio/data/review.json` (`items`) |
| Archive bundle | Web images, plain/markdown text, manifest with SHA-256 of originals. Original folder lost; rebuilt from the repository by `tools/archive_bundle.py` (2026-12-01, #8), with the manifest over the preserved page images | `archive-bundle/` (git-ignored, private) |
| Handwriting font | Etceter4 Diary (OTF/WOFF2); weak: X, digits, Q Z V K G ! ; " ( ) & | `font/` |
| Merged piece | Canvas (12 combos, fresh layouts each visit) + book side (Journal, Study, Revisions, Hand↔Font) + version stacks (17 pieces with several drafts). **Version 4 (2026-10-28): interaction fixes, see below** | artifact `1Pcbgrvp7BqfmcYhzZLEss`; `app/`, `app_build/` |
| Review studio | Line-by-line verification, decisions, new-version photo inbox, **Release tab (v2, 2026-10-27)**; saves to the page's database | artifact `MVognnZQrtRQ6QCMaF7341`; `review/`, `review_build/` |
| Font fill-in sheet | 2-page template (Letter; A4 variant not in the repository) + ingest. The original `ingest_fillin.py` is lost; rebuilt 2026-12-01 as `tools/fillin_font.py` (photos → separate test font, optional base font, proof sheet; [docs/font-fillin.md](font-fillin.md)) | `claude/fillin_sheet.pdf`, `tools/fillin_font.py` |
| Business-model research | Report comparing all monetization routes (2026-10-27) | [`claude/Business Models for a Numbered Handwritten-Poetry Series_ Audience, Income and Literary Credibility.md`](<../claude/Business Models for a Numbered Handwritten-Poetry Series_ Audience, Income and Literary Credibility.md>) |
| Repository | Private `4444J99/journal-handwritten-web` (working name), seeded 2026-10-27 from both artifacts: `site/` (merged piece, deployable), `studio/`, `tools/check.py`, checksums, CI + manual Pages workflow. Source of record from here on | github.com/4444J99/journal-handwritten-web |
| Earlier prototypes | Reader (`9hrwYckEYpMQFqkbBT4eX4`), canvas test (`1ppNwGfhEi1qMmUWhpKPXA`), research report (`EzChFp1LM3f5jp4ZitWFFF`) | superseded by the merged piece |

Note (2026-10-27): the repository now holds the published outputs. The build folders above (`archive/`, `app_build/`, `review_build/`, `font/`, `release/`) lived in earlier cloud sessions. Their current location on the author's machine is not yet confirmed; the two artifacts hold the published data.

Note (2026-10-28, updated 2026-11-05): merged-piece version 4 was edited directly in the published `index.html`. On 2026-11-05 it was copied into the repository's `site/index.html` (tag `v2026.11.05`). The `app_build` generator still lacks the changes; rebuild from `site/index.html`.

## Merged piece v4 changes (2026-10-28, from the author's screen recording + Gemini review)
- Controls: hidden at rest; on desktop they appear only when the pointer rests on the bar's own place (not the whole bottom edge), sit 34px above the screen edge (clear of the macOS Dock), hide 2.8s after use; opening a poem hides them.
- Unfold mode: a focused page's own lines are no longer dimmed with the rest (this was the long dark stretch when tapping a page).
- Canvas: tiles not yet composed are drawn directly instead of left blank (the notched shapes); theme switch keeps the last frame over the canvas until the new one is complete, then fades.
- Closest zoom capped at about one line across the screen (was 5 page heights). Close in, pages and lines turn upright where they lie; far views keep their angles. Tap targets follow.
- Reading a version stack: a poem too long to read whole opens at reading size on its first lines; wheel, drag or arrows scroll it (clamped to the poem). On a tall poem a vertical drag scrolls instead of peeling; versions stay on the strip and [ ] keys.
- Focus exit: Esc or one tap anywhere outside returns to the arrangement (a tap no longer jumps to another poem).
- Content/arrangement buttons show their pressed state at once and interrupt a running camera move. The reported dropped Spiral click (1:09 in the recording) did not reproduce in testing.
- Version strip: each thumbnail labelled with its date when the data has one, else n/N (1 = earliest).
- Not changed: "Unfold" (third content button) showing whole pages far away and lines close in is its design, not a mode reset.
- Tested in headless Chromium at 1280×900 and 390×844 (light and dark), no console errors. Not yet tested on a real iPhone.
- Since then: the Controls bar above was replaced by the menu launcher the author chose on 2026-11-06 (`docs/decisions.md`). `tools/verify_site.mjs` checks the menu in its place and, since 2026-12-01, measures the zoom cap and the upright close views (`docs/verification/site-v4-zoom-upright-2026-12-01.md`). The version strip labels (date, else n/N) are checked in the journal view since #21; `tests/test_verify_site_v4.mjs` runs the whole verifier in `node-tests`. Since #390 it also reads a long version stack: it opens on its first lines at reading size, a wheel notch, the down arrow and a vertical drag scroll it without peeling, and the scroll stops at both ends (`docs/verification/site-v4-stack-reading-2026-12-01.md`). Since #554 it also captures frames for Unfold dimming, canvas tiles and the theme-switch frame (`docs/verification/site-v4-render-frames-2026-12-04.md`); all three pass at desktop and phone sizes, light and dark.

## Standing rules (author)
- No AI-written creative or interpretive text visible in any presentation; creative writing is his. Technical writing may be AI-generated.
- Presentation interfaces: the work alone on screen; menus and other text hidden until revealed on tap.
- This work is **not ETCETER4** (that is his music). It gets its own new identity and social presence, mentioned from his personal profile.

## Decided
- Goal: **100 full poems**, numbered n/100. Journal poems are edited and new poems written; every edit is kept as a version behind the newest on the canvas.
- Participation by others is wanted in some form.
- Free arrangements (scatter, by poem) are new every time; the spiral is notebook order.
- Later phase: break the language down to roots and glyphs, using his linguistics repos (e.g. LingFrame). The journal side of the adapter (exact-source packet export and span verification) is built: `tools/linguistic_packet.py`, `docs/linguistic-packet.md`. Waiting on the author: language/script choice and a LingFrame change that returns source offsets.
- Leaning: **one poem per week** (each needs edits, response end note, footnotes, endnotes, citations, academic note, social content).

## Business model (from the 2026-10-27 research; recommendations, not decisions)
Author decision on the whole (#27): all product types and models stay open; nothing is ruled out. Every line below is a research recommendation, not a decision.
- Post the n/100 series free to build the audience. Keep the interactive web piece free (e-lit prizes reward open work).
- *Superseded 2026-11-29: the author dropped the Reserve (#207, `docs/decisions.md`); kept here as the research's original recommendation.* Hold a **Reserve** of 15–30 strongest poems that never appear online in any form, for journals that count any online appearance (including paywalls, drafts, fragments, scans) as published. *Rattle* accepts self-posted work, so posted poems can still go there.
- Income: membership for the version and notes layers (~$5/mo) plus a live writing-circle tier; small numbered print editions per poem; Kickstarter for the collected and facsimile editions after poem 100.
- Font: keep exclusive during the series; license later (letterforms are not copyrightable in the US, font software is).
- Avoid: NFTs as a core model, paywalling the core work, selling the original notebook, self-publishing the full collection before trying contests with a different manuscript.
- Two meanings of "published": copyright (display-only posts usually unpublished; sold copies/downloads published) vs journals (any online appearance).

## Open (author's call)
1. **Name** of the new identity. Blocks handles, domain and the site's home (which moves off etceter4 to the new domain).
2. Numbering fixed in advance vs assigned as each poem posts.
3. Participation: counts toward the 100 vs sits around it (research suggests a separate layer under a contributor license).
4. "Nothing shines quite as brightly": final version or drafts as layers.
5. Possible pairs: "why DO" (61a) / "In JUST" (62); "I can only stand myself in" (56a) / "Different day. Different mirror." (57).
6. Lines that may echo other sources: "She was / A Beauty / In A Cage" (37), "distracted prophet" (53a), "are we: Fated / Faithful / Fatal?" (60a), red-carpet lines (59), diary46 lines.
7. Public/private for flagged pages (list in `archive/MANIFEST.md`). For the facsimile post this is ruled: they are posted (2026-12-01, confirmed 2026-12-14, `release/facsimile/rulings.json`).
8. Which pieces go to Series / Reserve / Archive.
9. First posting date.

Items 2–9 are answerable in the review studio (Decisions and Release tabs).

## Release tab (review studio, v2)
Sections, all saved to the studio database:
- **Sort**: assign each piece (journal items and "New poem" uploads) to Series, Reserve or Archive. Warns when a Reserve piece has a logged appearance. *Updated after #207 (Reserve dropped 2026-11-29): Sort now offers Series and Archive only; a piece already in the Reserve keeps that pool, stays withheld by every gate and is labelled until the author re-sorts it; the Reserve quota and the Reserve-count decision card are gone (`tests/test_release_pools.mjs`).*

## T07 media-production kit (2026-11-05/06)

A reusable private kit lives in `production/`. It produces the 4:5 stills
(three cover treatments), a paired Reel and carousel, a provisional 9:16
assembly, and a private scan-based widget kit from one source package, with
phone-size QA and manifests. The second piece (`p004`) runs through the same
code path and passes `production/tools/check_substitution.py`. Nothing is
cleared: `may_publish: false`, `author_clearance: null`. Original Live
Photo/video clips, the physical iPhone widget test, target-journal Story
treatment and T06 D13 identity approval remain open. See
`production/DISPOSITION.md`.
- **Calendar**: Series queue, one per week from a chosen first-post date; reorder; per-poem prep checklist (edits, response end note, footnotes, endnotes, citations, academic note, social post); gates for verified, GRUW filed, prep complete; Mark posted (asks for a second tap if not ready). Number shown per the numbering decision.
- **Copyright**: GRUW batches of up to 10 Series pieces; draft → filed (date, case number) → registered (reg. number, effective date); shows the `make_deposit.py` command for the batch.
- **Exposure**: log of every place any version appeared (social, own site, member layer, recording, sold, download, journal, anthology); flags types that count as publication for copyright.
- **Submissions**: journal/contest submissions per piece with sent/accepted/declined/withdrawn; flags pieces still pending elsewhere after an acceptance.

Database shape: `release/{pieceKey}` = {pool, order, num, prep{}, exposures[], subs[], at}; `batches/{id}` = {items[], status, filed, sr, reg, eff, created, at}; `rconfig/settings` = {start}. pieceKey is the item id (`p001`…) or the version id for a new poem.

## Waiting on the author (2026-10-28)
- Try merged-piece v4 (desktop and real iPhone); say whether the upright-when-close behaviour and the reading-size opening feel right.
- Review in the studio (start with the 58 complete pieces) and the Decisions tab.
- Release tab → Sort: pick Series / Reserve / Archive; choose a first-post date.
- Name candidates (then handle/domain availability checks).
- Fill in and photograph the font sheet; then build a test font with `python3 tools/fillin_font.py ingest` (font-fillin.md).
- Decide whether the site goes public (Pages sites are public even from a private repo; putting all poems online conflicts with the Reserve).
- Check why Actions won't start runners on the private repo (billing/minutes setting).
- Confirm where the local build folders live (or connect that folder) so the rebuild scripts can run.

## New handwritten versions (technical)
Photo → `app_build/ingest_version.py <photo> --piece <id|new>` (straighten, clean, line boxes; staged as needs-transcription) → transcription → `--text-file` → rebuild. The newest version goes on top of the piece's stack; a decided final version overrides.

## Copyright prep (informational, not legal advice; verify before filing)
- Group registration for unpublished works (GRUW): up to 10 unpublished works, same author(s) as claimant(s), same administrative class (poems are literary works), one file per work with file name matching its title, no collection title; fee $85. Sources: copyright.gov/gruw, Circular 24, copyright.gov/about/fees.html.
- Register each batch of 10 **before** posting. Log which version each filing covered; later revisions add new material.
- Group registration for two-dimensional artwork exists (2–20 *published* works, same calendar year, $85; available since 17 Feb 2026). Relevant only if the handwritten pages are registered as visual art after posting.
- Deposit generator: `release/copyright/make_deposit.py <up to 10 piece ids>` builds one PDF per poem (text + page scan) and a manifest; refuses unverified pieces unless overridden. The Release tab prints this command per batch. Rebuilt 2026-12-01 (the original was lost): the text is the author-verified reading under the Edition's rule, then the page scans; `--allow-unverified` gives a scan-only copy, never machine transcription; output under the git-ignored `release/copyright/out/`. See [docs/copyright-deposit.md](copyright-deposit.md). Whether to file is still the author's decision.

## Rebuild order (technical)

### T05 addendum — 2026-11-05

Private versioned notes and contribution review are implemented on an isolated
draft branch; see [workflow](notes-workflow.md) and
[integration handoff](integration/t05-handoff.md). This does not replace the
historical author decisions above. The stored `around` participation default
from November 5 is Claude-derived; type, invited/open format and permission
terms remain the author's choices. It never increments the author's n/100.

T01 owns the staged studio entry/persistence integration, T02 the proposed
fingerprint/word-anchor agreement, T03 release-event/manifest integration, and
T04 final requested reader placement/lifecycle. New note and contribution
collections must travel with complete private exports; old six-collection
exporters are insufficient. Reflection text and final timing/placement remain
with the author. Invites, submissions and publication stay inactive.

### Existing rebuild sequence
1. Export the studio's `reviews`, `decisions`, `versions`, `release`, `batches`, `rconfig` collections → `review_build/apply_reviews.py` (backs up first; `--dry-run`) → transcripts and `archive/data/journal.json` updated.
2. Archive build → `review_build/build_data.py` + `assemble.py` (republish studio) and `app_build/build.py` → `app_build/assemble.py` → publish `app/index.html` to artifact `1Pcbgrvp7BqfmcYhzZLEss` (≤255 files per publish, ≤511 per version). The studio page source with the Release tab is version 2 of `MVognnZQrtRQ6QCMaF7341`; a rebuild must start from that page, not the older `review/index.html`. **The merged piece must start from artifact version 4's `index.html`** (or the generator must take the v4 changes), not the older template.
## T08 source-region contract and private pilot (2026-11-05)

Work is in an isolated branch `t08/source-regions-pilot-2026-11-05`; nothing is merged or published.

- **Contract**: one atom identity/region/method/lineage/credit model for line, word, glyph, mark and
  derived combinations; a separate, dateable visibility policy. Implemented in
  `tools/source_regions.py`, documented in `docs/contracts/source-regions.md`, tested in
  `tests/test_source_regions.py`.
- **Pilot**: `p001` / `p001-diary1-0` / page `diary1`, 441 atoms, 22 lines, centered line-length
  structure, no poem text. Owner segmentation reused read-only from `alive-prototype` (HEAD
  `eece4f5`), not reimplemented.
- **Eligibility**: the derived policy allows a private-local build and refuses public release
  (`pool: unassigned`, empty whitelist, no clearance). A successful check is not artistic approval.
- **Evidence**: owner prototype reproduced headless — 0 atlas pixels outside 22 line regions, all 22
  source line ids used, no console errors (`docs/pilots/t08-p001/evidence/`).
- **Hand-offs**: Cut and Key Sheet/page:line:word cipher contracts are prepared for author-operated
  tools and staged through the studio integrator; no UI is built. The Key Sheet contract now has its private tool,
  `tools/key_sheet.py` (validate, encipher, resolve; 2026-12-01, issue #52); it waits for the author's
  key sheet and sentence. T02's identifier/deposit contract
  was not located, so ids stay provisional. T03's clearance contract is a draft (PR #119), not
  authority.
- **Open artistic questions** remain as mapped in `docs/pilots/t08-p001/decision-map.md`: chance vs
  rule; revised/struck/inserted atoms; borrowed-line credit; puzzle locks/hints/solver credit;
  participation; journal-vocabulary constraint; poem 100 from poems 1–99. Markov/n-gram text,
  sensors, location/weather, reconstructed strokes and an automatic misread generator are not built
  and must not be inferred from the contract.

## T10 technical preparation — 2026-11-05 review baseline

The later roots/glyphs work in #12 and research follow-ups in #33 now have an isolated, private script-realization fixture and author-glyph workflow. See [the T10 record](t10-script-realizations.md). This is technical preparation: exact existing `p001` / `p001-diary1-0`, English/Latin, unchanged source reading, original supplied font. It is not adoption of Greek-first, a translated poem, an expanded multi-script font, or a release decision.

The proposal keeps realization revisions independent from editorial poem versions, matches the proposed T05 source fingerprint, and hands schema/font interfaces to T02 for review. Current public output is empty pending T03's actual manifest-based clearance adapter. LingFrame was inspected at a pinned commit; a narrow local diagnostic interface is proposed, with no repository coupling. Optional weekly practice fields remain the author's work. Current journal/grant follow-ups are sourced in the T10 packet; no application, inquiry, schedule or publication is authorized by those findings.

Next author input can be one exact line, its source/version association, language/script/orthography and operation, plus only its necessary glyph samples. Preserve the earlier history above; its proposals and historical approvals do not become new authority. #12 and #33 remain open with existing ownership.

## T09 addendum · 2026-11-05 · private audio pilot

This dated addendum preserves the earlier plan as history. The current scoped request is issues
#23, #24 and #35: prepare the acquisition/processing tools before requesting a recording. Sources,
author decisions, proposals and fixture verification are separated in `docs/audio/README.md`.

- **Author decisions retained:** use his own recordings for both forward/backward speech and
  voice-derived ambience; reusable methods; creative performance and text remain his.
- **Engineering preparation:** bounded manifest-driven renderer, explicit alignment/cutter,
  calibration fixtures, prompt packet and private local listening/prompter workbench. Test scope
  and limitations are recorded in `docs/verification/t09-audio/README.md`. Fixture results do not
  establish a finished or intelligible author voice bank.
- **Proposal replacing two recording requests:** one 50-prompt session designed for approximately
  30 minutes (2 calibration, 24 speech-transition, 24 texture prompts). Existing equipment only;
  record after choosing the finite acquisition inputs. This is not full-bank acquisition.
- **Author inputs still open:** the 14-choice sheet in `docs/audio/author-decisions.md`, actual
  recordings, reviewed pronunciations/labels and a listening decision naming exact render hashes.
- **Sequence:** prepared tools → combined author pilot → labeled comparable samples → author
  listening selection → revised full-bank scope and one reader/studio playback integration.
  Performed supplements and release follow their own author choices.
- **Integration owners retained:** T02 source/version identity; T04 reader lifecycle/hidden controls;
  T03 exact-output publication eligibility; shared studio UI through its single integrator. No
  production audio or new studio collection is enabled by this draft.
- **Privacy and identity:** raw masters are held private and outside served paths. Raw-bank sharing,
  voice reuse and release of rendered audio remain separate decisions. The journal is a distinct
  body of work in `versforms`, separate from ETCETER4. No merge, deployment, release or issue closure is part of T09.
- **Context limit:** shared packet `2026-10-16-v1.1` / projection `2026-10-16-v1.1-r2` remained
  inaccessible; no claims or approvals are attributed to unseen contents.

## Integration execution — 2026-11-06 (partial)

Remote `main` is `8cd9872acbccd28db9736c2340cdac9d1ba65f91`. Merged PR #127 (audio filename contract) and #128 (fingerprint v2 incl. breakBefore). `tools/check.py` and `tools/ci_local.py` pass. Remaining tranche work (T01–T08 integration, #123 posting hardening, T03 release packet) remains open.

## Studio publishing implementation - 2026-11-06

The accepted implementation plan is `.codex/plans/2026-11-06-studio-publish.md`. The browser compiles the candidate; owner-authenticated Pages Functions verify one piece/page at a time, materialize immutable drafts, and confirm the exact hash into a separately bound R2 bucket. The public reader can read only its bucket. Author metadata policy: filter unpublished PAL/HF membership, blank optional font fields, remove the global review-status line, preserve license notices and noindex. Python remains the parity reference and posting fallback. See `studio-cf/README.md` and the session record `docs/chats/2026-11-06-studio-publish.md` for implementation evidence and remaining owner acceptance. No first-poem publication is inferred from a successful build or deployment.

## Yellow notebook and photo witnesses — 2026-12-05 (intake, provisional)

Record: `docs/chats/2026-12-05-yellow-notebook-intake.md`; structure in `docs/intake/2026-12-05-yellow-notebook-and-photos.md`.

- A second notebook (yellow, written November 2026 onward) reworks notebook C in page order and adds new pieces. Author: its pages post between the notebook C posts, on a yellow backdrop; lanes get a colour each; translation is the next lane he has in mind.
- 2013 phone photographs and one video are witnesses of notebook C pages. The video's file date (2013-05-27) is earlier than the notebook's recorded c. 2014–2015: the shared date claim needs correcting once confirmed against the Photos library.
- Next (author-directed): continue on his computer: Photos dates, the remaining photographs, the Notes lane, and a check against the existing witness tooling. Nothing is registered yet.

