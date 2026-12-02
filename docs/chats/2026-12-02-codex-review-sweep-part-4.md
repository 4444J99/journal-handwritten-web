# Codex review sweep, part 4

## Produced

- Rechecked all 23 inline Codex review findings on merged pull requests #350, #353, #356, #358, #360, #361, #363, #365, #366 and #372 against the current repository. Each finding and what happened to it is listed in the body of PR #476.
- Nine findings were already fixed on main: grid preview ×3 (0beefe3, #392), the `.vmk` curly quotes (7068a48, #374), and committee ×5 (later commits inside #361 itself, squashed as b8e63d6). Each gets a reply on its old pull request.
- Fixed the rest, each with a regression test:
  - `tools/hundred_goal.py`: the layer check follows the reader's stack `reader.st`.
  - `tools/translation_audio.py`:
    - Stanza IDs number contiguous runs.
    - Text is normalised to NFC before clustering.
    - Every nonspacing abjad mark counts as a vowel except a listed set of non-vowel marks (gemination, sukun, hamza, consonant dots, accents, pause marks).
  - `tools/variorum_diff.py`:
    - Leading punctuation is compared as a separate prefix and shown in surface order.
    - A punctuation-only line's marks are compared.
    - `build_pair` refuses versions from another piece.
  - `tools/committee.py`: plain-scalar apostrophes no longer open a quote, and a doubled `''` keeps a single-quoted scalar open.
  - `tools/poem_audio.py`: witnesses count canonical versions and their member pages.
  - `tools/tei_emit.py`: no indentation inside mixed content, and leading punctuation is emitted.
  - `studio/index.html`: the Cut save snapshots method and order before the await.
  - `site/index.html`: `itemForPiece` picks the piece's own line from `x.L.piece`/`x.L.b`, and piece navigation is resynced after line focus.
  - `site/piece-nav.mjs`: typeset/photo-only versions and supplemental (`xv`) pages stay public. They are left out of notebook Next/Previous, as in the reader.
- A review round (Claude cloud worker) on head 0e6b76a. It fixed the adversarial review's findings and Codex's review of that head:
  - `itemForPiece` read a field that line items don't have.
  - Hebrew hataf and Syriac/Thaana/Samaritan vowel marks were no longer counted.
  - The leading punctuation was appended after the word.
  - The doubled apostrophe in committee YAML broke.
  - The cut save still read `CUT.method` after the await.
  - Some fixes had no behavioural test.

## Author decisions

- None.

## Plan / next steps

- **Suggestion:** supplemental `xv` pages are readable but outside notebook Next/Previous, matching `site/index.html`. If the author wants them in piece order, that is a one-line change in `buildReleasedOrder`.

## Status

Fixes complete for issue #470; awaiting the cross-vendor review of the pull request.
