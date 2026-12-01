# Chat log

Every chat in the claude.ai Project **journal-handwritten-web** gets one record here: what it produced,
what the author decided, and its plan / next steps. Records are technical; no creative or interpretive
text about the poems belongs in this folder.

Conventions
- One file per chat: `YYYY-MM-DD-<slug>.md`, date = the chat's last activity (America/New_York).
- "Author decisions" holds only what Anthony stated. Claude's suggestions go under "Plan" and are labelled.
- Each record now has an Exchanges table: one document per exchange in `docs/chats/<record>/` and one GitHub issue each (#3–#72; this chat and the Versforms dashboard chat are numbered after PR #73), made from the full transcripts on 2026-11-05.
  Correct a record by editing it in a new commit; history keeps the earlier wording.
- Records of the chat-record issues #198 to #207 keep the date in their issue slug (the chat date); their last-activity date is in each header table.
- The author's stated decisions across all records are consolidated in [`../decisions.md`](../decisions.md); update it whenever a record adds or changes one.
- New chats: add a record before the session ends (see `CLAUDE.md` at the repo root).
- Per-exchange breakdown: each chat runs its prompt from `PROMPTS.md`, which follows `PROCESS.md` and writes `docs/chats/<record>/NN-*.md` plus one GitHub issue per exchange.

## Chats

| Date | Chat | Status |
|---|---|---|
| 2026-12-01 | [Separate identity: name guard](2026-12-01-separate-identity-name-guard.md) | Issue #4: facsimile packages refuse the music project's name (caption, alt, tags, `card.json`, slide bytes); `public_audit.py` reports it; `set-C.json` archive names the zip only. |
| 2026-12-01 | [Linguistic packet](2026-12-01-linguistic-packet.md) | Issue #12: `tools/linguistic_packet.py` exports an exact-source packet for the roots-and-glyphs phase and verifies returned spans (exact substring, code-point offsets, grapheme boundaries); language, script and the LingFrame side stay with the author. |
| 2026-12-01 | [Uncertain readings: one marking](2026-12-01-uncertain-readings.md) | Issue #280: `[[?]]` / `[[? reading]]` checked in `tools/check.py`, named the same in reader, coordinates, Studio and edition; per-piece counts in readiness; `u` notes left unconverted for the author. |
| 2026-12-01 | [Palette options refusals](2026-12-01-palette-options.md) | Issue #288: `load_palette` refuses a non-object `card_set.options` instead of crashing and refuses empty option lists; tests added. |
| 2026-12-01 | [Verify tab: session summary](2026-12-01-verify-session-summary.md) | Issue #275: Last session panel on the Verify list (lines confirmed/corrected, pieces verified, nearest to done, Start for the next session); read-only over reviews. |
| 2026-12-01 | [Date ranges](2026-12-01-date-ranges.md) | Issue #284: `tools/date_range.py` computes one range per piece, version and page from the set estimate, chronology windows and confirmed witnesses, each bound with its evidence, open ends explicit; card, caption and reader Dates view read `site/data/dates.json`; `report` lists disagreeing shown dates (0 now). |
| 2026-12-01 | [Release packages: platform limits](2026-12-01-release-limits.md) | Issue #278: `limits.txt` per facsimile package (square 1080 slides, never above the scan's true size, caption ≤ 2,200, ≤ 30 tags, ≤ 10 slides, alt per slide, no metadata); `page` names the failing check; byte-identical rebuilds tested. |
| 2026-12-01 | [Corrections log](2026-12-01-corrections-log.md) | Issue #279: append-only per-piece log of the author's corrections, `tools/corrections.py` (validate, add, apply to source, reader, card, edition, search and unposted packages; report of stale surfaces); ships empty, nothing proposed. |
| 2026-12-01 | [Land #291 and #296](2026-12-01-land-291-296.md) | Issue #298: #291 closed as a duplicate of `99b5394` (#289, issue #278); #296 (corrections log, #279) brought up to date with `main` (both new `tools/check.py` steps kept), gated and landed. |
| 2026-12-01 | [Witness model](2026-12-01-witness-model.md) | Issue #268: witness record schema, `tools/witnesses.py` (validate, chronology with earliest/latest bounds and evidence, sidecar), reader Witnesses view; register empty, nothing confirmed by code. |
| 2026-12-01 | [Daily release operator page](2026-12-01-release-daily-doc.md) | `docs/release-daily.md` (#257): daily run, the four lighter-gate checks and their failures, recording posts, queue advance, holding a page, rebuild after a card or look change, the other tracks; linked from README and CLAUDE.md. |
| 2026-12-01 | [Stale draft pull requests #195, #193, #192](2026-12-01-stale-draft-prs.md) | #192 already merged; #195 closed (content on `main`); #193 notebook export index finished in PR #243, unmerged because `ci_local.py` fails (on `main` too) (issue #228). |
| 2026-11-29 | [Archive model, facsimile gate, catalogue card, reel options, metadata audio and MIDI for vf-0001](2026-11-29-archive-facsimile-card-reel-audio.md) | Record of issue #207; its decisions were built as the 2026-11-30 facsimile tooling; reel, tempo and MIDI choices open; nothing posted. |
| 2026-11-29 | [Repository ecosystem interaction map](2026-11-29-repo-ecosystem-interaction-map.md) | Record of issue #206; research map, no author decision beyond the scope he listed. |
| 2026-11-29 | [Metadata-driven generative audio research](2026-11-28-variorum-generative-audio-research.md) | Record of issue #204; direction and research request only; tool and licence choices open. |
| 2026-11-29 | [Thesis committee, prosody dossier protocol and prompts](2026-11-28-thesis-committee-prosody-prompts.md) | Record of issue #203; first dossier not chosen. |
| 2026-11-29 | [Literary lineage and precedents](2026-11-28-literary-lineage-and-precedents.md) | Record of issue #202; research only; no cluster chosen. |
| 2026-11-29 | [Self-translation, multi-script music and collaborator network](2026-11-28-self-translation-multiscript-network.md) | Record of issue #201; pilot script and first collaborator open. |
| 2026-11-29 | [Variorum 7-layer coordinate system](2026-11-28-variorum-coordinate-system.md) | Record of issue #200; validator later built (2026-11-30); loupe UI and AST store note open. |
| 2026-11-29 | [Archival civilization and witness triangulation](2026-11-28-archival-civilization-witnesses.md) | Record of issue #199; harvest author-gated; siglum for original-era Notes open. |
| 2026-11-30 | [Variorum architecture review](2026-11-28-variorum-architecture-review.md) | Record of issue #198; C/S standardized; build steps follow the plan comment. |
| 2026-11-30 | [Edition dry-run tooling and restored p001 reviews](2026-11-30-edition-dry-run-restore.md) | `restore_missing_reviews.py` + `edition_queue_report.py`; five lost p001-related author reviews restored to Studio from the 2026-11-05 export; p001 Edition dry-run green. |
| 2026-11-30 | [Facsimile post tooling and the release board](2026-11-30-facsimile-post-tooling.md) | `tools/facsimile_post.py` + `tools/facsimile_gate.py` (four-check lighter gate, #207) with tests; packages for the first 16 pages built outside the repository; nothing posted. |
| 2026-11-30 | [Finish PR #192 variorum chat-record externalization](2026-11-30-finish-pr-192-variorum-chat-record.md) | Merged draft PR #192 (`docs/notebook-chat-01-variorum-coordinates`): notebook chat 01 — variorum 7-layer coordinates, C/S delineation, schema — externalized into `docs/chats/`; rebased onto main, `tools/check.py` green, merged to `main`. |
| 2026-11-30 | [Variorum coordinate validator wired into the local check](2026-11-30-variorum-coordinate-gate.md) | `tools/check.py` validates every canonical version's coordinates; tokenizer fixed so a `...` run ends a sentence once (5 versions had S gaps); tests added. |
| 2026-11-30 | [Reel, audio and MIDI option sheets](2026-11-30-reel-audio-option-sheets.md) | `tools/media_options.py` renders every reel, loop, stack and MIDI option from #207 for a page with none chosen; the vf-0001 sheet was rendered outside the repository. |
| 2026-12-01 | [Facsimile queue: record posts, retire slipped packages](2026-12-01-facsimile-posted-and-slip.md) | `facsimile_post.py posted` records POSTED markers or the author's word in `posted.json`; `queue` moves packages a slipped schedule no longer slates to `_superseded/`. |
| 2026-12-01 | [Audio and MIDI from a page's measurements](2026-12-01-poem-audio-midi.md) | `tools/poem_audio.py` (#219): numbers-only measurements, then JSON score, MIDI at five tempos and a standard-library WAV preview; four diary1 OPTIONS in `audio_build/options/diary1/`, none chosen. |
| 2026-12-01 | [Facsimile colour system as data](2026-12-01-facsimile-colour-system.md) | `release/facsimile/palette.json` + sliver rule applied in `facsimile_post.py` (slides unchanged); `palette_options.py` renders the open grey and card-set colour choices for diary1, none chosen (issue #249). |
| 2026-12-01 | [Public content audit](2026-12-01-public-content-audit.md) | `tools/public_audit.py` checks the live site's lines against the author's readings and every facsimile package's files against its manifest, its card fields and scan fixity, and its caption, tags and alt text against its card (other card values are not re-derived); report only, no poem text. |
| 2026-12-01 | [Public audit fixes](2026-12-01-public-audit-fixes.md) | Issue #221: the About panel no longer prints an empty scans source link; image alt text is one metadata template per image kind; the audit now checks both. |
| 2026-12-01 | [Prosody: one source for card and audio](2026-12-01-prosody-single-source.md) | Issue #256: `tools/prosody.py` writes `source/prosody/<page>.json` for all 123 transcribed pages (syllables, stress with confidence, counts, rhyme letters, caesura candidates; numbers only); the card, card record, poem_audio and media_options read it; diary1 matches #207. |
| 2026-12-01 | [Typeset edition](2026-12-01-typeset-edition.md) | `tools/build_edition.py`: typeset page per fully verified piece (p001), facsimile and card beneath, print stylesheet; issue #220 |
| 2026-12-01 | [Reader: facsimile view beside the reading](2026-12-01-reader-facsimile-view.md) | Scan, reading and card (as text) in one reader dialog; `site/data/cards.json` from `tools/build_edition.py`; issue #251 |
| 2026-12-01 | [Deposit packages](2026-12-01-deposit-packages.md) | `tools/deposit.py`: per released page a citable bundle (scan, card, ID, manifest, Zenodo and Internet Archive metadata); never uploads; issue #270 |
| 2026-12-01 | [Reader coordinates: loupe, notes drawer and stable addresses](2026-12-01-reader-loupe.md) | `site/reader-coords.js` wired into the reader: Coordinates dialog with loupe and notes drawer; `#piece/<piece>/<version>/<address>` for every word, character, punctuation mark, line, stanza, sentence and variorum part; port-parity and browser tests (#216). |
| 2026-12-01 | [Flagged pages: one-pass review sheet](2026-12-01-flagged-pages-review-sheet.md) | `tools/flagged_review.py` reports, for each of the 32 visibility-flagged pages, what shares the page and its spread, the four lighter-gate checks and file metadata, and writes a private HTML sheet (git-ignored) with post / withhold / remove choices for the author; decides nothing (#225). |
| 2026-12-01 | [Chat records for #198 to #207 and the author-decisions digest](2026-12-01-chat-records-and-decisions.md) | Issue #218: nine records, `docs/decisions.md`, plan updated; no issue closed. |
| 2026-12-01 | [Catalogue card: computed record](2026-12-01-card-computed-fields.md) | `card.json` gains `record`: prosody, scan, planets (offline), weather (cache only, else unknown), date estimate with evidence and per-field provenance; schema, audit check, tests; slides unchanged. |
| 2026-12-01 | [Facsimile packages: the computed card in the card layout](2026-12-01-card-record-in-packages.md) | The displayed card shows the computed record across seven domains (time, scan, prosody, planets added), uniform equal-margin panels, permanent ID from the registry; `queue --rebuild-queue` rebuilds unposted packages and never touches a posted one (#248). |
| 2026-12-01 | [Reader search over verified readings and posted cards](2026-12-01-reader-search.md) | `tools/search_index.py` builds `data/search.json` (verified readings of published lines, fields of posted cards); the reader searches only that index, offline once loaded, results link to their permanent addresses; the public build writes its own (#258). |
| 2026-12-01 | [Sharpness option samples](2026-12-01-sharpness-options.md) | `tools/sharpness_options.py` renders the three sharpness approaches (#207 decision 10) for a page at square and reader size with pixel dimensions, none chosen; the vf-0001 sheet was rendered outside the repository. |
| 2026-12-01 | [Sharded content manifest](2026-12-01-manifest-shards.md) | `MANIFEST.sha256` replaced by one `manifest/<path>.sha256` shard per content file so independent pull requests no longer conflict; `tools/check.py` as strict as before plus malformed/misfiled/stray/legacy checks; `docs/manifest.md`. |
| 2026-12-01 | [Reel options A to E, all placements and lengths](2026-12-01-reel-options-a-to-e.md) | `tools/media_options.py` renders movements A–E x card at end / between stanzas / start x 15 and 30 s as silent reels with an index of every variant's timing (#223); the card's quarter is of duration; timing tests. |
| 2026-12-01 | [Translations structure](2026-12-01-translations-structure.md) | Contributor file format, `tools/translations.py` (show, template, validate, build), `site/data/translations.json` sidecar and the reader's Translation view; no translated text (#227). |
| 2026-12-01 | [Permanent identifiers and the redirect map](2026-12-01-permanent-ids.md) | `tools/permanent_ids.py`: `vf-` identifiers for every page, piece, version and card in `site/data/ids.json`; append-only `site/data/redirects.json`; `/id/<ID>` resolver and reader forwarding; tests. |
| 2026-12-01 | [ci_local.py passes in a clean container](2026-12-01-ci-local-clean-container.md) | Font interpreter, wrangler and scratch paths no longer assume the author's machine; environment-dependent tests skip with stated reasons; `ci_local.py` lists skips by reason; CDP keep-alive wait fixed. |
| 2026-12-01 | [Reel and audio pairings](2026-12-01-reel-audio-pairings.md) | `tools/reel_audio_pairs.py` pairs every reel movement A–E at 30 s (each card placement) with each audio option 1–4 at two tempos as playable MP4s, one index page listing every pairing and its timing; none chosen; timing tests (#255). |
| 2026-12-01 | [Verify tab: fast line verification](2026-12-01-verify-flow.md) | Studio **Verify** tab: "Next up" by fewest lines left, one line at a time with its scan region, one key per confirmation, same review documents as the Review tab; tests in `node-tests`. |
| 2026-12-01 | [Posting log](2026-12-01-posting-log.md) | `facsimile_post.py report`, `dashboard` (private page with thumbnails) and `check` (two packages in one slot, a posted package rebuilt); `posted` keeps a package fingerprint; `tools/check.py` runs the check (#250). |
| 2026-12-01 | [Discourse track scaffold](2026-12-01-discourse-scaffold.md) | `tools/discourse.py` builds `site/discourse/` (entries and methods pages, permanent label band, own layout) from `source/discourse/`; shipped empty; no entry renders without its label and declared method; never on a poem page (#269). |
| 2026-12-01 | [Public-content guard](2026-12-01-public-content-guard.md) | `tools/public_guard.py`, run by `tools/ci_local.py` as `public-guard`: fails a change that adds image metadata, raw photos, notes/OCR exports, local paths, unreleased or flagged poem text, or personal names outside the recorded credit; file, line and rule per failure (#299). |
| 2026-12-01 | [Edition readiness report](2026-12-01-edition-readiness.md) | `tools/edition_readiness.py`: every piece against the Edition gates (pool, lines verified, filed batch, shared scan) from the newest export, nearest to publishable first, one next action each; text and private HTML; read-only (#276). |
| 2026-12-01 | [Piece census](2026-12-01-piece-census.md) | `tools/piece_census.py`: the catalog counted by kind and status (54 complete poems of 126 pieces; drafts counted once), ids per group, no poem text; the catalog's calls, the borderline ones still the author's (#10). |
| 2026-12-01 | [Card uniformity test](2026-12-01-card-uniformity.md) | `tests/test_card_uniformity.py` measures every card on the pixels (margins, field order, line slots, value column, centring); fixes wide syllable stanzas drawn past the margin and a 2 px uneven bottom margin (`facsimile-post/4`, #292). |
| 2026-12-01 | [Facsimile tooling: every branch tested](2026-12-01-facsimile-branch-coverage.md) | `tests/test_facsimile_branches.py`: 100% statement and branch coverage of `facsimile_post.py` and `facsimile_gate.py`; fixes: a JPEG with no image data no longer passes the metadata check, and a package date must be a real YYYY-MM-DD (#273). |
| 2026-12-01 | [Accessibility pass on the reader and the Studio](2026-12-01-accessibility-pass.md) | Offline headless-Chrome accessibility test in the gate; contrast, focus-indicator and Tab-order fixes in the reader, edition page and Studio. |
| 2026-12-01 | [Tag set from metadata](2026-12-01-tag-set.md) | `tools/tag_set.py` and `release/facsimile/tags.json`: each piece's tags from form, meter, discipline, genre, medium and notebook, in that order, de-duplicated, at most five, never `#versforms`; used by the facsimile and deposit packages; report of pieces with too few tags (#287). |
| 2026-12-01 | [Notebook map](2026-12-01-notebook-map.md) | `tools/notebook_map.py` writes `docs/notebooks/` (index + one page per notebook): every page in notebook order with pieces, flags, record gate, package and release state; `--posts` local copy reads built packages; `check.py` step; fixture tests (#285). |
| 2026-11-28 | [First-post runbook for p001](2026-11-28-first-post-runbook.md) | Runbook for issue #113 under `docs/`: gates, Studio posting steps, rollback. Nothing posted. |
| 2026-11-26 | [Per-poem record and scheduler: update onto main](2026-11-26-release-gate-pr-update.md) | Merged main, regenerated poem records and manifest; scheduler ledger tracked and dated by actual run; note release needs clearance evidence; tests added. |
| 2026-11-25 | [Public-by-design README and multi-lane framing](2026-11-25-public-multilane-readme.md) | README now states public-by-design custody boundaries and the unbounded `C`/`N`/`P` Grand Chronology; witness tools documented; plan addenda added; checks green. |
| 2026-11-24 | [E2E witness suite](2026-11-24-e2e-witness-suite.md) | Implemented and self-check verified (169 checks across Tiers 1–4 + Negative Controls, `tools/check.py` OK) on `test/e2e-witness-suite`. |
| 2026-11-25 | [E2E witness suite remediation](2026-11-25-e2e-witness-remediation.md) | Hardened shared-surface isolation, fail-closed target env/python, traceback rejection and live-provider shims; 169/169 self-check, clean commit off `origin/main`. |
| 2026-11-25 | [Witness chronology and Round 1 projection integration](2026-11-25-witness-chronology-integration.md) | Stage 3 chronology builder and metadata-free Round 1 projection helper added with unit tests; matcher gate re-verified; live harvest and link confirmation still author-gated. |
| 2026-11-07 | [Variorum and Builder](2026-11-07-variorum-builder.md) | Implemented and locally verified; housekeeping #143 repairs the historical timeout fixture. |
| 2026-11-07 | [Repository housekeeping](2026-11-07-repository-housekeeping.md) | Merged and cleaned both repositories; runnable checks pass; hosted Actions remains billing-blocked. |
| 2026-11-07 | [Playground](2026-11-07-playground.md) | Playground at /playground in the Studio, behind Access; claude.ai artifacts kept natively; shared design principles recorded. |
| 2026-11-06 | [Reader navigation and About](2026-11-06-reader-navigation-and-about.md) | Author approved the compact hamburger/crown direction and reversed backing; About writing brief prepared; implementation checks, engine hash and delivery pending the integrator's receipt. |
| 2026-11-06 | [Studio publishing implementation](2026-11-06-studio-publish.md) | Browser build, bounded verification, immutable snapshots and reader isolation; first publish remains an author action. |
| 2026-10-24 | [Release methods and standards](2026-10-24-release-methods-and-standards.md) | Superseded by the naming chats; name/handle claim still open. |
| 2026-10-26 | [Etceter4 journal (main build)](2026-10-26-etceter4-journal-build.md) | Open — the two feature proposals have not been built. |
| 2026-10-26 | [Footnotes and endnotes for poetry](2026-10-26-footnotes-and-endnotes.md) | Open — placement of notes undecided. |
| 2026-10-27 | [Review feedback and open questions](2026-10-27-review-feedback-and-open-questions.md) | Waiting on the author — no response to the report recorded. |
| 2026-10-27 | [Custom synthetic voice](2026-10-27-custom-synthetic-voice.md) | Open — spec delivered, no recording yet. |
| 2026-10-27 | [Product business model](2026-10-27-product-business-model.md) | Built; decisions open. |
| 2026-10-27 | [Repository build and deployment](2026-10-27-repository-build-and-deployment.md) | Partly open — tag missing, build folders missing. |
| 2026-10-27 | [Image upscaling methods](2026-10-27-image-upscaling-methods.md) | Open — offer not taken up. |
| 2026-10-27 | [Application feedback review (merged piece v4)](2026-10-27-application-feedback-review.md) | Open — repo copy of v4 outstanding. |
| 2026-10-28 | [Learning world scripts through poetry](2026-10-28-learning-world-scripts.md) | Research only; no build. |
| 2026-10-28 | [Generative atomic poetry system](2026-10-28-generative-atomic-poetry.md) | Research only; decisions open. |
| 2026-10-29 | [Generative audio from voice samples](2026-10-29-generative-audio-from-voice.md) | Open — waiting on the pilot recording. |
| 2026-10-31 | [Handle and title meaning](2026-10-31-handle-and-title-meaning.md) | Superseded — the account is now `vers.forms` (2026-11-04). |
| 2026-10-31 | [Poetry archive relaunch plan](2026-10-31-poetry-archive-relaunch-plan.md) | Partly superseded; GRUW question open. |
| 2026-10-31 | [Instagram short-form video content](2026-10-31-instagram-short-form-video.md) | Open — template not built. |
| 2026-11-03 | [Widget photo-page format ideas](2026-11-03-widget-photo-page-format.md) | Waiting on the author (clips). |
| 2026-11-03 | [Poetry release plan](2026-11-03-poetry-release-plan.md) | Open — participation and numbering undecided. |
| 2026-11-03 | [Fear of unseen posts](2026-11-03-fear-of-unseen-posts.md) | Open — Muse not configured. |
| 2026-11-03 | [Cipher puzzles and handwriting](2026-11-03-cipher-puzzles-and-handwriting.md) | Research only; decisions open. |
| 2026-11-03 | [Cut-up technique research report](2026-11-03-cut-up-technique-research.md) | Research only. |
| 2026-11-04 | [Profile picture edit](2026-11-04-profile-picture-edit.md) | Open — handle/domain checks outstanding. |
| 2026-11-05 | [Versforms dashboard](2026-11-05-versforms-dashboard.md) | Open — PR #73 to merge; Actions runners not starting |
| 2026-11-06 | [Launch code completion and live-state reconciliation](2026-11-06-launch-completion.md) | Verified code fixes and recovered prototype tracked in scoped PRs; authenticated deployed acceptance and owner gates remain open. |
| 2026-11-06 | [Integration execution (partial)](2026-11-06-integration-execution.md) | Two PRs merged (#127 audio, #128 fingerprint); ci_local green on main@8cd9872a; remaining tranche work open. |
| 2026-11-05 | [Project advisory request](2026-11-05-project-advisory.md) | Open — this is the launch checklist. |
| 2026-11-05 | [Launch day: log every chat to the repository](2026-11-05-launch-day-chat-log.md) | Logging done; site live; leftovers handed to local Claude Code (docs/handoff-2026-11-05.md) |
| 2026-11-05 | [Local Claude Code: launch-leftovers handoff](2026-11-05-local-claude-code-handoff.md) | Do-now done (tags pushed, etceter4 read, check passes); PR #73 merged on his yes; other asks wait on the author; Actions blocked by billing |
| 2026-11-05 | [T03: first-release technical preparation](2026-11-05-t03-release-preparation.md) | Private packet and repeatable checks; author clearance, classification, filing evidence and integration gates remain open |
| 2026-11-05 | [Local session: finish and launch](2026-11-05-local-session-finish-and-launch.md) | Closed out as far as it can be — see its Status; studio deployed behind Cloudflare Access, nothing posted; owner items are issues #104-#113 and #121 |
| 2026-11-05 | [Local Claude Code: versforms launch lanes](2026-11-05-versforms-launch-lanes.md) | Done — #96, #97 and #101 merged; nothing posted publicly; the rulings it asked for are issue #108 |
| 2026-11-05 | [T05: private notes and contribution review](2026-11-05-t05-private-notes-contributions.md) | Private workflow verified for draft review; T01/T02/T03/T04 integration and author choices remain open; no publication |
| 2026-11-05 | [T07 media production kit](2026-11-05-t07-media-production-kit.md) | Open — private kit only; physical device test, original clips and author clearance outstanding |
| 2026-11-05 | [Local agent: T08 source-region model and private pilot](2026-11-05-t08-source-regions-pilot.md) | Pilot, contract and tests done in an isolated branch; draft PR #130 only; public release correctly refused; T02 hand-off and author inputs open |
| 2026-11-05 | [T06: identity and audience operations](2026-11-05-t06-identity-audience.md) | Private review packet prepared; current identity and policy sources, weekly SOP, finite choices, avatar/T03/T07 handoffs; no public or account action |
| 2026-11-05 | [T10: private script realization and author-glyph workflow](2026-11-05-t10-script-realization-glyphs.md) | Technical fixture and reusable tools prepared; author language/text/glyph inputs and T02/T03 integration remain open. |
| 2026-11-05 | [T09 audio/DSP pilot](2026-11-05-t09-audio-dsp-pilot.md) | Fixture preparation delivered in a draft; author recording, listening and voice/audio milestone remain open. |
| 2026-11-06 | [Posting hardening completion](2026-11-06-posting-hardening-completion.md) | Follow-up repair for #123: tests, Git isolation, owned cleanup and accurate runbook; review PR, no publication |
| 2026-11-06 | [Integration closeout](2026-11-06-integration-closeout.md) | T01–T10 source/reader/feature integration and exact-output verification in progress; private changes only |
| 2026-11-06 | [Canonical source reconstruction](2026-11-06-t02-source-foundation.md) | Preserved originals, applied 38 reviews additively, deterministic rebuild and independent restore verified. |
| 2026-11-10 | [Launch ledger reconciliation](2026-11-10-launch-ledger-reconciliation.md) | Ledger reconciled against GitHub, Cloudflare and disk evidence; stale handoff checklist superseded; first-release tranche recommendation written; nothing published by this session |
| 2026-11-06 | [Publication metadata and diary1 geometry](2026-11-06-publication-metadata-diary1.md) | All four fixes verified; 386 Python tests (one skip), 116 JS tests, private/public browser matrices; PR #136 |
| 2026-11-13 | [Studio poll cadence](2026-11-13-studio-poll-cadence.md) | Studio polling 4 s to 15 s (issue 112); adapter unit tests 26 of 26; redeploy pending |
| 2026-11-13 | [Release readiness report page](2026-11-13-release-report-page.md) | Private HTML report of the readiness gates with review queue; tests 4 of 4; nothing published |
| 2026-11-14 | [Pre-rendered release](2026-11-14-prerender-release.md) | Static Pages pre-render of a release (no Worker) plus local CPU harness; 12 tests; nothing deployed |
| 2026-11-14 | [Pre-rendered release at full scale](2026-11-14-prerender-full-release.md) | 126-piece, 518-file release measured: reader Worker vs static; serve check 518 of 518; nothing deployed |
| 2026-11-14 | [versforms decisions p002-p005](2026-11-14-versforms-decide.md) | Decisions on issues 105/106, p002 shared scan, confidence for 70 unreviewed lines; data only, no D1 write |
| 2026-11-14 | [versforms D1 write: Series orders](2026-11-14-versforms-d1-write.md) | Release docs p002-p005 written to D1 as Series 1-4 in one batch; read-back and checksums match; inverse SQL kept; no deploy |
| 2026-11-15 | [versforms decisions p006-p010](2026-11-15-versforms-decide-p006-p010.md) | Series orders 5-9 decided with evidence; per-line confidence for 76 lines; posting-time findings (no spread stops; p007 versions stop on p088); data only, no D1 write |
| 2026-11-15 | [versforms D1 write: Series orders p006-p010](2026-11-15-versforms-d1-write-p006-p010.md) | Release docs p006-p010 written to D1 as Series 5-9 in one batch; read-back and checksums match; inverse SQL kept; no deploy |
| 2026-12-01 | [Feeds: Atom feed and sitemap](2026-12-01-feeds.md) | `tools/feeds.py` writes `feed.xml` and `sitemap.xml` into every non-empty public build from its own data: released pieces only, each with its reader address, permanent identifier, recorded release date and catalogue card; fixture with unreleased, flagged and dated-but-unreleased pieces (#281). |
| 2026-12-01 | [Font fill-in sheet ingest](2026-12-01-font-fillin-ingest.md) | Issue #15: `tools/fillin_font.py` reads photographs of `claude/fillin_sheet.pdf` (marks, perspective, page recognition, ink tracing) into a separate test font, optionally over the base font; `--pick` per character; manifest and proof; replaces the lost `ingest_fillin.py`. |

## Repository state (checked 2026-11-05)
- `main` at `038d01f` (chat records for #123/#124), with a `local-ci` status; every suite passes locally.
- Tags `v2026.10.27` (`957584e`) and `v2026.11.05` (`2744d7a`) pushed to GitHub on 2026-11-05 by the local session (lightweight, unsigned).
- GitHub Actions cannot start runners (billing); `tools/ci_local.py --status` posts a `local-ci` commit status instead (issue #111).
- Issue #1 closed by #114; draft PR #2 closed as superseded.
- `site/index.html` is merged-piece v4 (since 2744d7a).
- Public site https://versforms.pages.dev/ is the reviewed reader package in `4444J99/versforms` (Cloudflare Pages Functions reading R2 `versforms-public`), title `versforms`, `noindex`. As of 2026-11-10 it serves the published `p001` snapshot (owner's Studio publication, 2026-11-07), not a blank page; see [the ledger](../launch-ledger-2026-11-10.md). No Instagram or other post is recorded.
- Review studio live at https://versforms-studio.pages.dev/ (Pages project `versforms-studio`, direct upload), behind a Cloudflare Access login for the owner's email only. `claude/` holds the claude.ai Project's text documents; the full download is on the archive volume.

## Launch list (consolidated from the open plans above)
Owner in brackets. Order follows the 2026-11-05 advisory.
1. [Claude] Copy merged-piece v4 `index.html` from the artifact into `site/`, refresh the manifest, commit, tag. **Done** (tag `v2026.11.05`).
2. [Claude + author] Back up the scans and spreads outside the artifact store (R2 / Dropbox / local). **Done locally** (`Archives/versforms/journal-originals-2026-11-05/` and `claude-project-artifacts-2026-11-05/`, both hashed); an offsite copy is still open.
3. [author] Confirm the name (`vers.forms`); [Claude] check handle and domain availability.
4. [author] Verify the first poems in the review studio (now live behind Access); sort them into Series (issue #105).
5. [author] Decide GRUW: file one batch before posting, or post without (both views are on issue #106; no decision yet).
6. [author] Pick poem 1 (`p001`, journal page order) and the first-post date (runbook: issue #113); [Claude] build the Instagram template from his material.
7. [author] Post.
