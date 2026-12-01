# Thesis committee

The author named eleven poets as the inspiration for his verse (#203, 2026-11-28): Robert Frost, Emily Dickinson,
Wallace Stevens, T.S. Eliot, Philip Larkin, Shakespeare, Dante, Canterbury (Chaucer), E.E. Cummings, Walt Whitman
and James Joyce. In his words they are "my touchstones, my spirit guides, sort of like my thesis committee", "my
peers that are the people I'm working towards". They help him shape the work. They are kept apart from the critics,
who make the discourse around it. He asked for individual deep research on each poet's prosody and body of work,
then for one universal prompt, then for one prompt per author. He said yes "to everything you're suggesting" in
the turn before.

This folder makes that research runnable. It contains no research results yet.

| path | what it is |
|---|---|
| `seats.json` | the eleven seats in the order he named them: slug, `operator_id`, the Quick-Fill presets (language and era, focal works, contrasting peer) and the suggested research wave |
| `prompts/universal.md` | the universal research prompt, verbatim from #203 Turn 3 |
| `prompts/<slug>.md` | the eleven per-author prompts, verbatim from #203 Turn 4 |
| `dossiers/<slug>.md` | a dossier: the saved output of running a prompt (none yet) |
| `profiles/<slug>.json` | the dossier's Section 7 stub as `operator-profile.v1` (`schemas/operator-profile.v1.schema.json`) |

`tools/committee.py extract` files the prompts and seats from the issue text, so they are exactly what the chat
produced. Re-run it with the issue body and its first comment saved to files.

## Running a dossier

1. Choose the seat. Which poet opens as Dossier #1 is the author's choice. The chat offered Frost, Dante or
   Dickinson, and he did not answer (#203 Turn 2). The `suggested_wave` order in `seats.json` (1: Chaucer, Dante,
   Shakespeare, Frost; 2: Dickinson, Larkin; 3: Whitman, Cummings, Stevens; 4: Eliot, Joyce) is the assistant's
   suggestion.
2. Paste `prompts/<slug>.md` into a deep-research session. `python3 tools/committee.py fill <slug>` prints the
   universal prompt with that seat's presets filled in, if the universal form is preferred.
3. Save the whole output, unedited, as `dossiers/<slug>.md`. It must keep the seven numbered section headings
   and exactly one fenced `yaml` block, the Section 7 stub.
4. `python3 tools/committee.py profile <slug>` validates the stub and writes `profiles/<slug>.json`.
   `python3 tools/check.py` then keeps the dossier, the stub and the profile in step. It also refuses an
   unfilled placeholder (`...`), any `role` other than `craft_peer`, an unknown variorum level, or a seat that
   is not one of the eleven.

`python3 tools/committee.py status` lists each seat, its contrasting peer, its wave and whether a dossier exists.

## Roles

- Committee member (`role: "craft_peer"`): works inside the studio. It shapes meter, lineation, cuts, stanza
  architecture and revision from `r0` to `r1`. This schema admits no other role.
- Critic: works outside the studio, after a version exists, and produces discourse (`docs/discourse.md`). Critics
  never use `operator-profile.v1`.

## Revision passes he accepted (#203 Turn 1)

The chat proposed four revision passes for revisiting a notebook page before fixing `r1`, and he answered yes to
everything suggested. Quoted as proposed:

- **The Frost Pass:** Read purely for sentence-across-line tension—mark every point where syntax and line break align too predictably.
- **The Larkin Pass:** Strike any adjective or philosophical flourish that sounds performed rather than earned.
- **The Dickinson / Cummings Pass:** Audit punctuation (`.p`) and white space as timed percussion rather than standard grammar.
- **The Chaucer / Shakespeare Pass:** Read aloud for dramatic voice shifts—does the speaker actually sound like a distinct consciousness in a room, or an abstract "poet voice"?

The same turn also suggested formal anchors for the `S` (Supplementum) poems and a LingFrame benchmark built from
public-domain texts by the eleven. Which form goes to which `S` slot is his choice. The benchmark belongs to the
LingFrame repository, not this one.

## Waiting on the author

- Which seat opens as Dossier #1.
- Running the dossiers (a deep-research session per seat). The prompts are ready.
- Any assignment of committee forms to `S` slots.
