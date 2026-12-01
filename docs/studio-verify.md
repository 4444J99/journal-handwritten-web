# Studio: the Verify tab

The Verify tab (`studio/index.html`, tab "Verify") is the shortest way through gate (b) of
`docs/posting.md`: one piece at a time, only its unverified lines, one key per decision.

## What it shows

- **Next up.** Every piece (review items with `g` 1 to 3; "Lines outside the pieces", `g` 4,
  are left out) that still has lines left, ordered by fewest lines left first, ties in Studio
  order. Each row says how many lines are left. A summary line counts lines left, pieces left and
  pieces whose every line is verified.
- **One line.** The scan region of the current line (the line's box with one line height of
  context above and below, the line itself outlined) beside its machine reading. A line without a
  box shows its page or spread image. Clicking the scan, or `z`, opens the whole page with the
  line highlighted.
- **Counts.** `line N of M` (position among the lines that were unverified when the piece was
  opened), lines left in this piece, lines left in the queue and pieces left.

## Keys

| Key | Where | Does |
|---|---|---|
| `j` / `k`, arrows | list | move the selection |
| `Enter` | list | open the selected piece |
| `c` | line | confirm this line, then go to the next unverified line |
| `e` | line | open the correction field with the machine reading in it |
| `Enter` | correction field | save, then go to the next unverified line |
| `Esc` | correction field | cancel |
| `j` / `→` / `↓` | line | next line of the session |
| `k` / `←` / `↑` | line | previous line of the session (lines confirmed in this session stay reachable) |
| `s` | line | skip: leave this line unverified and go to the next unverified one (wraps round) |
| `u` | line | undo this line's review (deletes its document, as the Review tab's Undo does) |
| `n` | line | open the next piece in the Next up order |
| `z` | line | whole page |
| `Esc` | line | back to the list |

Keys are ignored while the scan viewer or the queue drawer is open, while focus is in a text
field (so typing in the correction field never triggers a command), and when the key is an
auto-repeat (`KeyboardEvent.repeat`): holding `c` confirms one line, not several. The open piece is
remembered in the browser (`localStorage`, key `jr.verifyItem`) and reopened on the next visit.

## What a confirmation is (unchanged)

Verify writes the same review documents as the Review tab, through the same two helpers in
`studio/index.html` (the block between `review-doc helpers begin` and `end`), which the Review
tab now also calls:

- confirm: `reviews/LINEID` = `{ status: 'confirmed', original: <machine reading>, at }`;
- save from the correction field: newlines become one space; unbalanced `[[ ]]` and an added or
  removed quotation placeholder are refused; text equal to the reading (after trimming) is written
  as a confirmation, anything else as `{ status: 'corrected', text, original, at }`.

Quotation placeholder lines are confirm-only, as in Review. Verify never writes a line that
already has a review document: `c` and `e` are disabled on it; to change it, `u` first. There is no
bulk action in the tab; each write is one keypress on the line on screen. (The Review tab's
existing "Confirm all remaining" button is unchanged.)

"Verified" in the counts is exactly gate (b): `status` `confirmed`, or `corrected` with a string
`text`. The stale-transcript hard stop (gate ii) is not part of the count.

## Code and tests

- `studio/verify-flow.mjs`: pure functions (`isVerified`, `unverifiedIds`, `nextUp`,
  `queueTotals`, session stepping). No DOM, no database. Loaded by `boot()` with `import()`.
- `tests/test_verify_flow.mjs` (node-tests suite of `tools/ci_local.py`): the module, plus the
  review-doc helpers sliced out of the page and run in a `vm`; it also checks that every
  `write('reviews', ...)` in the page goes through those helpers or is an undo, and that the Verify
  key handler ignores auto-repeat.
- `studio-cf/tests/verify-flow.browser.test.mjs` (studio-cf-node suite): headless Chrome against
  `wrangler pages dev` with a fresh local D1. It checks the Next up order and counts, that `c`
  writes one confirmation for the line on screen and advances, that a repeated `c` writes nothing,
  that `e` pre-fills the reading and `Enter` saves a correction, that skip and step write nothing,
  that a reload reopens the piece with the same counts, and that a read-only account writes nothing.
  Skipped when Chrome is not installed.
