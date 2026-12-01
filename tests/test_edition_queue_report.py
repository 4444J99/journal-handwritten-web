"""edition_queue_report: page→piece map and gate-line filtering (no poem text)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import edition_queue_report as eqr  # noqa: E402


class EditionQueueReport(unittest.TestCase):
    def test_pages_to_pieces_notebook_order_owners(self):
        pieces = eqr.pages_to_pieces(ROOT, ["diary1", "diary2", "diary2a"])
        self.assertEqual(pieces, ["p001", "p002", "p003"])

    def test_keep_lines_drops_unrelated_noise(self):
        text = "\n".join(
            [
                "export: /tmp/x",
                "Posting p001 (dry run)",
                "PASS  gate (a) in Series [p001]: pool is 'series'",
                "some unrelated log line with SECRET WORDS",
                "FAIL  gate (b) every line confirmed or corrected [p001]: 1 of 2",
                "WARN  stop embedded font: needs --accept-embedded-font",
                "REFUSED: 1 gate(s) failed.",
            ]
        )
        kept = eqr.keep_lines(text)
        self.assertEqual(
            kept,
            [
                "export: /tmp/x",
                "Posting p001 (dry run)",
                "PASS  gate (a) in Series [p001]: pool is 'series'",
                "FAIL  gate (b) every line confirmed or corrected [p001]: 1 of 2",
                "WARN  stop embedded font: needs --accept-embedded-font",
                "REFUSED: 1 gate(s) failed.",
            ],
        )
        self.assertTrue(all("SECRET" not in ln for ln in kept))


if __name__ == "__main__":
    unittest.main()
