"""docs/lineage-and-precedents.md: every repository path it names exists (#202)."""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOC = REPO / "docs" / "lineage-and-precedents.md"
PATH_RE = re.compile(r"`([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+)`")
STATES = ("built", "partial", "missing")


def table_rows(text):
    for line in text.splitlines():
        if line.startswith("| ") and not line.startswith("| Precedent") and not line.startswith("|---"):
            yield [c.strip() for c in line.strip().strip("|").split("|")]


class LineageDocTests(unittest.TestCase):
    def setUp(self):
        self.text = DOC.read_text(encoding="utf-8")

    def test_every_named_path_exists(self):
        paths = sorted(set(PATH_RE.findall(self.text)))
        self.assertGreater(len(paths), 20)
        missing = [p for p in paths if not (REPO / p).exists()]
        self.assertEqual(missing, [], f"paths named in {DOC.name} that do not exist")

    def test_every_row_has_four_cells_and_a_known_state(self):
        rows = list(table_rows(self.text))
        self.assertGreater(len(rows), 25)
        for row in rows:
            self.assertEqual(len(row), 4, row)
            self.assertTrue(row[3].startswith(STATES), row)

    def test_built_rows_name_a_path_and_missing_rows_name_none(self):
        for precedent, feature, mechanism, state in table_rows(self.text):
            if state.startswith("missing"):
                self.assertEqual(mechanism, "none", precedent)
            else:
                self.assertTrue(PATH_RE.search(mechanism), (precedent, feature))

    def test_the_chat_record_it_cites_exists(self):
        self.assertTrue((REPO / "docs/chats/2026-11-28-literary-lineage-and-precedents.md").is_file())


if __name__ == "__main__":
    unittest.main()
