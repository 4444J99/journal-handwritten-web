"""Catalogue-card uniformity, measured on the rendered pixels (journal-handwritten-web #292).

The author asked that the card be uniform across every piece (#207): equal margins, the same fields
in the same order grouped into the same domains, the original tight spacing, roughly square and
centred, syllables one numbered row. These tests render the card panel and the card slide for a
wide sample and measure them: every piece in the notebook, the shortest and longest cards, the cards
with the most missing fields, and synthetic cards of long, very long, unbreakable and bracketed
values. Any deviation fails.

What is measured, per card panel:
  size        width is the one grid width; height is PAD + the line pitch + one line box + PAD
  margins     no ink in the PAD band on any side; the grid's top and bottom margins are both PAD
  lines       every line slot (PAD + i * STEP, one line box high) carries ink, nothing between slots
  fields      the row-number and key columns of each line equal the expected number and key drawn
              alone, so the fields appear in CARD_FIELDS order, numbered 1..n, each exactly once,
              and a wrapped value continues on lines with no number and no key
  values      the value column's ink stays inside the column (from VAL_COL to the right margin)
per card slide:
  bounding box  the panel is found by its colour; same width on every slide, inside the MARGIN of
                the square, centred left/right and top/bottom, never taller than the square's inner box
"""
import re
import sys
import textwrap
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402

DATE = "2026-12-01"
SLACK = 1   # one pixel of antialiasing a glyph may spill past its cell


def ink_mask(img: Image.Image) -> np.ndarray:
    return (np.asarray(img.convert("RGB")) != np.array(fp.PANEL_BG, dtype=np.uint8)).any(axis=2)


def expected_lines(rows):
    """(number, key, value) per drawn line, the way the card is meant to read."""
    out = []
    for n, (k, v) in enumerate(rows):
        for i, w in enumerate(fp.wrap_value(v)):
            out.append(("%2d" % (n + 1) if i == 0 else "", k if i == 0 else "", w))
    return out


def strip(text: str, x: float, width: int, colour) -> np.ndarray:
    """One line box with `text` drawn alone at x, as the panel draws it."""
    im = Image.new("RGB", (width, fp.line_height()), fp.PANEL_BG)
    if text:
        ImageDraw.Draw(im).text((x, 0), text, font=fp._font(), fill=colour)
    return np.asarray(im)


def measure_panel(test: unittest.TestCase, rows, label: str) -> dict:
    """Render one card panel and hold every measurement to the grid. Returns the measurements."""
    panel = fp.card_panel(rows)
    a = np.asarray(panel)
    ink = ink_mask(panel)
    font = fp._font()
    ch = font.getlength("0")
    lh = fp.line_height(font)
    lines = expected_lines(rows)
    n = len(lines)
    w, h = panel.size

    # size
    test.assertEqual(w, fp.panel_width(font), label)
    test.assertEqual(h, 2 * fp.PAD + fp.STEP * (n - 1) + lh, label)
    grid_top = fp.PAD
    grid_bottom = h - (fp.PAD + fp.STEP * (n - 1) + lh)
    test.assertEqual((grid_top, grid_bottom), (fp.PAD, fp.PAD), f"{label}: top and bottom margins differ")

    # margins: nothing drawn in the PAD band on any side
    ys, xs = np.nonzero(ink)
    m = {"top": int(ys.min()), "bottom": int(h - 1 - ys.max()), "left": int(xs.min()), "right": int(w - 1 - xs.max())}
    for side, gap in m.items():
        test.assertGreaterEqual(gap, fp.PAD - SLACK, f"{label}: ink in the {side} margin ({gap} px)")

    # lines: every slot carries ink, nothing between slots
    slots = np.zeros(h, dtype=bool)
    for i in range(n):
        y = fp.PAD + i * fp.STEP
        slots[y:y + lh] = True
        test.assertTrue(ink[y:y + lh].any(), f"{label}: line {i + 1} is empty")
    test.assertFalse(ink[~slots].any(), f"{label}: ink outside the line slots")

    # fields: row number and key column of every line, compared with the same text drawn alone
    key_x, val_x = fp.PAD + fp.KEY_COL * ch, fp.PAD + fp.VAL_COL * ch
    num_w, key_w = int(key_x), int(val_x)
    for i, (no, k, val) in enumerate(lines):
        y = fp.PAD + i * fp.STEP
        got = a[y:y + lh]
        test.assertTrue(np.array_equal(got[:, :num_w], strip(no, fp.PAD, num_w, fp.NUM_INK)),
                        f"{label}: line {i + 1} row number is not {no.strip() or 'blank'}")
        test.assertTrue(np.array_equal(got[:, num_w:key_w], strip(k, key_x, key_w, fp.INK)[:, num_w:]),
                        f"{label}: line {i + 1} key is not {k or 'blank'}")
        # values: inside the value column
        vxs = np.nonzero(ink[y:y + lh, key_w:].any(axis=0))[0]
        if len(vxs):
            test.assertGreaterEqual(key_w + vxs.min(), int(val_x) - SLACK, f"{label}: line {i + 1} value left of its column")
            test.assertLessEqual(key_w + vxs.max(), w - fp.PAD + SLACK, f"{label}: line {i + 1} value past the column")
    test.assertEqual([k for no, k, _ in lines if no], [k for k, _ in rows], label)
    return {"lines": n, "height": h, **m}


def panel_box(slide: Image.Image) -> tuple[int, int, int, int]:
    """The card panel's bounding box on a slide, found by the panel colour: whole rows and columns of it
    (the text never fills a row, the panel's PAD bands do)."""
    bg = (np.asarray(slide) == np.array(fp.PANEL_BG, dtype=np.uint8)).all(axis=2)
    rows = np.nonzero(bg.sum(axis=1) >= fp.panel_width() - 1)[0]
    cols = np.nonzero(bg.sum(axis=0) >= 2 * fp.PAD)[0]
    return int(cols.min()), int(rows.min()), int(cols.max()) + 1, int(rows.max()) + 1


def measure_slide(test: unittest.TestCase, rows, n: int, label: str) -> tuple[int, int, int, int]:
    slide = fp.card_slide(rows, n)
    test.assertEqual(slide.size, (fp.W, fp.H), label)
    x0, y0, x1, y1 = panel_box(slide)
    panel = fp.card_panel(rows)
    test.assertEqual((x1 - x0, y1 - y0), panel.size, f"{label}: panel box on the slide")
    left, right, top, bottom = x0, fp.W - x1, y0, fp.H - y1
    test.assertLessEqual(abs(left - right), 1, f"{label}: not centred left/right ({left}, {right})")
    test.assertLessEqual(abs(top - bottom), 1, f"{label}: not centred top/bottom ({top}, {bottom})")
    for side, gap in (("left", left), ("right", right), ("top", top), ("bottom", bottom)):
        test.assertGreaterEqual(gap, fp.MARGIN, f"{label}: panel inside the slide's {side} margin")
    # roughly square: never taller than the square's inner box (900 px) is wide
    test.assertLessEqual(y1 - y0, fp.H - 2 * fp.MARGIN, f"{label}: taller than the square's inner box")
    test.assertTrue(np.array_equal(np.asarray(slide)[y0:y1, x0:x1], np.asarray(panel)), f"{label}: panel altered")
    return x0, y0, x1, y1


def max_lines() -> int:
    """The most lines a card panel holds inside the square's MARGIN."""
    return (fp.H - 2 * fp.MARGIN - 2 * fp.PAD - fp.line_height()) // fp.STEP + 1


def synthetic_cards() -> dict:
    """Cards no notebook page has yet: every key of every domain with short, missing and long values."""
    long_text = "a value much longer than the column, of several words, " * 2
    cards = {}
    for d, keys in fp.CARD_FIELDS.items():
        cards[f"{d}/short"] = [(k, d if k == "domain" else "1") for k in keys]
        cards[f"{d}/missing"] = [(k, d if k == "domain" else "null") for k in keys]
        vals = ["x" * fp.WRAP, "y" * (fp.WRAP + 1), long_text.strip(), "z" * (2 * fp.WRAP + 3),
                "[" + ",".join(str(10 + i) for i in range(17)) + "]",
                "".join("[" + ",".join(map(str, range(1, 1 + j))) + "]" for j in (3, 5, 2)),
                "[1,2] and words", "° ± · ×", ""]
        rows, used = [], 0
        for i, k in enumerate(keys):
            v = fp._null(d if k == "domain" else vals[(i - 1) % len(vals)])
            if used + len(fp.wrap_value(v)) + len(keys) - i - 1 > max_lines():
                v = "null"   # keep the card on the square: every later field needs a line too
            rows.append((k, v))
            used += len(fp.wrap_value(v))
        cards[f"{d}/long"] = rows
    return cards


class CardUniformity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        inp = fp.Inputs(ROOT)
        cls.cards = {}
        for pid in inp.order:
            scan = inp.scan_path(pid)
            with Image.open(scan) as im:
                img = im.convert("RGB")
            card = fp.build_card(inp, pid, DATE, scan.read_bytes(), img)
            cls.cards[pid] = {d: card[d] for d in fp.DOMAINS}

    def lines_of(self, pid):
        return sum(len(fp.wrap_value(v)) for d in fp.DOMAINS for _, v in fp.slide_rows(d, self.cards[pid][d]))

    def nulls_of(self, pid):
        return sum(v == "null" for d in fp.DOMAINS for _, v in self.cards[pid][d])

    def test_settled_look(self):
        """The constants the 2026-11-29 record settled (docs/facsimile.md, Look)."""
        self.assertEqual((fp.W, fp.H, fp.MARGIN), (1080, 1080, 90))
        self.assertEqual((fp.PAD, fp.FONT_PX, fp.STEP), (60, 29, 46))
        self.assertEqual((fp.KEY_COL, fp.VAL_COL, fp.WRAP), (3, 19, 25))
        self.assertEqual((fp.PANEL_BG, fp.INK, fp.NUM_INK), ((14, 14, 14), (240, 240, 240), (110, 110, 110)))
        self.assertEqual(fp.FONT.name, "DejaVuSansMono.ttf")

    def test_sample_is_wide(self):
        """The sample covers what the issue names: short, long, missing fields, long values."""
        by_lines = sorted(self.cards, key=self.lines_of)
        self.assertLess(self.lines_of(by_lines[0]), self.lines_of(by_lines[-1]))
        self.assertGreater(max(self.nulls_of(p) for p in self.cards), 0)
        wrapped = [p for p in self.cards if any(len(fp.wrap_value(v)) > 1 for _, v in self.cards[p]["prosody"])]
        self.assertTrue(wrapped)
        wide_group = [p for p in self.cards if any(len(g) > fp.WRAP for _, v in self.cards[p]["prosody"]
                                                     for g in re.findall(r"\[[^\]]*\]", v))]
        self.assertTrue(wide_group, "no page has a stanza wider than the value column")

    def test_every_piece_every_domain_same_fields_same_order(self):
        for pid, card in self.cards.items():
            self.assertEqual(tuple(card), fp.DOMAINS, pid)
            for d in fp.DOMAINS:
                self.assertEqual(tuple(k for k, _ in card[d]), fp.CARD_FIELDS[d], f"{pid} {d}")
                self.assertEqual(card[d][0], ("domain", d), f"{pid} {d}")

    def test_every_piece_panel_measures_to_the_grid(self):
        widths = set()
        for pid, card in self.cards.items():
            for d in fp.DOMAINS:
                with self.subTest(page=pid, domain=d):
                    rows = fp.slide_rows(d, card[d])   # the caption-only fields are not drawn (#253)
                    measure_panel(self, rows, f"{pid} {d}")
                    widths.add(fp.card_panel(rows).width)
        self.assertEqual(len(widths), 1)

    def test_sampled_slides_are_centred_and_uniform(self):
        """Full slides for the shortest, longest and most-null cards (every domain) and the synthetic ones."""
        picks = {min(self.cards, key=self.lines_of), max(self.cards, key=self.lines_of),
                 max(self.cards, key=self.nulls_of), "diary1"}
        boxes = set()
        for pid in sorted(picks):
            for i, d in enumerate(fp.DOMAINS):
                with self.subTest(page=pid, domain=d):
                    x0, _, x1, _ = measure_slide(self, fp.slide_rows(d, self.cards[pid][d]), i + 1, f"{pid} {d}")
                    boxes.add((x0, x1))
        for name, rows in synthetic_cards().items():
            with self.subTest(card=name):
                x0, _, x1, _ = measure_slide(self, rows, fp.DOMAINS.index(name.split("/")[0]) + 1, name)
                boxes.add((x0, x1))
        self.assertEqual(len(boxes), 1, "card panels sit at different x positions")

    def test_synthetic_cards_measure_to_the_grid(self):
        cards = synthetic_cards()
        for d in fp.DOMAINS:   # every long card wraps, and the fullest reaches the most lines a slide holds
            self.assertGreater(len(expected_lines(cards[f"{d}/long"])), len(fp.CARD_FIELDS[d]), d)
        self.assertEqual(max(len(expected_lines(r)) for r in cards.values()), max_lines())
        with self.assertRaises(fp.Refused):
            fp.card_panel([("k", "v")] * (max_lines() + 1))
        for name, rows in cards.items():
            with self.subTest(card=name):
                measure_panel(self, rows, name)

    def test_long_values_wrap_inside_the_column_and_lose_nothing(self):
        for name, rows in synthetic_cards().items():
            for k, v in rows:
                lines = fp.wrap_value(v)
                self.assertTrue(all(len(w) <= fp.WRAP for w in lines), (name, k, lines))
                if fp.BRACKETED.fullmatch(v):
                    self.assertEqual("".join(lines), v, (name, k))
                else:
                    self.assertEqual("".join("".join(lines).split()), "".join(v.split()), (name, k))
        for pid, card in self.cards.items():
            for d in fp.DOMAINS:
                for k, v in card[d]:
                    self.assertTrue(all(len(w) <= fp.WRAP for w in fp.wrap_value(v)), (pid, k))

    def test_wrap_value_bracketed(self):
        group = "[" + ",".join(str(n) for n in range(10, 27)) + "]"   # 53 cells, wider than the column
        lines = fp.wrap_value("[1,2]" + group + "[3]")
        self.assertEqual(lines[0], "[1,2]")                       # a wide group starts its own line
        self.assertEqual("".join(lines), "[1,2]" + group + "[3]")
        self.assertTrue(all(len(w) <= fp.WRAP for w in lines))
        self.assertTrue(all(w.endswith(",") for w in lines[1:-1]))   # cut after a comma
        self.assertEqual(fp.wrap_value("[1,2,3,4,5][6,7,8,9,10][11,12,13]"),
                         ["[1,2,3,4,5][6,7,8,9,10]", "[11,12,13]"])  # groups that fit stay whole
        self.assertEqual(fp.wrap_value("[" + "1" * 30 + "]"), ["[" + "1" * 24, "1" * 6 + "]"])
        self.assertEqual(fp.wrap_value("[1,2] " + "w " * 12), textwrap.wrap("[1,2] " + "w " * 12, fp.WRAP))

    def test_same_input_same_bytes(self):
        rows = self.cards["diary1"]["prosody"]
        self.assertEqual(fp.card_slide(rows, 5).tobytes(), fp.card_slide(rows, 5).tobytes())


if __name__ == "__main__":
    unittest.main()
