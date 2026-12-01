# Verify tab: line verification in the Studio

Technical note. The Studio's **Verify** tab (`studio/index.html`, logic in
`studio/verify-flow.mjs`) is a faster way to do what gate (b) of
`docs/posting.md` asks for: a review document for every line of every version
of a piece. It records the same documents as the Review tab. It adds no new
kind of review and never confirms a line on its own.

## What it shows

- **Next up**: every piece (items with `g` other than 4) that still has a line
  to verify, ordered by fewest lines left, ties in the Studio's item order. The
  head line gives the lines left in the whole queue, the number of pieces they
  sit in, and how many pieces are fully verified. "Other lines on pages"
  (`g` 4) are not pieces and are not listed; they stay in the Review tab.
- **One piece**: opening a piece starts a session over the lines that were not
  verified when it opened, in reading order. For the current line the tab shows
  the scan region (the line's box, with a little of the lines above and below and
  the line itself outlined; the whole page where the line has no box), the
  machine reading rendered with its markup, and its status. The counts show the
  position in the session, the lines left in this piece and the lines left in the
  queue.
- When no line is left, the tab says the piece is verified and offers the next
  piece on the list, and a **Last line** button (`←`) that shows the line just
  verified again, so a mistaken last confirmation can be undone by touch too.

## Session summary

The list screen (where `Esc` and **Back to list** land when the author stops)
opens with **Last session**, read from the review documents and nothing else
(`sessionSummary()` in `studio/verify-flow.mjs`):

- **Last session**: the session's first and last review time. A session is the
  run of review times (`at`) ending at the newest one, with no gap longer than
  30 minutes (`SESSION_GAP_MS`). Because the times come from the documents, the
  summary is the same on any device and after a reload, and it includes lines
  reviewed in the Review tab.
- **Lines**: reviews from the session that count as verified (see below), split
  into confirmed and corrected. A review that is stale or incomplete is not
  counted; an undone review no longer exists and is not counted.
- **Pieces verified**: pieces fully verified now that have a line verified in
  the session.
- **Nearest to done**: the first three pieces of Next up, with lines left.
- **Next session**: a **Start** button naming the first piece of Next up and
  its first unverified line in reading order; it opens that piece (keyboard:
  `Tab` to it, `Enter`). "Nothing left to verify" when the queue is empty.

The summary writes nothing; no review document is created or changed by
viewing it. With no timed review there is no summary.

## Keys

| Key | Action |
|---|---|
| `C` | Confirm this line and move to the next unverified one |
| `E` | Open the correction field, filled with the machine reading (or the line's existing correction) |
| `Enter` (in the field) | Save and move to the next unverified line |
| `Esc` | Close the field without saving; outside the field, back to the list |
| `←` / `K`, `→` / `J` | Previous / next line in the session (verified lines included, so a mistake can be found) |
| `S` | Skip: move to the next unverified line without writing anything |
| `U` | Undo: delete this line's review (as the Review tab's Undo) |
| `V` | Open the whole page with the line outlined |
| `↑` / `↓`, `Enter` | In the list: choose a piece, open it |

Every action has a button too, for touch. A held key does not repeat a
confirmation, a correction or an undo: `keydown` events with `repeat` set are
ignored for those actions, and in the field `Enter` saves only on a fresh press.

## What counts as verified

`lineState()` in `studio/verify-flow.mjs`:

- `confirmed`, or `corrected` with a string `text` (gate b), **and**
- `original` equal to the current machine reading in `studio/data/review.json`
  (gate ii, "stale transcript").

Anything else is offered: no review, a review with another status or a
correction without text (`incomplete review`), and a review whose `original` no
longer matches (`reading changed`). The Review tab's own counters are unchanged
and still count any review document, so the two tabs can differ by those cases.

A line that has a correction (current or stale) cannot be confirmed with `C`:
that would replace the author's correction with the machine reading. It has to go
through `E`, where the field opens with the earlier correction.

## What is written

Exactly what the Review tab writes, through the page's one write path
(`write('reviews', LINEID, doc)`), one document per keypress:

| Action | Document |
|---|---|
| Confirm | `{status: "confirmed", original: <machine reading>, at: <ISO time>}` |
| Correct, text changed | `{status: "corrected", text: <field>, original: <machine reading>, at}` |
| Correct, text unchanged | the confirmed document above |
| Undo | the review document is deleted |

The editor rules are the Review tab's: newlines fold to one space, `[[ ]]` must
balance, a quotation placeholder can be neither added nor removed, and
quotation lines are confirm-only. A read-only session writes nothing.

The Verify tab has no "confirm all" and no loop that writes. The Review tab's
existing "Confirm all remaining" button is untouched; it is the author's to keep
or remove.

## Sync

The tab re-renders only when something it shows changes (the Cloudflare adapter
polls about every 15 s). Lines verified elsewhere during a session leave it;
lines verified in the session stay, so Previous can return to them. Until the
review collection has arrived the tab says "Loading reviews…" rather than
offering every line. The open piece is remembered per browser (`jr.verifyItem`)
and reopened while it still has lines left.

## Tests

- `tests/test_verify_flow.mjs`: the module (states, ordering, cursor, documents,
  keys) and two source checks on `studio/index.html`: the Review tab still writes
  the documents the module builds, and the Verify block has exactly three writes
  (correction, confirmation, undo), none inside a loop.
- `tests/test_verify_flow_browser.mjs`: the real page in headless Chromium with
  an in-memory stand-in for `window.claude` (no network, no database): list order
  and totals, one write per `C`, nothing written by a held key, the correction
  field's content and document, Skip/Previous/Next, Undo (by key and by touch from
  the done screen), Next piece, read-only,
  phone-width layout in light and dark, and the session summary after
  stopping (counts, pieces, Start by keyboard, no write). Skipped, with the reason, when
  Playwright or Chromium is missing. `VERIFY_FLOW_SHOTS=DIR` saves screenshots
  locally; they show poem text and must not be committed.

Both run under `node-tests` in `tools/ci_local.py` (every `tests/*.mjs`).
