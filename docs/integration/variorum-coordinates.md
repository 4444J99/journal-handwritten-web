# Variorum coordinate grammar — frozen (JHW #198, step 1)

Frozen 2026-11-29 (ranked-queue-build 22:15 EST, loop PR for
journal-handwritten-web#198). This is the strict form of the micro-address
the review's six tightening points asked for. `tools/validate_coord.py`
implements exactly this grammar; anything it rejects is not a coordinate.

## The six tightening points, frozen

1. **Genesis siglum: C/S only.** `C` = Codex (original notebook),
   `S` = Supplementum (later interpolations). `A`/`I` are retired and never
   appear in a coordinate, a caption, or a hashtag.
   These are genesis sigla, not the corpus lanes `C`/`N`/`P` of the README;
   [`docs/sigla.md`](../sigla.md) sets the two systems side by side.
2. **Sentence indexing is poem-global.** `S01`, `S02`, … run across the whole
   piece and are never restarted per stanza. Sentence IDs are unique and
   stable within a stratum: a sentence's words are one contiguous run in
   reading order, and an `S` value never reappears after a higher one.
3. **Line numbering is poem-total.** `L01`, `L02`, … run across the whole
   piece. `L07` is unambiguous on its own; there is no stanza-relative
   parallel system.
4. **Sub-word precedence: `.m` is the default.** When a word carries both
   morphemes and syllables, a bare sub-word address means the morpheme
   sequence; `.s` requires explicit selection. Punctuation is **never**
   counted in `.C[nn]` (grapheme letters only) and **always** uses `.p[n]`.
   Hyphenated compounds without spaces are a single `W[nn]` token; internal
   hyphens are tracked as `.p[n]` on that word.
5. **Stratum identity and parentage.** Every non-`r0` stratum declares its
   `parent_stratum_id`, and that parent must exist. Apparatus-note anchors
   (`anchor_start`, `anchor_end`, `target_coord`) must resolve to an existing
   node in the referenced stratum's AST — a dangling anchor is an error,
   caught by the validator, not by a reader.
6. **Publication is three-state.** `pub_status` is `draft` / `preview` /
   `public`. There is no binary `is_published` anywhere in the AST.

## Grammar

```
piece     := "JHW." slot "-" genesis stratum
slot      := 3 digits                        ; 001, 042 — the piece number
genesis   := "C" | "S"
stratum   := ".r" 1+ digits                  ; .r0, .r1, …
micro     := "P" 2 digits "." "S" 2 digits "." "L" 2 digits "." "W" 2 digits
             [ sub ]
sub       := ( ".m" 1+ digits [ ".C" 2 digits ] )
           | ( ".s" 1+ digits [ ".C" 2 digits ] )
           | ( ".C" 2 digits )
           | ( ".p" 1+ digits )
address   := micro | piece ":" micro
```

- `P`, `S`, `L`, `W` are exactly two digits, zero-padded (`P02`, not `P2`).
- `.m`, `.s`, `.p` indices are 1-based and unpadded (`.m1`, `.p1`).
- `.C` indices are 1-based and two digits (`.C03`), counting the characters
  of the canonical word only — never punctuation, never a space.
- A `.C` after `.m` / `.s` addresses a character *within that morpheme /
  syllable*; a bare `.C` addresses a character of the whole word.
- `.p[n]` addresses the n-th punctuation character attached to the word, in
  surface order (e.g. `W01.p1` is the em-dash in `for—this`).

## Examples (the record's own, now frozen)

```
JHW.042-C28.r1                          full stratum
JHW.042-C28.r1:P02.S03.L07.W04.m2      morpheme 2 of word 4
JHW.042-C28.r1:P02.S03.L07.W04.m2.C03  character 3 of that morpheme
P01.S02.L02.W01.p1                     the em-dash after "for" (micro-address alone)
#042 · C28 · r1                        short public label (not a coordinate)
```

## Worked example — the record's L01/L02

```
L01  "When is it for? Who is it"
     W01 When  W02 is  W03 it  W04 for.p1(?)  W05 Who  W06 is  W07 it
     S01 covers W01–W04; "for?" ends S01, so W05 starts S02.
L02  "for—this unmasked iron"
     W01 for.p1(—)  W02 this  W03 unmasked  W04 iron
     S02 continues across the line break: orthogonal S/L coordinates survive
     enjambment exactly because S is poem-global and L is poem-total.
```

## What the validator checks

`tools/validate_coord.py` checks, for a whole AST: every word coordinate
parses and matches the word's position (stanza, sentence, line, index);
`S` starts at 01, never decreases, never restarts; `L` increases by exactly
1 per line from 01; `P` runs P01… in order; every `.m` / `.s` / `.C` /
`.p` index is in range for its node; non-`r0` strata declare an existing
parent; every apparatus-note anchor resolves to a real node.

Sub-word spans (rule R4 of the #200 draft, `validate_coord.subword_span_errors`):
syllables, when a word has them, partition it. Each syllable is non-empty, ids
run `s1…`, and their texts concatenate to the word exactly, so `.s<n>.C<nn>`
always lands on a character of the word. A morpheme that carries a
`char_span` lies inside the word, matches the surface slice, and starts where
the previous one ended. Morphemes without `char_span` are canonical MorphSeg
segments and are not position-checked.

The builder meets this by splitting each word at pyphen's break positions on
the word itself (an internal hyphen stays in the part before it). CMU stress is
attached only when its syllable count equals the number of parts. One CMU
syllable keeps the whole word as one stressed syllable; any other mismatch
keeps the parts with stress `?`. Before this rule an enriched build gave 475 of
the corpus's 8,470 words an empty syllable and 77 syllables that did not rejoin
their word. `check.py` builds without enrichment, so its gate is unchanged.
