# The Studio's Waiting tab

Issue #396. The Studio has a **Waiting** tab: everything the chat-record ledgers say waits on the
author, on one screen. Each item shows what was asked (when the ledger names it), exactly what is
needed in the ledger's own words, and one or more controls that go to where the author does it.

The tab is read-only. Nothing on it can mark an item done, and nothing is marked done for the
author. An item leaves the list only when a newer ledger (or `docs/asks.md`) stops listing it as
waiting, or `docs/decisions.md` marks it settled, and the file is rebuilt.

## Where the items come from

- **Ledger comments** on issues labelled `worked`. A ledger is a comment whose first line says
  "Ledger". For each issue, the newest full ledger counts, plus any "Ledger addendum" posted after
  it. Older ledgers on the same issue are replaced, and other comments are not read.
- **`docs/asks.md`**, when it exists. Rows and list items under a heading about waiting ("Waits on
  the author", "Needs the author's own hand"), and any row that carries one of the markers below,
  are added. An ask a ledger already lists for the same issue is not repeated. An item that names no
  issue links to `docs/asks.md` instead.

- **`docs/decisions.md`, "Left open"** (issue #422): the numbered list of what the author stated as
  undecided. Each open item is listed once, with its number, its text as written there and the
  issues it cites. An item whose text after its topic begins with "settled" is not listed; if it
  goes on with "Still open:", only that remainder is listed, as "topic: remainder" (today item 3 is
  left out and item 5 is listed as its open part, the form of each page).
  - **Merged with a ledger entry.** A ledger or `docs/asks.md` entry cites an open item when it says
    `Left open N` (also `"Left open" N`, `Left open #N`, `"Left open", item N`) or `open item N` /
    `decisions.md item N`. A bare "open decision N" is not a citation: ledgers use it for their own
    record's numbering. The open item is merged into the first entry that cites it (issue order,
    then the record's order): the entry keeps its ledger wording, shows "Left open N: …" under it,
    and gains the open item's controls it did not already have. Later entries citing the same item
    are left as they are. The full rule is in the docstring of `tools/author_waiting.py`.
  - **Its own entry** otherwise, asked as "Left open N", grouped under the first issue it cites (or
    "Not tied to one record" when it cites none), with its source link pointing at
    `docs/decisions.md`.
  - **Where he does it**: the option sheet for its topic first (Reel and Audio:
    `tools/media_options.py`; Card: `tools/palette_options.py`; Sharpness:
    `tools/sharpness_options.py`), or a sheet the item names, then any Studio place its words point
    to (GRUW: Release → Copyright; the flagged pages: Decisions), then every issue it cites. An item
    that cites no issue links `docs/decisions.md`.

- **Asks a later decision settled** (issue #450). An old ledger still lists what waited on the
  author when it was written. `docs/asks/settled.json` names such an ask exactly (its issue and its
  wording as the ledger gives it) and the "Left open" item of `docs/decisions.md` that settles it.
  The wording is taken out of the waiting item that holds it, with its list number and separator
  (today the #207 entry no longer asks for the cover slide, Left open 3, or the five tags, Left
  open 5). The item keeps its id and records `settled` and the ledger's own text in
  `needed_ledger`; an item that is nothing but the ask leaves the list and is kept in
  `settled_items`. A map entry for an issue the list holds that matches no item's wording, or that
  names an item `docs/decisions.md` does not mark settled, fails `build` and `--check`. The same
  map makes `docs/asks.md` (`tools/asks.py`) show the ask as superseded. To add one: append an
  entry, then run `python3 tools/asks.py build`, `python3 tools/author_waiting.py build` and
  `python3 tools/check.py --write`. `python3 tools/settled_asks.py` lists the entries and whether
  each holds.

- **Decided asks with a tool** (issue #454). A decision in `docs/decisions.md` outside "Left open"
  that leaves something for the author's hand, with the command that checks his text
  (`DECIDED_ASKS` in `tools/author_waiting.py`). Today one: "Profile Name, Bio and Links", from the
  2026-12-01 decision "Profile name, bio and links he writes himself (#253)", with Copy command for
  `python3 tools/profile_check.py`, Open profile.md and Open #253. Its source link reads
  "docs/decisions.md, 2026-12-01". It is listed while `docs/decisions.md` holds those words, and is
  re-baked by `build` like the Left open items.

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
| Open `<sheet>` (Left open item) | an open item of `docs/decisions.md` whose topic, or text when it has no topic, matches `OPTION_SHEETS` in `tools/author_waiting.py`: Reel/Audio → `tools/media_options.py`, Card → `tools/palette_options.py`, Sharpness → `tools/sharpness_options.py`, Left open 23 (a photo witness as a second slide) → `tools/witness_slide_options.py` (`docs/witness-slide-options.md`) | the file on GitHub |
| Copy command | a `python3 …` / `node …` command | copies it; the command is also shown in full under the item |
| Open #N | always | the issue that holds the ledger |

Each item also links to the ledger comment, `docs/asks.md` or `docs/decisions.md` it came from (a ledger link with its date).

The filter row shows all items, those with a Studio control, those with an options sheet, those
with a command, or those that can only be done elsewhere (accounts, devices, other services).

## Refreshing the list

`studio/data/waiting.json` is baked from the ledgers and committed. To refresh it after new
ledgers are posted:

```
python3 tools/author_waiting.py refresh        # reads the ledgers with gh, writes studio/data/waiting.json
python3 tools/check.py --write                 # the file is under studio/, so its checksum shard changes
```

After an edit to `docs/decisions.md` (a new chat record changes "Left open"), bake it in without
the network:

```
python3 tools/author_waiting.py build          # keeps the committed ledger entries, re-applies docs/decisions.md
python3 tools/check.py --write
```

`build --check` (no `--ledgers`) exits 1 when the committed file is stale with respect to
`docs/decisions.md` or `docs/asks/settled.json`. `tests/test_author_waiting.py` runs it on the committed file, so the gate
(`python3 tools/ci_local.py`, suite `py-tests`) fails on an edit to the digest that was not baked
in. This works because merging is reversible: removing the `decisions` entries, every `left_open`
field and every control marked `"from": "left_open"`, then putting back each `needed_ledger` and
each of `settled_items`, gives back exactly what the ledgers and `docs/asks.md` alone make.

`refresh --save-raw FILE` also keeps the snapshot of ledger comments it read. Keep that file
outside the repository. `build --ledgers FILE` rebuilds from a saved snapshot without the network,
and `build --ledgers FILE --check` exits 1 when the committed file differs from what the snapshot
gives. The output is deterministic: the same ledgers, `docs/asks.md` and `docs/decisions.md` give
the same bytes.

## Files

- `tools/author_waiting.py`: reads the ledgers, `docs/asks.md`, `docs/asks/settled.json` and
  `docs/decisions.md` and writes `studio/data/waiting.json`.
- `tools/settled_asks.py`: the settled map, shared with `tools/asks.py`. Tests:
  `tests/test_settled_asks.py`.
- `studio/waiting-list.mjs`: validation, grouping, filters and control labels (pure).
- `studio/index.html`: the Waiting tab; Decisions cards carry `data-card` so a control can find them.
- Tests: `tests/test_author_waiting.py` (parser, places, asks.md, determinism, and the Left open
  source with a fixture digest: settled items left out, a partly settled item kept to its open
  part, merging with a ledger entry, `--check` failing on a stale file; fixtures in
  `tests/fixtures/waiting/`), `tests/test_waiting_list.mjs` (the module and the committed file),
  `tests/test_waiting_browser.mjs` (the tab in Chromium: each control lands in the right place,
  and the tab writes nothing).
