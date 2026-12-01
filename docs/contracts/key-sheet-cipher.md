# Follow-on contract: Key Sheet and page:line:word book cipher (T08 hand-off)

Status: **contract prepared 2026-11-05; the private enciphering tool `tools/key_sheet.py` was built
2026-12-01** (see "Tool" below). No puzzle surface, lock, hint or public page exists. This was a
hand-off to the studio integrator (issue #52 / #53). It defines the key, the enciphering operation and the eligibility
rules. It contains no plaintext, no key sheet, no clue and no solution, because none has been
supplied by the author.

## Boundary

- **Author-supplied material only.** The plaintext sentence, the source pages, the key sheet and the
  hints come from the author. The tool may construct the index and show the result; it may not
  invent a message, a key or a clue.
- **Book cipher first.** The suggested first build is the Key Sheet plus a `page:line:word` book
  cipher (issue #52). Other mechanics in the research report are not settled.
- **No prizes, leaderboards or Zodiac imagery.** These were Claude suggestions in issue #53, not
  author decisions; none is implemented.
- **Private until cleared.** Enciphering a published poem is a new public use. It needs its own
  `cipher-public` eligibility check and clearance; publication of the poem does not imply permission
  to encipher it.
- **Locks/hints/credit unresolved.** Auto-opening locks after a few weeks, clue style, solver credit
  and hint policy are author decisions (issues #52, #53).

## Key model

A key sheet is an ordered mapping from symbols to source positions. Positions are the shared atom
coordinates, never copied text:

```json
{
  "key_id": "synthetic-key-fixture-not-a-real-key",
  "status": "synthetic-fixture-not-authored",
  "source_piece_id": "p001",
  "source_version_id": "p001-diary1-0",
  "alphabet": ["a", "b", "c"],
  "entries": [
    {
      "symbol": "a",
      "page_id": "diary1",
      "line_id": "diary1-0-0",
      "word_ordinal": 0,
      "atom_id": "vf:atom:p001/p001-diary1-0/diary1/line-0-0/word-0"
    }
  ]
}
```

Rules:

- Each entry points at a word/glyph atom that exists in the shared manifest.
- The key sheet may be printed and kept private; its public hints are a separate, author-supplied
  list.
- A key sheet may not use withheld material, a withheld version, or a line under a strike-through
  veto.
- The alphabet and ordering are author choices. Duplicate symbols are allowed only if the author
  records the disambiguation rule.

## Enciphering operation

```
plaintext (author-supplied, private)
  + key sheet (author-supplied, private)
  -> sequence of source atoms (one per symbol)
  -> cipher combination atoms (operation = cipher)
  -> cipher-public eligibility check
```

- The plaintext is never committed to this repository. It lives in the author's private store,
  referenced by `text_ref`; the manifest stores only the resulting atom ids.
- If a symbol has no key entry, the operation stops and reports the gap. It does not guess.
- The result is a `combination` atom with `operation: "cipher"` and the key entry's atom as its
  input. Its lineage carries the source `line_id`s and root assets.
- Reusing a word from a Reserve/Archive piece is refused for `cipher-public`, even when the key
  sheet is private.
- A cipher over an author's own Series poem still requires clearance for the exact manifest digest
  and a shared-scan resolution if the page is shared.

## Solver credit and hints (unresolved)

Before any public puzzle ships the author must decide:

- whether solvers are credited, in what style, and where (issue #52);
- hint style and timing, and whether locks auto-open (issues #52, #53);
- whether the ciphertext reuses a published poem or a private/Reserve page (issue #53);
- the veto list of private strike-throughs that must never be dug up (issue #53);
- whether "puzzle" joins the Release tab's prep checklist (issue #53, suggestion only).

None of these has a recorded author decision, so no hint text, lock timer, credit surface or
leaderboard exists in this contract.

## Synthetic fixture

`docs/pilots/t08-p001/fixtures/synthetic-combinations.source-regions.json` contains one cipher
combination:

```
vf:atom:p001/p001-diary1-0/diary1/combination/cipher-synthetic-1
  operation: cipher
  input: one word atom
  method: method:key-sheet-fixture-v1
```

It is labelled synthetic, has no plaintext and no solution, and exists only to exercise lineage and
eligibility. The private pilot policy allows it privately; a public cipher scope would refuse it
because the pilot piece is `unassigned` and not cleared.

## Eligibility invariants (must be tested)

1. `cipher-public` refuses `reserve`, `archive`, `withheld` and `unassigned` pools.
2. A withheld asset or withheld page is refused in every scope, including private key construction.
3. A version excluded from `cipher-public` cannot be used, even if it is allowed privately.
4. A strike-through veto that covers `cipher-public` removes the line from the key.
5. A public cipher needs a clearance digest covering the cipher manifest and, on a shared scan, every
   neighbour cleared or a page-level remedy.
6. A key entry whose atom is missing or whose lineage does not close is invalid.
7. No plaintext, clue or solution field is present in any committed manifest.

The engine-level controls for 1–6 are in `tests/test_source_regions.py`; the key-entry checks are in
`tests/test_key_sheet.py`.

## Tool

`tools/key_sheet.py` is the author-operated implementation of this contract. It runs locally and is
private: it refuses to read the sentence from inside the repository, refuses to write its output there,
and accepts a key sheet inside the repository only when it is marked `synthetic-fixture-not-authored`.

```
python3 tools/key_sheet.py validate --manifest M --policy P --key KEY.json [--scope private-local|author-cut-private|cipher-public]
python3 tools/key_sheet.py encipher --manifest M --policy P --key KEY.json \
    --plaintext-file SENTENCE.txt --out CIPHER.json [--combinations-out COMBOS.json] [--scope ...]
python3 tools/key_sheet.py resolve --manifest M diary1:2:1 diary1:2:3:1
```

- **Key sheet**: the JSON shape above, schema `versforms.key-sheet.v1` (optional). Optional author
  switches: `case_fold` (true/false; default false, so `A` and `a` are different symbols) and
  `duplicate_rule` (`first` or `cycle`). A key that lists a symbol twice without a `duplicate_rule` is
  refused. Multi-character symbols are allowed and are matched longest first.
- **Validate** checks every entry against its atom (page, line, word, glyph ordinal, piece and
  version) and against lineage closure. It then runs the eligibility engine (`tools/source_regions.py`) for
  the scope, so a key is refused exactly where the engine refuses: withheld pages and assets in every
  scope, strike-through vetoes for their scopes, Reserve/Archive/unassigned pools for `cipher-public`.
  It warns about alphabet symbols that have no entry. It never accepts text fields (`plaintext`,
  `hint(s)`, `clue(s)`, `solution`, `answer`, `message`, or any transcription key).
- **References** are `page:line:word` for a word atom and `page:line:word:glyph` for a glyph atom. Lines
  are numbered from 1 in reading order on the page (`global_line_index`). Words and glyphs are numbered
  from 1 within their parent.
- **Encipher** splits the sentence into groups at whitespace and maps each symbol to its key entry. If
  any symbol has no entry it stops and lists each gap (offset and symbol) instead of guessing. The
  record (`versforms.book-cipher.v1`) holds the reference groups, the atom ids, the key's SHA-256 and the
  manifest digest. It never holds the sentence.
- **Combinations** (`--combinations-out`): the manifest plus one `operation: "cipher"` combination atom
  per symbol, each with its key entry's atom as input, under method `method:key-sheet-v1`. The result is
  verified with `source_regions.verify_manifest` before it is written.
- **Resolve** turns references back into atom ids and source-pixel boxes, for checking a cipher against
  the page. It prints no text.

`tools/book_cipher.py` ([docs/puzzles.md](../puzzles.md), #53) is the keyless companion: a word book
cipher with the same `page:line:word` references, drawn from every line the author has reviewed and the
reader shows (no atom manifest needed), plus answer locks for extras (`site/puzzle-lock.mjs` opens them
in the browser). It holds no Key Sheet logic of its own.

Still the author's: the key sheet, the sentence, the page to cut glyphs from, every hint and clue, and
each decision listed under "Solver credit and hints".

## Integration

The Key Sheet generator and any puzzle surface are staged through the studio integrator. T08
supplies the coordinate contract and eligibility; it does not add a tab, a lock, a hint or a public
page. Keep the work surface free of technical provenance text and hidden controls until requested.
