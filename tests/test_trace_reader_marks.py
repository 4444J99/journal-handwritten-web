"""tools/trace_reader_marks.py: component finding and boundary tracing on tiny pixel sets (issue #680)."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import trace_reader_marks as t  # noqa: E402


def block(x0, y0, w, h):
    return {(x, y) for x in range(x0, x0 + w) for y in range(y0, y0 + h)}


class TraceReaderMarks(unittest.TestCase):
    def test_components_are_eight_connected_and_largest_first(self):
        diag = {(0, 0), (1, 1)}
        small = block(10, 10, 1, 1)
        big = block(20, 0, 3, 3)
        got = t.components(diag | small | big)
        self.assertEqual([len(g) for g in got], [9, 2, 1])
        self.assertEqual(got[1], diag)

    def test_components_do_not_change_pixels(self):
        pixels = block(0, 0, 2, 2) | block(5, 5, 2, 1)
        self.assertEqual(set().union(*t.components(pixels)), pixels)

    def test_a_filled_rectangle_traces_to_its_four_corners(self):
        loops = t.boundary_loops(block(2, 3, 4, 2))
        self.assertEqual(len(loops), 1)
        self.assertEqual(sorted(loops[0]), [(2, 3), (2, 5), (6, 3), (6, 5)])

    def test_a_hole_is_a_second_loop(self):
        ring = block(0, 0, 3, 3) - {(1, 1)}
        loops = t.boundary_loops(ring)
        self.assertEqual(len(loops), 2)
        self.assertEqual(sorted(len(l) for l in loops), [4, 4])

    def test_tracing_is_deterministic(self):
        pixels = block(0, 0, 3, 3) - {(1, 1)} | {(5, 5)}
        self.assertEqual(t.boundary_loops(pixels), t.boundary_loops(set(pixels)))

    def test_svg_for_names_the_mark_and_carries_no_script(self):
        svg, symbol = t.svg_for("crown", block(0, 0, 3, 2), 0)
        self.assertIn('aria-label="Author-drawn crown"', svg)
        self.assertIn('id="author-crown-mark"', symbol)
        self.assertIn('fill-rule="evenodd"', svg)
        self.assertNotIn("<script", svg)
        m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
        self.assertEqual((float(m.group(1)), float(m.group(2))), (9.0, 8.0))

    def test_rotation_changes_the_path_but_not_the_loop_count(self):
        flat = t.svg_for("m", block(0, 0, 4, 2), 0)[0]
        turned = t.svg_for("m", block(0, 0, 4, 2), 30)[0]
        self.assertNotEqual(flat, turned)
        self.assertEqual(flat.count("M"), turned.count("M"))


if __name__ == "__main__":
    unittest.main()
