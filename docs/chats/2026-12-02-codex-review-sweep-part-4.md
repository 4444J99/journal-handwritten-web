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
- A second review round (Claude cloud worker) on head cebf9ce. It fixed the adversarial review, Codex's two findings and CodeRabbit's six on that head:
  - `tools/tei_emit.py`: a line's leading punctuation sits just before its first word, or inside the `<lem>`/`<rdg>` when that word is in an `<app>`, so each witness keeps its own marks. A repunctuate that changes only a punctuation-only line opens no word `<app>`; the change is an `<app>` on that line, and lines one witness lacks get an empty reading. Tests rebuild every mark of both witnesses and refuse an `<app>` whose readings are equal.
  - `tools/variorum_diff.py`: a piece with no words compares its punctuation-only lines (one repunctuate at 0 with empty `parent`/`child`).
  - `tools/committee.py`: a quote opens a quoted scalar only where a scalar begins (line start, after `key: `, after `- `, after `[` or `,` in a flow list), so `early-'90s` and `well, 'tis` no longer hide a comment.
  - `tools/translation_audio.py`: Quranic pause, annotation and honorific marks (U+0610-0615, 0617, 06E4, 0898-089B, 08CC-08CD, 08D4-08D7, 08DA-08E1) are not vowels.
  - `tools/hundred_goal.py`: with no `reader.st`, the stack defaults to newest on top, so the layers stay chronological.
- Codex and CodeRabbit on 8a0093b, fixed in the same round:
  - `tools/tei_emit.py`: punctuation-only lines keep their word-gap position. A child-only line between two words of one parent line is an inline `<app>` there. Inside a changed run, the child's lines go into the `<rdg>` among its words.
  - The test rejecting no-difference `<app>`s compares reading payloads without attributes.
  - `hundred_goal` refuses boolean stack indices.
- A third review round (Claude cloud worker) on head 4a0aa73. It merged main (conflicts only in the chats index and the `studio/index.html` checksum shard) and answered Codex's one finding and CodeRabbit's two on that head:
  - `tools/tei_emit.py`: words the child adds after the parent's last word now follow any child-only mark lines there, on a child-only line of their own, so parent `one` against child `one / *** / two` reads `one *** two` in the `<rdg>` witness. Four new cases in `test_mark_lines_keep_their_place_around_changed_words` fail on the old code.
  - The adversarial review of 4a0aa73 reported the same trailing-insertion defect, also as parent `one two` against child `two / * * * / three`; that case is a test too. It also flagged the Status below, which now names the open gate.
  - CodeRabbit's U+0615 and punctuation-only findings were already fixed at 4a0aa73: `SMALL HIGH TAH` is in `NON_VOWEL_MARKS`, `tests/test_translation_audio.py` checks it, and `orphan_marks` gives a repunctuate for two punctuation-only pieces.

## Author decisions

- None.

## Plan / next steps

- **Suggestion:** supplemental `xv` pages are readable but outside notebook Next/Previous, matching `site/index.html`. If the author wants them in piece order, three places change together: `buildContext` in `site/piece-nav.mjs` (its `pageOrder` skips `xv` pages), the `!ctx.pageOrder.has(...)` skip in `buildReleasedOrder`, and the reader's notebook navigation in `site/index.html` and `studio/index.html`, which also leaves `xv` pages out.

## Status

Every known finding on PR #476 is fixed at the head after c056233. The PR waits for a cross-vendor review of that head: a clean CodeRabbit review or a `claude-review-state` with no unresolved findings, since Codex's review does not count on a `codex/` branch.
