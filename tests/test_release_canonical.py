"""tools/release_canonical.py: the typed-JSON release digest encoding (issue #680)."""
import json
import math
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from release_canonical import canonical  # noqa: E402


class ReleaseCanonical(unittest.TestCase):
    def test_every_value_is_type_tagged(self):
        got = json.loads(canonical({"b": [None, True, "x"], "a": 1}))
        self.assertEqual(got[0], "versforms.typed-json.v1")
        self.assertEqual(got[1], ["object", [
            ["a", ["number", struct.pack(">d", 1.0).hex()]],
            ["b", ["array", [["null"], ["boolean", True], ["string", "x"]]]],
        ]])

    def test_output_is_compact_and_independent_of_key_order(self):
        self.assertEqual(canonical({"a": 1, "b": 2}), canonical({"b": 2, "a": 1}))
        self.assertNotIn(" ", canonical({"a": [1, 2]}))

    def test_keys_sort_in_utf16_order_not_code_point_order(self):
        # U+FF5E (BMP) sorts after U+1F600 (surrogates D83D..) in code points but before it in UTF-16.
        out = json.loads(canonical({"～": 0, "\U0001F600": 0}))[1][1]
        self.assertEqual([k for k, _ in out], ["\U0001F600", "～"])

    def test_negative_zero_equals_zero_and_one_is_not_true(self):
        self.assertEqual(canonical(-0.0), canonical(0))
        self.assertNotEqual(canonical(1), canonical(True))

    def test_non_finite_and_unsafe_numbers_are_refused(self):
        for bad in (math.nan, math.inf, -math.inf, 2 ** 53, -(2 ** 53), 1e300):
            with self.assertRaises(ValueError, msg=repr(bad)):
                canonical(bad)
        canonical(2 ** 53 - 1)

    def test_non_json_values_and_non_string_keys_are_refused(self):
        for bad in (b"x", (1, 2), {1, 2}, {1: "a"}, object()):
            with self.assertRaises(ValueError, msg=repr(bad)):
                canonical(bad)

    def test_cycles_are_refused_but_shared_values_are_not(self):
        loop = []
        loop.append(loop)
        with self.assertRaises(ValueError):
            canonical(loop)
        shared = [1]
        canonical([shared, shared])

    def test_lone_surrogates_are_refused(self):
        with self.assertRaises(UnicodeEncodeError):
            canonical("\ud800")
        with self.assertRaises(UnicodeEncodeError):
            canonical({"\ud800": 1})

    def test_non_ascii_text_is_kept_raw(self):
        self.assertIn("é", canonical("é"))


if __name__ == "__main__":
    unittest.main()
