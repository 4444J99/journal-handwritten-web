"""The reader's code never contains a transcription line (journal-handwritten-web #4 follow-up).

tools/post_poem.py leak_check refuses a public build in which a multi-word line of an unpublished
block appears in any output text file. The reader's code ships whole in every build, so a code
comment that happens to equal a page's reading (a marker example such as a struck or inserted
passage) fails every release packet. That check needs the font environment and is skipped without
it; this one runs on a bare checkout. It names offending lines by page and block, never by text.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"


def code_files():
    return [SITE / "index.html"] + sorted(SITE.glob("*.js"))


class SiteCodeHoldsNoReading(unittest.TestCase):
    def test_no_multi_word_reading_in_the_reader_code(self):
        j = json.loads((SITE / "data" / "j.json").read_text(encoding="utf-8"))
        where = {}
        for p in j["pages"]:
            for bi, b in enumerate(p["B"]):
                for s in b["L"]:
                    if isinstance(s, str) and len(s) >= 12 and re.search(r"\s", s):
                        where.setdefault(s, []).append(f"{p['id']} block {bi}")
                for s in p.get("u") or []:
                    if isinstance(s, str) and len(s) >= 12 and re.search(r"\s", s):
                        where.setdefault(s, []).append(f"{p['id']} note")
        found = []
        for f in code_files():
            text = f.read_text(encoding="utf-8", errors="ignore")
            for s, places in where.items():
                if s in text or json.dumps(s)[1:-1] in text:
                    found.append(f"{f.relative_to(ROOT)}: a reading of {', '.join(places[:3])}")
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
