# Copyright deposit copies (GRUW batch)

Issue #15 (2026-10-25: the author accepted copyright prep among six suggestions, including a deposit
generator that "refuses unverified pieces"). Script: `release/copyright/make_deposit.py`, the command
the Studio's Copyright tab prints for a draft batch. Tests: `tests/test_make_deposit.py`.

Whether to file a group registration of unpublished works at all is **left open** by the author
(`docs/decisions.md`, Copyright). This script only prepares files: it files nothing, opens no network
connection and writes nothing to the Studio. The rules in `docs/plan.md` ("Copyright prep") are
informational, not legal advice.

```
python3 release/copyright/make_deposit.py p001 p003 p004            # -> release/copyright/out/p001-p003-p004/
python3 release/copyright/make_deposit.py p001 --out ~/gruw-batch-1
python3 release/copyright/make_deposit.py p001 p002 --allow-unverified
```

## What it writes

| File | What |
|---|---|
| `<piece>.pdf` | Letter. The piece's text, then the scan of each notebook page its top version is on (`site/img/p/<page>.jpg`, embedded byte for byte) |
| `manifest.json` | per piece: version, pages, line and stanza counts, SHA-256 of every scan and PDF, `text` true/false with the reason, facsimile posting date of each page (from `release/facsimile/posted.json`) |
| `README.txt` | the files, the batch list and the checks to make before filing |

## The text rule

A piece's text is deposited only when every line of its top version carries an author review that
still matches the line (`confirmed`, or `corrected` with his text) and holds no illegible mark, guess
or quotation placeholder: the typeset Edition's rule, taken from `tools/build_edition.py`. A piece
with an Edition page can be deposited; one without is refused, with the first reason, and nothing at
all is written. `--allow-unverified` gives such a piece a scan-only PDF instead. Machine transcription
is never deposited.

One manuscript line is one line (long lines wrap with a two-space indent), one block one stanza; struck
words are ruled through and inserted words underlined, as the Edition shows them. Nothing is added: no
title, heading or page number. The font is DejaVu Sans Mono (`tools/fonts`), embedded with a
Unicode map so the text can be searched and copied. A character it cannot set refuses the piece.

## Checks

- 1 to 10 distinct piece ids from `site/data/j.json`; otherwise exit 64.
- Output holds poem text: only outside the repository or under the git-ignored `release/copyright/out/`;
  an existing non-empty directory is refused.
- Deterministic: the same inputs give the same bytes. Only ids, counts and reasons are printed.
- GRUW asks that each file be named for the work's title as entered in the application. Files are
  named by piece id: rename them, or enter the piece id as the title. Titles are the author's.
