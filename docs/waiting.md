# The Studio's Waiting tab

Issue #396. The Studio has a **Waiting** tab: everything the chat-record ledgers say waits on the
author, on one screen. Each item shows what was asked (when the ledger names it), exactly what is
needed in the ledger's own words, and one or more controls that go to where the author does it.

The tab is read-only. Nothing on it can mark an item done, and nothing is marked done for the
author. An item leaves the list only when a newer ledger (or `docs/asks.md`) stops listing it as
waiting, and the file is rebuilt.

## Where the items come from

- **Ledger comments** on issues labelled `worked`. A ledger is a comment whose first line says
  "Ledger". For each issue, the newest full ledger counts, plus any "Ledger addendum" posted after
  it. Older ledgers on the same issue are replaced, and other comments are not read.
- **`docs/asks.md`**, when it exists. Rows and list items under a heading about waiting ("Waits on
  the author", "Needs the author's own hand"), and any row that carries one of the markers below,
  are added. An ask a ledger already lists for the same issue is not repeated. An item that names no
  issue links to `docs/asks.md` instead.

A row, bullet or sentence is waiting when its state says so: "needs the author", "needs the
author's own hand", "waiting for/on the author", "waits on the author", "the author's call". A
**Needs the author's own hand** heading makes each list item under it a waiting item (nested
lines are joined into it). "Nothing new", "nothing in this record" and the like are not items.
"Nothing for a tool to decide" is: it means only the author can do it.

## Where each control goes

Controls are listed most direct first. The last one is always the record itself.

| Control | When the item mentions | Goes to |
|---|---|---|
| Verify next lines (N left) | the Verify tab, confirming each line, a transcription check | the Verify tab, with the next piece that still has lines to verify open; N is the live count |
| Open this decision | a Decisions card (`nothing-shines-final`, Release numbering, Release cadence, the participation count, the two pairing cards) or its section (lines that may echo other sources, flagged-page visibility) | the Decisions tab, scrolled to that card, which is outlined |
| Open Decisions | the Decisions tab | the Decisions tab |
| Open Release → Copyright / Calendar / Sort / Tracker | the Release tab, GRUW, a batch, `make_deposit`, a first-post date, sorting pieces, Mark posted | the Release tab, on that section |
| Open `<sheet>` | a repository file that exists (an options sheet such as `docs/audio/author-decisions.md`, a runbook, a printable sheet), or a D-code (D01…) when the same ledger names its decision sheet | the file on GitHub |
| Copy command | a `python3 …` / `node …` command | copies it; the command is also shown in full under the item |
| Open #N | always | the issue that holds the ledger |

Each item also links to the ledger comment (or `docs/asks.md`) it came from, with its date.

The filter row shows all items, those with a Studio control, those with an options sheet, those
with a command, or those that can only be done elsewhere (accounts, devices, other services).

## Refreshing the list

`studio/data/waiting.json` is baked from the ledgers and committed. To refresh it after new
ledgers are posted:

```
python3 tools/author_waiting.py refresh        # reads the ledgers with gh, writes studio/data/waiting.json
python3 tools/check.py --write                 # the file is under studio/, so its checksum shard changes
```

`refresh --save-raw FILE` also keeps the snapshot of ledger comments it read. Keep that file
outside the repository. `build --ledgers FILE` rebuilds from a saved snapshot without the network,
and `build --ledgers FILE --check` exits 1 when the committed file differs from what the snapshot
gives. The output is deterministic: the same ledgers and `docs/asks.md` give the same bytes.

## Files

- `tools/author_waiting.py`: reads the ledgers and `docs/asks.md` and writes `studio/data/waiting.json`.
- `studio/waiting-list.mjs`: validation, grouping, filters and control labels (pure).
- `studio/index.html`: the Waiting tab; Decisions cards carry `data-card` so a control can find them.
- Tests: `tests/test_author_waiting.py` (parser, places, asks.md, determinism, with fixtures in
  `tests/fixtures/waiting/`), `tests/test_waiting_list.mjs` (the module and the committed file),
  `tests/test_waiting_browser.mjs` (the tab in Chromium: each control lands in the right place,
  and the tab writes nothing).
