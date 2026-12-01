# Reader facsimile view

Technical document (issue #251). It contains no editorial content.

For every notebook page that has a facsimile package, the reader lets a visitor move between
three panels in one dialog: the **scan**, the typeset **reading** where an edition exists, and the
catalogue **card**. The card is rendered as text (one definition list per domain), never as an
image only, so it can be found with the browser's find, selected, copied and read by a screen reader.

## Where it is

Menu → Pages → **Facsimile** (the button is shown only on the journal side, for a page in the
index). Like every other control it is hidden until the menu is opened.

| Panel | Content | Source |
|---|---|---|
| scan | the page scan, no larger than its pixel size, with the uniform machine alt text | `site/img/i/<page>.jpg` |
| reading | the edition text of each piece on the page that has one (stanzas, lines, struck and inserted words, nothing else), and an `edition` link to the full page | `site/edition/<piece>.html`, fetched when the panel is first opened |
| card | the card's `key  value` rows, domain by domain, exactly as `tools/facsimile_post.py` `build_card` produces them for the caption | `site/data/cards.json` |

A page without an edition has two panels (scan, card). Panel labels are plain functional words.

## Data: `site/data/cards.json`

Written by `tools/build_edition.py --write` alongside the edition pages, from data the build
already has; `--check` fails when it differs from a fresh build. One entry per page, in notebook order:

```
{"_doc": ..., "generator": "build-edition/1", "pages": {
"diary1": {"id": "vf-0001", "scan": {"src": "img/i/diary1.jpg", "width": 851, "height": 1200},
           "alt": "scan of a handwritten notebook page, vf-0001",
           "editions": [{"piece": "p001", "href": "edition/p001.html"}],
           "card": [{"domain": "object", "rows": [["domain", "object"], ["id", "vf-0001"], ...]}, ...]},
...}}
```

**Which pages.** A page is listed when it passes the lighter gate's record checks that need no
Studio export (`tools/facsimile_gate.py`): `check_exposure` (its own crop, not a whole spread, a
scan file no other page shares, no piece on it withheld by the reader's pools in
`site/data/pools.json`) and `check_people` with no author decisions, so a visibility-flagged page
stays held until the author rules on it. On 2026-12-01 that is 89 of 123 pages. The Studio pool
check and the metadata and caption checks run when a package is built (`docs/facsimile.md`).

**Card values.** `entered` and `rev.date` are the page's date in `release/facsimile/posted.json`,
or `null` while the page is unposted, as on the edition page. The domains and rows are whatever
`facsimile_post.DOMAINS` and `build_card` give the displayed card (on 2026-12-01: object, time, scan,
text, prosody, planets, state); the reader adds and drops none.

## Public build

`tools/build_public.py` copies `reader-facsimile.mjs` and writes `data/cards.json` holding only the
released pages, with `editions` emptied (edition pages are not copied by that build). With an empty
release list nothing is written. `tools/prepare_release_packet.py` expects `data/cards.json` only
when the build reports cards written.

## Keyboard, phone, accessibility

- The dialog is a modal `<dialog>` labelled by the page's permanent id; the panels are an ARIA
  tablist with a roving tab stop. ← → (and ↑ ↓) move between panels and wrap; Home and End go to
  the first and last. Escape or `close` closes it, and focus returns to the menu button.
- While it is open the reader's own keys (page turns, search) do not act behind it.
- It fills the viewport on every width; on a phone the card's key and value stack, nothing scrolls
  sideways, and every button is at least 44 px. Safe-area insets are respected.
- Light and dark follow the reader's own colour tokens; the card keeps its black ground.

## Zoom

The scan opens fitted: the whole page in view, never larger than true size. True size is one scan
pixel per CSS pixel, the scan's `width` in `site/data/cards.json`. From there (JHW #315):

- a two-finger pinch zooms about the fingers, between the fitted page and true size;
- one finger pans the enlarged scan;
- a double tap goes to true size at the tapped point, and a double tap at true size returns to the
  fitted page;
- ctrl + wheel (a trackpad pinch) zooms about the pointer; a plain wheel scrolls.

All touches on the scan are handled by the module (`touch-action: none` on the scan panel), so the
page itself never zooms. The fitted size is recomputed when the panel is shown, when the image
loads and when the panel changes size (a phone turned on its side), keeping the zoom within the
new limits. `zoomLimits`, `clampZoom`, `fitSize` and `doubleTapZoom` are the pure parts; the
controller's `state().zoom` is `{scale, max, fitted}`.

## Code and tests

- `site/reader-facsimile.mjs`: `readIndex`/`validEntry` (a malformed entry is dropped, never
  repaired; only `img/i/` and `edition/` paths are accepted), `panelsFor`, `cardText`, `renderCard`,
  `importReading` (keeps only stanza and line divs, `del`, `ins` and text), `zoomLimits`,
  `clampZoom`, `fitSize`, `doubleTapZoom`, `openFacsimile`.
- `site/index.html`: `loadFacs`, `syncFacsButton` (called from `syncControls`), `openFacs`,
  `closeFacs` (also on every address change); test hooks `__jc.openFacsimile`, `__jc.facsimile`,
  `__jc.facsReady`, `__jc.facsPages`.
- Tests, all run by `tools/ci_local.py`: `tests/test_reader_facsimile.py` (py-tests: the committed
  index is a fresh build, page selection, card rows equal `build_card`, edition card equals the
  index, public build filtering), `tests/test_reader_facsimile.mjs` and
  `tests/reader-facsimile.test.mjs` (node-tests: module checks; the live page in headless Chrome at
  1280 and 390 px wide), and `tests/phone/reader-phone.test.mjs` (phone-viewports: pinch and
  double-tap zoom at six phone viewports; see [reader-phone.md](reader-phone.md)).

When reviews, readings, pools, posted dates or scans change, run
`python3 tools/build_edition.py --write` and then `python3 tools/check.py --write`.
