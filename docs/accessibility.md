# Accessibility: reader and Studio

Checked automatically by `tests/a11y.test.mjs` (node-tests suite of `tools/ci_local.py`), offline, in
headless Chrome. The in-page checks live in `tools/a11y_audit.mjs`. JHW #252.

## What is checked

For the reader (`site/index.html` and the edition page) and the Studio (`studio/index.html`,
`notes.html`, `artifact-preview.html`), at 1280 px and 375 px wide, in light and dark appearance, with
`prefers-reduced-motion: reduce`:

- every visible control has an accessible name, and every form field a label;
- no positive `tabindex`;
- every visible image has `alt`;
- text contrast meets WCAG AA (4.5:1, or 3:1 for large text; disabled controls are exempt);
- the page does not scroll sideways;
- with reduced motion, no animation or transition longer than 0.1 s is left running;
- every Tab stop is visible and drawn differently while focused (on the control or its immediate
  wrapper); inside a same-origin frame the focused control in the frame is checked.

Reader keyboard paths: Tab reaches the menu button, Enter opens the menu with focus inside, Escape
closes it and returns focus to the button; the Help, About and Search panels; ArrowRight and ArrowLeft
turn journal pages; the Words, Study, Revisions and Hand-to-font views.

States covered: reader first screen, menu, panels, search results, journal scan view and each journal
view; Studio review and every other tab the page offers (read from the page, so new tabs are covered),
and the line editor. The Studio
runs with an in-memory storage binding (`memoryStudioBinding`) so its editable controls are present;
nothing is stored.

## Scan image alt text

Author decision (#207): alt text is uniform and machine-generated from metadata. The templates were set
in #231 and are enforced on the page source by `tools/public_audit.py`: `Page <label>` for a page scan,
`Spread, page <label>` for a spread, `Photograph, version <n>` for a composite photograph. The
accessibility test checks the rendered page: for every scan image it sees, it recomputes the expected
text from the page record in `site/data/j.json`. No transcription text is used.

## Fixes made in #252

- Reader: secondary text colour (`--ui-2`, `--ink-2`) darkened to pass 4.5:1 on every background;
  panel headings, note metadata, search counts and margin marks moved from the decorative `--ui-3`
  to `--ui-2`; the search box's focus indicator is a 2 px bar in the focus colour.
- Edition page: the muted colour (`--mute`, set in `tools/build_edition.py`) darkened to pass 4.5:1.
- Studio: `--muted`, `--faint` and `--warn` darkened in light appearance (`--muted` for the Verify
  tab's current-item tint) and `--faint` lightened in dark; the
  hidden photo inputs behind the visible "Take photo" and "Choose images" buttons left the Tab order.

Already in place and now covered by the test: reduced motion (`MOTION` flag and CSS), labelled
controls, dialog focus handling, phone-width layout, the alt-text templates from #231.

## Run it alone

    node --test tests/a11y.test.mjs

The reader's opened-menu thresholds have a separate, optional numeric suite at the exact issue #588
viewports (1280×900 and 390×844), in light and dark appearance:

    python3 tools/ci_local.py --only reader-a11y

It measures text contrast, backdrop-aware focus-ring contrast (outlines and `box-shadow` /
`:focus-within` rings), target dimensions, real keyboard Tab traversal order and wraparound, and
reduced-motion durations for each visible enabled menu element. Deterministic fixtures in the same
file must fail text contrast, focus-ring contrast, 24 px targeting, reduced motion and visual focus
order, which proves that a green reader result is not a no-op. The committed measurement receipt is
[`docs/verification/reader-a11y-2026-12-06.md`](verification/reader-a11y-2026-12-06.md).

It skips, with the reason, when no Chrome binary is found (`CHROME_BIN`, Playwright's headless shell, or
the macOS Chrome path).
