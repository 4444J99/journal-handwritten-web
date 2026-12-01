# Follow-on contract: author-operated Cut (T08 hand-off)

Status: **contract prepared, tool not built**. 2026-11-05. This is a hand-off to the studio
integrator (issue #55). It records the data shape and invariants a Cut tab must satisfy; it does not
add a UI, choose a chance rule, or write any poem.

As built (2026-12-01): the studio's Cut tab exists (PR #184, issue #55). It shuffles, strikes, keeps
and reorders a piece's own lines, and a cut-up can draw single lines in from another piece; each
drawn line records `{piece, line}` in the version's `src` list (`cutUpSources` in
`studio/index.html`, `sources_for` in `tools/cut_up.py`). An erasure refuses drawn-in lines. A line
drawn from a non-Series pool is flagged in the tab and refuses Mark posted in the Release tab; the
public build refuses it outright. Order provenance is recorded per version (PR #350, issue #54):
seeded shuffles, hand moves, and (PR #364) `draw` / `remove` steps for drawn-in lines replay
exactly from the piece's source lines (`replay_order` in `tools/cut_up.py`). Drawing and removing
are selection, not ordering, so they do not change the order mode. The atom-level steps
(`select`, `keep`, `fold-in`, `stop`) and the `author-cut-private` session record below are not
built. An erasure's dropped lines are masked on the scan in the reader and in the Cut tab's preview
(issue #416; see "Erasure on the scan" below).

## Why this shape

Issue #54 asks the author to decide chance versus rule per poem, how borrowed lines are credited,
whether version history is published, and when to stop using the method. Issue #55 proposes a Cut
tab (shuffle / strike / keep own lines, no language model, saves a new version). The shared
source-region contract already gives every line, word and derived combination one identity and one
lineage. Cut therefore needs no second model of the poem: it operates on atoms and writes
combination atoms.

## Boundary

- **Author-operated.** The author chooses the source lines, the operation, the order, what is kept,
  what is struck, and when to stop. The tool performs no language generation and no interpretation.
- **No language model.** Markov/n-gram generation remains unresolved and is not part of this
  contract (issues #55, #56, #109).
- **Private by default.** A Cut session is `author-cut-private`; nothing becomes public because it
  was cut. Publication is a separate `public-release` check against the T03-style policy.
- **One new version, not an edit in place.** Output is staged as a new version through the studio
  integrator. The source version and its atoms stay intact.
- **Creative text is author-supplied.** The tool may reorder, strike or fold existing atoms; it may
  not write a new line.

## Data flow

```
selection (atom ids, eligibility-checked)
  -> ordered steps (recorded, replayable)
  -> combination atoms (operation = cut | fold-in | erasure)
  -> new version record (studio integrator)
  -> eligibility check for the target scope
```

### Selection

- Inputs are atom ids from the shared manifest, never text.
- A private Cut may use Reserve/Archive/unassigned material; the eligibility report records
  `inherited_pool` and the tool may not promote it.
- `withheld`/`deleted` material and withheld assets are refused in every scope.
- A reader-operated Cut (not built) must exclude Reserve and requires the participation decision
  (issue #56 / plan open item 3).

### Steps (author-recorded, replayable)

```json
{
  "step": 3,
  "action": "strike",
  "target_atom_ids": ["vf:atom:p001/p001-diary1-0/diary1/line-0-2"],
  "reason": "author decision; not a machine judgement"
}
```

Allowed actions: `select`, `order`, `strike`, `keep`, `fold-in`, `stop`. An `order` step records
either an explicit sequence or `{ "chance": "seed", "seed": 17 }`. The author chooses chance or rule
per poem; the tool records which was used and never chooses on its own.

**Built (issue #54, 2026-12-01): order provenance on every Cut-tab save.** The studio's Shuffle is a
seeded Fisher-Yates (mulberry32; `cutUpShuffle` in `studio/index.html`, `shuffle_order` in
`tools/cut_up.py`, one generator pinned by shared test vectors). A saved cut-up or erasure version
now carries:

```json
"order": {
  "mode": "mixed",
  "source": ["pg2-0-0", "pg2-0-1", "pg2-0-2"],
  "steps": [{ "op": "shuffle", "seed": 17 }, { "op": "move", "from": 0, "to": 2 }]
}
```

`mode` is `as-written` (no shuffle, no move), `chance` (shuffles only), `hand` (hand moves only) or
`mixed`. `source` is the piece's line ids as written; replaying `steps` over it and dropping the
struck lines gives exactly the record's `lines`, and both the studio (`cutUpOrder`) and
`cut_up.check_order()` refuse a record where it does not. The Cut tab shows the order so far
(mode, seeds, hand moves). Whether a seed is ever published, and whether chance or the hand is the
rule for a given poem, stay the author's; this records what was done and chooses nothing.

### Combination atom

Use the shared shape (see `docs/contracts/source-regions.md` §7):

```json
{
  "atom_id": "vf:atom:p001/p001-diary1-0/diary1/combination/cut-synthetic-1",
  "unit": "combination",
  "combination": {
    "operation": "cut",
    "input_atom_ids": ["…/line-0-0", "…/line-0-1"],
    "operator": "author",
    "rule": "reorder source lines, then keep or strike; author decides each step",
    "seed": null,
    "text_ref": null
  },
  "credit": { "origin_kind": "author", "credit_required": false, "credit_style": null }
}
```

This exact atom is in the synthetic fixture
`docs/pilots/t08-p001/fixtures/synthetic-combinations.source-regions.json`. It is a structural
placeholder; it is not a cut-up poem.

### New version

The studio integrator owns the version record. T08 only requires that the new version:

- has its own `version_id` and does not overwrite the source version;
- points at the combination atoms and their input atoms;
- keeps the source `line_id`s in `lineage.source_line_ids`;
- keeps borrowed-line credit fields;
- records the method (`method:cut-v1` or the studio's equivalent) with status and limits;
- is re-checked for the target scope before it is shown outside the private preview.

## Erasure on the scan (reader and Studio)

**Built (issue #416, 2026-12-01).** An erasure version is shown on the page image itself: each line
the erasure drops is masked on the scan, and each kept line is left untouched.

- **Which lines.** The dropped lines are `foldInModel(...).dropped` in `site/reader-features.js`:
  the lines of the version named by `sourceVersion` that the erasure's `P` does not keep. An
  erasure with no `sourceVersion` drops nothing that can be shown, so it gets no masks.
  `erasureMasks(version, {pieces, pages})` pairs each dropped line with its normalised page box
  (the reader's line geometry); a dropped line without a usable box gets no mask.
- **Style.** A mask is the struck-line style of the reader (`del`, `.pl .st`): the ground colour
  over the line's box and one 1.5px ink rule through it at 46% of its height. It is presentation
  only and adds no text.
- **Where, in the reader.** While an erasure is the version in view, masks are drawn on every scan
  leaf of its page (book scan view, study scan; on an original spread the box is placed through the page's
  crop `sp.cb`, and a spread without one gets no mask), on the facsimile dialog's scan (the overlay follows
  the image through zoom), and on the canvas draw path (`drawItem`: the whole-page crop and each
  line crop). An erasure keeps blocks its source version owns, so no line names it: the erasure is
  "in view" when the reader chose it (its version control, or a `#piece/<piece>/<version>` link),
  and the book's version control marks it current. Choosing any other version, tapping a line, or
  turning the page clears it. Closing the book keeps it on the canvas until the book is opened
  again; a version stack of the same piece on the canvas shows its own selected version instead.
- **Where, in the Studio.** With the Cut tab's method set to `erasure`, a preview above the line
  list shows each page of the cut with its struck lines masked the same way
  (`cutUpErasureMasks` in the cut-up helper block), so the author sees what the reader will show.
- **Data.** No erasure version exists in `site/data/j.json` yet; nothing here adds one. The tests
  use the fixture in `tests/fixtures/erasure/` (`version.json`: an erasure of `p001` keeping
  blocks 0, 2 and 4 of `diary1`). `node tests/fixtures/erasure/build.mjs OUT_DIR` writes a fixture
  build of the site with it (site/ itself is not written), and
  `node tools/verify_site.mjs --site OUT_DIR` checks that build.
- **Tests.** `tests/reader-erasure.test.mjs` (Chromium, desktop and a phone with reduced motion):
  every dropped line's box is covered, no kept line's box is touched, the facsimile overlay sits
  on the scan, the canvas masks exactly the dropped lines, and choosing the original version
  removes every mask. `tests/test_reader_cut_up.mjs` and `tests/test_cut_up.mjs` test the mask
  models without a browser.

## Eligibility invariants (must be tested)

1. A Cut over `withheld` material is refused in every scope.
2. A private Cut over Reserve is allowed, with `inherited_pool: reserve`; a public Cut of the same
   material is refused.
3. A borrowed input with no `credit_style` is refused publicly.
4. A combination with a missing input or a lineage cycle is invalid.
5. A public Cut requires Series pool, whitelist membership and a clearance digest covering the new
   manifest. The old manifest's clearance does not carry over.
6. Open source uncertainties remain warnings; they are not silently resolved by cutting.
7. No atom in the new version carries text; `text_ref` stays separate.

The executable positive/negative controls are in `tests/test_source_regions.py`
(`combination`, `borrowed`, `reserve`, `shared scan`, `misread`, `cycle`).

## Open decisions (author)

- Chance versus rule per poem, and whether the seed is published (issue #54).
- Which revised, struck or inserted atoms survive into the version stack; whether struck text is
  shown as history or omitted (issues #32, #54).
- Borrowed-line credit style (plan open item 6; issue #55).
- Whether version history is public (issue #54).
- Participation: whether reader cuts count toward the 100 or sit around it (plan open item 3).
- When to stop using the method for a poem (issue #54).
- Whether a corpus-only Markov generator is allowed under the no-AI-text rule — **unresolved; do not
  build** (issues #55, #56).

## Integration

The Cut UI is staged through the studio integrator. T08 provides the atom shape, eligibility and
tests; it does not edit `studio/` or add a tab. Any UI must keep controls hidden until requested
(standing author rule) and must not display technical provenance text in the work surface.
