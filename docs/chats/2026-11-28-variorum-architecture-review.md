# Variorum architecture review: C/S standardization, photo metadata, MorphSeg/UD, TEI P5 and AST expansion

| | |
|---|---|
| Chat | [Issue #198](https://github.com/4444J99/journal-handwritten-web/issues/198) (notebook chat held 2026-11-28; filed 2026-11-29) |
| Last activity | 2026-11-30 (America/New_York); last comment 2026-11-30 03:21 |
| Repository | `4444J99/journal-handwritten-web` |
| Basis of this record | issue body and all comments, read 2026-12-01 |
| Status | Chat externalized as a verbatim record; steps 0-2 of a ranked plan built in draft PR #208; steps 3-6 not built. |

## Produced
- The issue body is a verbatim export of one notebook chat from the `versforms` notebook. It holds a logic review of the variorum system, a set of research turns, and a final review-and-expansion answer.
- Logic review (assistant text pasted into the context block): six points to tighten before metadata generation.
  - One genesis siglum pair, frozen.
  - Sentence IDs poem-global and stable within a stratum.
  - Poem-total line numbering preferred over stanza-relative.
  - Precedence rule between morpheme (`.m`) and syllable (`.s`) selectors, and a frozen rule for punctuation addressing.
  - Every non-r0 stratum declares its parent; apparatus notes may only target coordinates that exist in the referenced stratum.
  - A three-state publication model (draft / private-preview / public) instead of a binary flag.
- Post-metadata derivation: a post is a projection of a stratum plus an optional apparatus note plus an optional coordinate span. Label forms `JHW.042-C28.r1` (canonical) and `#042 · C28 · r1` (short); caption templates per post type (artifact, revision, zoomed sub-word, micro-citation); alt-text rules; deterministic hashtag set; a four-slide carousel sequence; a structured payload (canonical, short label, excerpt, caption, alt text, hashtags, notes).
- Research summaries by the assistant, neutral description only:
  - Photo metadata layers (EXIF/XMP/IPTC, page geometry, content linkage) with Python tools.
  - Morpheme-segmentation options: MorphSeg, Morfessor 2.0, Polyglot, LLM-based review. SIGMORPHON 2022 shared-task results were summarised, with English word-level F1 figures reported (about 93.8 for the winning system, about 90.5 for the Tü_Seg system, about 0.913 reported for MorphSeg).
  - TEI P5 Primary Sources and Critical Apparatus modules, `surface`/`zone`/`graphic`, `@facs` patterns, and a mapping table from the project's concepts to TEI.
  - spaCy morphology is feature-based (Universal Dependencies features), while MorphSeg gives morpheme segments. The two are stored as separate layers in the AST (`ud` and `morphemes`).
- Final assistant review (friction points):
  - Tokenization drift between OCR, spaCy and the AST: use a canonical tokenizer first, align by character offsets.
  - Tesseract performs poorly on handwriting: treat the human transcription as ground truth and align lines to ink rows.
  - Freeze a grammar for hyphenated compounds and punctuation in the micro-address.
  - Syllable scansion (`.s`) has no automatic generator: add `pronouncing` and `pyphen`.
  - Add a deterministic token-level diff between strata (`difflib.SequenceMatcher`) for redline slides and TEI `<app>` blocks.
- Expansions proposed in the review:
  - A unified AST builder module (canonical tokens, MorphSeg, UD features, syllables).
  - Schema additions: a `captures` table, `capture_id`, `pub_status` and `diff_from_parent_json` on strata.
  - A deterministic TEI P5 emitter example.
  - Three next steps: coordinate validator (`validate_coord.py`), batch ingest of capture EXIF plus diplomatic r0 texts for about 64 notebook photos, and a post-payload function `derive_post_payload`.
- Comment 2026-11-30 01:38 (posted under the owner's account; the plan text is assistant-style, see Status), "Implementation plan, ranked-queue loop". It checked the record against repository main at commit `995e8e10`:
  - The `pieces` / `strata` / `apparatus_notes` schema and the "existing build script" the record assumes do not exist in that commit.
  - The real store is the Nov 7 variorum builder (stand-off `parts` / `composites` records in `vf_docs` collections), whose handoff ruled "No new D1 tables are required".
  - The AST, tokenizer, MorphSeg, TEI and captures code does not exist yet. `requirements.txt` lacks spacy, morphseg, pronouncing, pyphen and exifread.
  - Acceptance runs through `tools/ci_local.py` because hosted runners are billing-blocked (#111).
  - Seven steps: 0 reconcile the store; 1 freeze the coordinate grammar plus `tools/validate_coord.py`; 2 `tools/variorum_ast.py`; 3 `tools/ingest_captures.py`; 4 publication state and inter-strata diff; 5 `tools/tei_emit.py` (export only); 6 `tools/derive_post.py`; 7 tests and CI wiring.
  - Sibling records #199, #200 and #201 are out of scope.
- Comment 2026-11-30 08:21, build receipt: steps 0-2 landed as draft PR #208 (head `304ee3f5`, base `995e8e10`).
  - Local gate: 779 py-tests with 29 failures, 5 errors and 122 skipped, and the failure list is identical to the pre-change baseline (pre-existing environment failures). New tests: 22 pass, 1 skipped (enrichment test skips when the MorphSeg model is not cached).
  - Other results: `check` OK; `studio-cf-py` 69 tests OK; `release-gate` PASS; `node-tests` 194 pass and 1 pre-existing failure (`reader-permalink`); `studio-cf-node` 5 environment-only timeouts.
  - Two regressions caught and fixed in the PR: `bootstrap_env.py --check` output contract (enrichment report moved to stderr), and the MorphSeg wheel's top-level `tests` package shadowing the repository's `tests/` (fixed with `tests/__init__.py`).
  - Steps 3-6 (capture ingestion, publication state and diff, TEI emitter, caption serializer) are follow-ons, not in the PR.

## Author decisions (stated by him)
All of his turns in this chat are short directives. The long context block and the assistant answers are not his statements.

**Archive model**
- Standardize the genesis siglum to C/S across all components (he asked for this; the assistant then recorded it as locked and A/I as retired).
- "We should also pull metadata from the photos that captured each piece where we can" (instruction to extract capture-photo metadata).

**Other** (research directions he gave, each an instruction to explore, not a build decision)
- Explore computational tools for morpheme segmentation, then SIGMORPHON morphological tools, then MorphSeg integration details.
- Investigate TEI XML standards for manuscript encoding, then TEI surface encoding, then TEI `@facs` usage.
- Investigate spaCy morphological analysis, then Universal Dependencies features.
- Final prompt: "review and expansion of the work" (asked for a critical review plus expansions; the assistant's answer is under Produced).

## Left open by the author
- Nothing is stated as open in his turns.
- The plan comment lists questions for him that he has not answered in this issue: whether a new table is needed (overturning the "no new D1 tables" ruling), and whether to merge PR #208 ("Merge is Anthony's call").

## Plan / next steps
- Suggestion (assistant), from the review: freeze the coordinate regex and validator; batch-ingest capture EXIF and diplomatic r0 texts; build the carousel and caption serializer.
- Suggestion (assistant), from the plan comment: store AST, anchors and captures as `vf_docs` collections rather than new tables; write the strict grammar to `docs/integration/variorum-coordinates.md`; keep TEI as an export target only; tests golden-checked on the p001 two-version source.
- Author-directed: none beyond the C/S freeze and the research directions above.
- Next per the receipt: steps 3-6 as follow-on work; merge decision on draft PR #208 rests with the author.

## Status
- Research chat complete; plan steps 0-2 built in draft PR #208 (not merged as of the last comment); steps 3-6 unbuilt.
