# Sigla and lanes: the corpus's letter systems

Issue #455. Two systems of letters name parts of the corpus, and both use `C`. They are not in
conflict; they answer different questions. This page sets them side by side, with the decision
each letter comes from and where it appears in the data and the tools. The letters are taken only
from the author's statements as recorded in [`docs/decisions.md`](decisions.md).

| System | Answers | Letters | Decided |
|---|---|---|---|
| **Lanes** | Which body of material a piece's witnesses come from | `C`, `N`, `P` (more possible) | 2026-11-25 |
| **Genesis sigla** | Whether a piece is an original notebook poem or a later one written to complete the set | `C`, `S` (`A`, `I` retired) | 2026-11-28 |

Where a document uses one of these letters, it should say which system it means ("lane `C`",
"genesis siglum `C`").

## Lanes (2026-11-25)

The decision, as `docs/decisions.md` records it: "The corpus is multi-lane and unbounded: `C` the
notebook, `N` standalone original-era Notes, `P` unmatched photo witnesses, more possible"
(rec:2026-11-25-public-multilane-readme, [`docs/chats/2026-11-25-public-multilane-readme.md`](chats/2026-11-25-public-multilane-readme.md)).

| Letter | Names | Where it appears |
|---|---|---|
| `C` | the handwritten notebook: the scanned journal pages `diary1` … `diary63a` | `README.md`, "Corpus lanes and the Grand Chronology"; the pages themselves are `source/canonical.json` `pages` and `order.pages`, and `site/data/j.json` |
| `N` | standalone original-era Apple Notes drafts | `README.md` (lanes list). Related but not a lane letter: the witness register `source/witnesses.json` records a note as `kind` `note` (`tools/witnesses.py`, [`docs/witnesses.md`](witnesses.md); no entries yet) |
| `P` | photographic witnesses with no matched handwritten page | `README.md` (lanes list). Related but not a lane letter: a witness of `kind` `photo` in `source/witnesses.json` (no entries yet) |

No code constant holds the lane letters today: no tool reads or writes a lane letter, and the
Grand Chronology files the README describes (the chronology and the witness links under
`source/`, written by `tools/build_chronology.py` and `tools/match_witnesses.py`) have not been
generated in this repository. The lanes are named in the README and in the decision only.

## Genesis sigla (2026-11-28)

The decision, as `docs/decisions.md` records it: "Genesis sigla are standardized across all
components to `C` (Codex) and `S` (Supplementum), retiring the earlier `A` and `I` (#198, #200)"
([`docs/chats/2026-11-28-variorum-architecture-review.md`](chats/2026-11-28-variorum-architecture-review.md),
[`docs/chats/2026-11-28-variorum-coordinate-system.md`](chats/2026-11-28-variorum-coordinate-system.md)).

| Letter | Names | Where it appears |
|---|---|---|
| `C` | Codex: the original notebook poems | the piece prefix `JHW.<slot>-C<nn>.r<n>:` of a variorum coordinate ([`docs/integration/variorum-coordinates.md`](integration/variorum-coordinates.md)); `tools/validate_coord.py` `PIECE_RE` and the `genesis_class` check; `site/reader-coords.js` `PIECE_RE`; `tools/variorum_ast.py` `--genesis` (default `C`) and the AST field `genesis_class`; `tools/tei_emit.py` `GENESIS_NAMES` (the TEI `subtype` "Codex") |
| `S` | Supplementum: poems written later to complete the set | the same places: `JHW.<slot>-S<nn>.r<n>:`, `PIECE_RE`, `genesis_class`, `--genesis S`, `GENESIS_NAMES` ("Supplementum") |
| `A`, `I` | retired; never used in a coordinate, a caption or a hashtag | nowhere: `tools/validate_coord.py` rejects them |

## The open question (Left open 12)

`docs/decisions.md`, "Left open", item 12, in its own words: "Whether the original-era Notes take a
third siglum `N` or sit inside `C` and `S` with a source-medium tag, and whether they count in the
100 slots (#199)."

This page does not answer it. Lane `N` exists (2026-11-25); whether `N` is also a genesis siglum
is the author's to decide. When he answers, record it in `docs/decisions.md` and
[`docs/plan.md`](plan.md), then here.

## Other capital letters that are not sigla

The coordinate grammar ([`docs/integration/variorum-coordinates.md`](integration/variorum-coordinates.md))
uses capital letters for levels inside a piece: `P` stanza, `S` sentence, `L` line, `W` word, and
`.C` a character of a word (`P01.S01.L01.W01.C01`). These are positions, always followed by two
digits; they are neither lanes nor genesis sigla, although `P`, `S` and `C` look the same.

## The test

`tests/test_sigla_doc.py` collects the genesis sigla from the validators' and builders' constants
(`tools/validate_coord.py`, `site/reader-coords.js`, `tools/variorum_ast.py`, `tools/tei_emit.py`)
and the lane letters from the README's lanes list and the 2026-11-25 decision, and fails when one
is not on this page, or when this page cites a path that does not exist.
