"""tools/font_rename.py: the name search and rewrite rules, without fontTools (issue #680)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import font_rename as fr  # noqa: E402

OLD = fr.OLD


class FontRename(unittest.TestCase):
    def test_text_hit_is_case_insensitive(self):
        self.assertTrue(fr.text_hit(f"x {OLD.upper()} y"))
        self.assertFalse(fr.text_hit("ajp-scribbles"))

    def test_raw_hit_finds_ascii_and_both_utf16_forms(self):
        for enc in ("ascii", "utf-16-be", "utf-16-le"):
            self.assertTrue(fr.raw_hit(b"\x00\x01" + OLD.encode(enc) + b"\x02"), enc)
        self.assertFalse(fr.raw_hit(b"nothing here"))
        self.assertTrue(fr.text_hit(OLD.encode("ascii")))

    def test_rewrite_uses_the_most_specific_field_first(self):
        args = ("Family", "Full Name", "Post-Script")
        self.assertEqual(fr.rewrite(f"{OLD}diary-regular", *args), "Post-Script")
        self.assertEqual(fr.rewrite(f"{OLD} diary regular", *args), "Full Name")
        self.assertEqual(fr.rewrite(f"{OLD}_diary_regular", *args), "Full Name")
        self.assertEqual(fr.rewrite(f"{OLD}-diary", *args), "Family")
        self.assertEqual(fr.rewrite(f"made by {OLD}", *args), "made by Family")

    def test_rewrite_leaves_other_text_alone_and_leaves_no_hit(self):
        s = "Copyright someone else"
        self.assertEqual(fr.rewrite(s, "F", "N", "P"), s)
        self.assertFalse(fr.text_hit(fr.rewrite(f"{OLD}diary {OLD}", "F", "N", "P")))

    def test_rewrite_does_not_interpret_replacement_text(self):
        self.assertEqual(fr.rewrite(OLD, r"a\1b", "N", "P"), r"a\1b")


if __name__ == "__main__":
    unittest.main()
