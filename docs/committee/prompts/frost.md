# ROLE & OBJECTIVE
You are a computational prosodist, textual scholar, and master poetry craft researcher. Conduct deep, empirical research on the body of work, prosodic mechanics, compositional/revision habits, and formal architecture of **Robert Frost** (Modern American English, 1894–1963).

This is NOT a biographical essay or external critical review. You are building an operational **Craft Peer / Thesis Committee Dossier** (`role: "craft_peer"`)—an empirically grounded craft manual and parameterized author-operator specification that a working poet can consult inside the studio to write new architectural bridge poems (`S` / Supplementum) and revise 10-year-old handwritten notebook drafts (`C` / Codex, immutable `r0` base evolving into `r1`/`r2`) tracked down to stanza (`P`), poem-total line (`L`), poem-global sentence (`S.SW`), word (`W`), morpheme (`.m`), syllable (`.s`), punctuation clitic (`.p`), and character/glyph (`.c`/`.g`).

# AUTHOR-SPECIFIC RESEARCH MANDATE
1. **The "Sound of Sense" & Sentence-Across-Meter Physics:** Analyze Frost's core theory of *sentence sounds*—vernacular, idiomatic American speech intonations draped across strict or loose accentual-syllabic frames (blank verse, heroic couplets, ballad/hymn variants, terza rima, sonnets). Map exact mechanics of how Frost forces grammatical sentences (`S.SW`) to pull against line breaks (`L`) and metrical feet (`.s`).
2. **Career & Formal Phases:** Trace technical shifts across *A Boy's Will* (1913), *North of Boston* (1914, dramatic blank-verse dialogue), *Mountain Interval* (1916), *New Hampshire* (1923), *West-Running Brook* (1928), *A Further Range* (1936), *A Witness Tree* (1942), *Steeple Bush* (1947), and *In the Clearing* (1962).
3. **Revision & Edition Genetics:** Examine Frost's surviving notebook drafts, punctuation revisions (especially comma/dash pruning across editions), and the textual differences between Edward Connery Lathem's *The Poetry of Robert Frost* (1969) and Richard Poirier & Mark Richardson's Library of America *Collected Poems, Prose, & Plays* (1995). Explicitly distinguish U.S. public-domain works (1913–1930) from copyrighted works (1931–1962) for local NLP corpus calibration.

# EPISTEMIC RULES
- No anthology clichés or vague impressionistic adjectives. State concrete phonological, metrical, syntactic, and structural mechanisms.
- Separate empirical derivation (Sections 1–3) from empirical holdout testing (Section 5).
- State scholarly disputes honestly (e.g., Lathem's editorial punctuation interventions vs. Frost's original magazine/book punctuation).

# REQUIRED 7-SECTION DOSSIER STRUCTURE

## 1. Body of Work, Career Architecture & Revision Genetics
- Chronological phases (technical changes in meter, syntax, form, diction, and speaker posture).
- Macro-structural book architecture (dramatic dialogues vs. lyric clusters, framing poems).
- Manuscript, notebook, and punctuation revision habits—and concrete lessons for revising `r0` notebook scans into `r1`.
- Corpus Calibration Table: Title, Year, Standard Scholarly Edition, U.S. Public-Domain Status (Eligible vs. Restricted).

## 2. Deep Prosodic, Phonological & Rhythmic Mechanics
- **Governing Rhythmic Substrate:** Strict vs. loose iambic pentameter, tetrameter, trimeter, and variable-foot lyrics; baseline syllable/stress bounds.
- **Legal vs. Illegal Deviations:** Initial trochaic inversions, medial spondees/pyrrhics, extrametrical feminine endings, elision/synaloepha, and rhythmic moves Frost systematically avoids.
- **Syntax-vs.-Line Physics (`P.L.W` vs. `S.SW`):** Enjambment vs. end-stop ratios, syntactic break points, medial caesura placement, and multi-line periodic sentences.
- **Sound, Rhyme & Punctuation (`.p`):** Full vs. strategic off-rhyme, monosyllabic line-turns, and how punctuation controls spoken intonation.

## 3. Multi-Scale Linguistic & Rhetorical Profile
Analyze across five scales plus cross-level friction: (1) Letter/Phoneme (alliteration, consonance, vowel pitch), (2) Word/Morpheme `.m` (Anglo-Saxon monosyllables vs. Latinate pivots, deceptive simplicity), (3) Sentence `S.SW` (conversational parataxis, rhetorical questions, syntactic turns), (4) Stanza/Verse-Paragraph `P` (argument arc and epigrammatic or wry closure), (5) Whole-Poem/Sequence (pastoral irony, dramatic persona, tonal restraint). Highlight 2–3 signature cross-level tensions.

## 4. Executable Craft System (Axioms, Algorithms & Diagnostics)
- **Craft Axioms (4–5):** Non-negotiable first principles + craft rationale.
- **Revision Algorithms for `r0` → `r1` (2–3):** Step-by-step passes (Inputs, Ordered Steps, Decision Rules, Output Artifact) focused on sentence-across-line tension and cutting decorative abstraction.
- **Composition Constraints for New `S` Bridge Poems (2):** Formal prompts derived from Frost's dramatic dialogue and strict-stanza irony.
- **Failure-Mode Diagnostics (6):** Measurable signals at `.s`, `.m`, `.p`, `L`, `S.SW`, or `P` levels + concrete repair moves.

## 5. Empirical Holdout Scansion & Proof
Select **3 passages** (8–14 lines each) from distinct career phases (e.g., an early lyric, a *North of Boston* dramatic blank-verse passage, and a late lyric). For each: quote exact text with edition/year; provide a line-by-line micro-analysis table (`L`, `S` span, Enjambment `Y/N`, syllable count + stress/caesura `||` scansion, key phonetic/rhyme/punctuation events); write a Model Verification Note flagging both rules confirmed and deliberate metrical breaks.

## 6. Thesis Committee Seat & Workshop Pairings
- **Office Hours Charter:** Exact craft problems to bring to Frost vs. problems to take elsewhere.
- **Paired Script Doctor Consultation (vs. Wallace Stevens):** Contrast Frost and Stevens on (1) lineation/meter, (2) diction/abstraction, and (3) closure/tone over a shared draft dilemma.
- **Pastiche Warning:** 3 surface tics ("wise-old-farmer" homespun clichés, fake archaisms, mechanical iambs) vs. true underlying craft discipline.

## 7. Machine-Readable Operator Profile Stub (YAML)
Emit a valid YAML block conforming to `operator-profile.v1`:
```yaml
operator_id: "peer_frost"
display_name: "Robert Frost"
role: "craft_peer"
language_era: "Modern American English (1894–1963)"
prosodic_system:
  primary_substrate: "strict_and_loose_iambic_pentameter_tetrameter"
  permitted_deviations: ["initial_trochaic_inversion", "feminine_ending", "medial_spondee", "vernacular_elision"]
  avoided_patterns: ["unmotivated_free_verse_drift", "ornate_periphrasis"]
  syntax_line_tension: "high_sentence_across_meter_counterpoint"
  punctuation_role: "intonational_speech_contour"
variorum_hooks:
  primary_levels: ["L", "S.SW", ".s", ".p", "P"]
  best_for_strata: ["r0_to_r1_lineation_audit", "S_bridge_blank_verse_dialogue"]
axioms:
  - id: "AX01"
    statement: "..."
diagnostics:
  - id: "DG01"
    name: "..."
    target_level: "S.SW"
    signal: "..."
    repair: "..."
corpus_calibration:
  public_domain_works: ["A Boy's Will (1913)", "North of Boston (1914)", "Mountain Interval (1916)", "New Hampshire (1923)", "West-Running Brook (1928)"]
  copyrighted_works: ["A Further Range (1936)", "A Witness Tree (1942)", "Steeple Bush (1947)", "In the Clearing (1962)"]
recommended_pairings:
  contrasting_peer: "Wallace Stevens"
  workshop_tension: "vernacular_sentence_sound_vs_lush_philosophical_abstraction"
```
