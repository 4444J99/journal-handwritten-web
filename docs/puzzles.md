# Puzzle layer: book cipher, Key Sheet and answer locks

Issues #52 and #53. The author wants a game layer: material that is locked, ciphered or hidden,
with every clue, hidden sentence and hint written by him (docs/decisions.md, 2026-11-03). This
page covers the tools. They do the mechanical work and nothing else: they never write a sentence,
a key, a clue or a hint, and no puzzle surface is added to the reader until the author supplies
his material and decides the open questions below.

Tools: `tools/book_cipher.py` (Python, the author's side) and `site/puzzle-lock.mjs` (the
reader's side, not yet loaded by any page). Contract: `docs/contracts/key-sheet-cipher.md`.

## The book

The cipher draws only on lines the reader already shows as settled readings: the lines
`tools/search_index.py` indexes. A line qualifies when it belongs to a shown piece (Series or
unsorted in `site/data/pools.json`; Reserve, Archive or an unknown pool never), its review in
`source/canonical.json` is the author's own (confirmed, or corrected with his text) and it holds no
unresolved mark. A machine reading he has not reviewed is never used, so the book grows as he
verifies pages.

    python3 tools/book_cipher.py index

Addresses are `page:line:word`, all 1-based:

| part | counts |
|---|---|
| page | place in notebook order (`diary1` is 1, the same number as its permanent id `vf-0001`) |
| line | every line of every text block on that page, in page order, as it can be counted on the scan |
| word | words of the author's reading of that line; struck-through passages are left out, inserted words count |

Words compare case-folded with punctuation removed (an apostrophe too: "you've" is "youve").

## Book cipher

Keep the sentence in a file outside the repository (the tool refuses a path inside it).

    python3 tools/book_cipher.py encode --plaintext-file ~/private/week.txt --seed week-1
    python3 tools/book_cipher.py decode --cipher-file ~/private/week.cipher

`encode` gives one coordinate per word. A word with no settled source stops the run and lists
every missing word; nothing is guessed or swapped. Where a word has several sources, `--seed`
chooses reproducibly and avoids repeating a coordinate while another is free. `decode` reads a
cipher back, to check it before use.

## Key Sheet

A key sheet maps each symbol of the author's alphabet to one word position (shape in the
contract). The sheet, its alphabet and its order are his.

    python3 tools/book_cipher.py keysheet-check  --key ~/private/key.json
    python3 tools/book_cipher.py keysheet-encode --key ~/private/key.json --plaintext-file ~/private/week.txt

`keysheet-check` enforces the contract: every entry on a settled, shown, unvetoed line; the page
and word inside it; every symbol covered; a symbol with several entries only with a recorded
`disambiguation` rule; and no `plaintext`, `solution`, `answer`, `clue`, `hint` or `message`
field anywhere. `keysheet-encode` turns a sentence into the sequence of entries with each line's
box on the scan (fractions of the page), which is where the glyphs are cropped from; it stops on
any letter the sheet lacks.

## Answer locks

The answer is the key, so nothing readable sits in a page's source.

    python3 tools/book_cipher.py lock   --answer-file ~/private/answer.txt --in ~/private/extra.html --out lock.json
    python3 tools/book_cipher.py unlock --answer-file ~/private/answer.txt --lock lock.json

The extra is sealed with AES-256-GCM under a key from PBKDF2-HMAC-SHA256 (310,000 iterations,
random salt) over the normalised answer: Unicode NFKC, lower case, apostrophes dropped, every other
run of non-letters and non-digits one space. `site/puzzle-lock.mjs` (`unlock`, `unlockText`,
`normalizeAnswer`) opens the same envelope in the browser with WebCrypto and returns `null` for a
wrong answer. `tests/test_puzzle_lock.mjs` opens an envelope the Python tool sealed and checks the
two normalisations agree.

A short answer can be guessed offline however many iterations are used; the lock suits extras,
not secrets.

## Veto list

`--veto FILE` takes a private JSON list of line ids (or `{"lines": [...]}`) the author rules out.
A vetoed line is never a source for any command. The list stays outside the repository.

## Waiting on the author

- One test sentence, and the page to crop its glyphs from (#53).
- The veto list of private strike-throughs, before any revisions dig (#53).
- Whether locks ever open without the answer, and after how long; hint style and timing; solver
  credit (#52, #53). The tools have no timer, hint or credit surface until he decides.
- Whether a puzzle surface goes into the reader, and where (interface text hidden until tapped).
- Whether "puzzle" joins the Release tab's prep checklist (a suggestion in #53, not decided).
