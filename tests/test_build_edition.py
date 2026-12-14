"""Typeset edition (journal-handwritten-web #220): verified pieces only, exact lineation, no added text."""
import copy
import io
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_edition as be  # noqa: E402

LABELS = {"facsimile", "reader", "card"}


def quiet(fn, *a, **k):
    with redirect_stdout(io.StringIO()):
        return fn(*a, **k)


class Text(HTMLParser):
    """Visible text, split into the article (the poem), the card blocks and everything else."""

    def __init__(self):
        super().__init__()
        self.stack, self.article, self.cards, self.other, self.lines = [], [], [], [], []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.stack.append((tag, a.get("class")))
        if tag in ("style", "title"):
            self.skip += 1
        if a.get("class") == "line":
            self.lines.append("")

    def handle_endtag(self, tag):
        while self.stack:
            t, _ = self.stack.pop()
            if t in ("style", "title"):
                self.skip -= 1
            if t == tag:
                break

    def handle_data(self, data):
        if self.skip:
            return
        classes = {c for _, c in self.stack}
        if "text" in classes:
            self.article.append(data)
            if "line" in classes:
                self.lines[-1] += data
        elif "card" in classes:
            self.cards.append(data)
        elif data.strip():
            self.other.append(data.strip())


def visible(html):
    t = Text()
    t.feed(html)
    return t


def expected_lines(data, piece_id):
    pc = next(p for p in data.j["pieces"] if p["id"] == piece_id)
    v = pc["V"][pc["top"]]
    out = []
    for pg, blocks in v["P"]:
        page = data.pages[pg]
        for bi in blocks:
            out.append([be.reading(data, page, bi, li)[0] for li in range(len(page["B"][bi]["L"]))])
    return out


def strip_markup(s):
    return "".join(n.get("s", "") if n["t"] == "x" else strip_markup_nodes(n.get("c", [])) for n in be.parse(s))


def strip_markup_nodes(nodes):
    return "".join(n.get("s", "") if n["t"] == "x" else strip_markup_nodes(n.get("c", [])) for n in nodes)


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files, cls.skipped = be.build(ROOT)
        cls.data = be.Data(ROOT)

    def test_committed_edition_is_current(self):
        self.assertEqual(quiet(be.main, ["--check"]), 0, "site/edition differs from a fresh build: run tools/build_edition.py --write")

    def test_a_flagged_page_is_indexed_only_once_it_is_up(self):
        """The reader shows a flagged page's card once the author has posted it, and not before."""
        pages = set(be.facsimile_pages(self.data))
        flagged = set(self.data.inp.flagged)
        up = flagged & set(self.data.posted)
        self.assertTrue(up, "the record names posted flagged pages")
        self.assertLessEqual(up, pages)
        self.assertEqual((flagged - set(self.data.posted)) & pages, set())

    def test_deterministic(self):
        again, _ = be.build(ROOT)
        self.assertEqual(again, self.files)

    def test_only_fully_verified_pieces(self):
        for name in self.files:
            pid = name[:-5]
            pc = next(p for p in self.data.j["pieces"] if p["id"] == pid)
            ed, why = be.edition_of(self.data, pc)
            self.assertIsNotNone(ed, why)
        self.assertIn("p001.html", self.files)
        self.assertEqual(len(self.files) + len(self.skipped), len(self.data.j["pieces"]))
        for pid, why in self.skipped.items():
            self.assertTrue(why, pid)

    def test_lineation_and_stanzas_exact(self):
        html = self.files["p001.html"]
        exp = expected_lines(self.data, "p001")
        stanzas = re.findall(r'<div class="stanza">\n(.*?)\n</div>', html, re.S)
        self.assertEqual([len(s.split("\n")) for s in stanzas], [len(s) for s in exp])
        got = visible(html).lines
        self.assertEqual(got, [strip_markup(x) for s in exp for x in s])
        # every line of the version is exactly the j.json line (p001's top version is all 'confirmed')
        page = self.data.pages["diary1"]
        self.assertEqual(got, [l for b in page["B"] for l in b["L"]])

    def test_no_added_text(self):
        for name, html in self.files.items():
            t = visible(html)
            self.assertTrue(set(t.other) <= LABELS, t.other)
            article = "".join(t.article)
            self.assertEqual(re.sub(r"\s", "", article), re.sub(r"\s", "", "".join(t.lines)))
            title = re.search(r"<title>(.*?)</title>", html).group(1)
            self.assertEqual(title, name[:-5] + " edition")

    def test_card_is_build_card(self):
        html = self.files["p001.html"]
        card = re.search(r'<pre class="card">(.*?)</pre>', html, re.S).group(1)
        import html as h
        self.assertEqual(h.unescape(card), be.card_text(self.data, "diary1"))
        rows = [l.split("  ", 1)[0] for l in h.unescape(card).splitlines() if l]
        self.assertEqual(rows, [k for d in be.fp.DOMAINS for k in be.fp.CARD_FIELDS[d]])

    def test_facsimile_one_tap_and_print(self):
        html = self.files["p001.html"]
        self.assertIn('<details><summary>facsimile</summary>\n<img class="scan" src="../img/i/diary1.jpg"', html)
        self.assertIn('href="../index.html#read-diary1"', html)
        self.assertTrue((ROOT / "site" / "img" / "i" / "diary1.jpg").is_file())
        self.assertRegex(html, r"@media print\{[^}]*@page[^}]*\}[\s\S]*\.more\{display:none\}")

    def test_no_forbidden_strings(self):
        for html in self.files.values():
            low = html.lower()
            for bad in ("etceter", "/volumes/", "/users/", "/home/", "http://", "https://", "<script"):
                self.assertNotIn(bad, low)


class Refusals(unittest.TestCase):
    def setUp(self):
        self.data = be.Data(ROOT)
        self.data.reviews = copy.deepcopy(self.data.reviews)
        self.data.pages = copy.deepcopy(self.data.pages)
        self.pc = next(p for p in self.data.j["pieces"] if p["id"] == "p001")

    def ed(self):
        return be.edition_of(self.data, self.pc)

    def test_baseline(self):
        self.assertIsNotNone(self.ed()[0])

    def test_unreviewed_line(self):
        del self.data.reviews["diary1-3-2"]
        ed, why = self.ed()
        self.assertIsNone(ed)
        self.assertIn("diary1-3-2", why)

    def test_unsettled_review(self):
        self.data.reviews["diary1-0-0"] = dict(self.data.reviews["diary1-0-0"], status="flagged")
        self.assertIsNone(self.ed()[0])

    def test_stale_review(self):
        self.data.pages["diary1"]["B"][0]["L"][0] = "another reading"
        ed, why = self.ed()
        self.assertIsNone(ed)
        self.assertIn("another reading of the line", why)

    def test_correction_used_with_marks(self):
        rv = self.data.reviews["diary1-0-1"]
        self.data.reviews["diary1-0-1"] = dict(rv, status="corrected", text="A [[struck: b]] [[ins: c]] d")
        ed, _ = self.ed()
        self.assertEqual(ed["stanzas"][0][1]["text"], "A [[struck: b]] [[ins: c]] d")
        html = be.render(self.data, ed)
        self.assertIn('<div class="line" id="diary1-0-1">A <del>b</del> <ins>c</ins> d</div>', html)

    def test_unresolved_marks_refused(self):
        rv = self.data.reviews["diary1-0-1"]
        for text in ("a [[?]] b", "a [[? guess]] b", "[[quoted passage: x]]", "[[struck: a [[?]]]]"):
            self.data.reviews["diary1-0-1"] = dict(rv, status="corrected", text=text)
            self.assertIsNone(self.ed()[0], text)

    def test_reader_disagrees(self):
        self.data.accepted = dict(self.data.accepted, **{"diary1-0-1": "something else"})
        with self.assertRaises(be.Disagree):
            self.ed()

    def test_withheld_pool(self):
        for pool in ("reserve", "archive", 7):
            self.data.pools = {"p001": {"pool": pool}}
            ed, why = self.ed()
            self.assertIsNone(ed)
            self.assertIn("withheld", why)
        self.data.pools = {}
        self.assertIsNotNone(self.ed()[0])

    def test_quotation_block(self):
        self.data.pages["diary1"]["B"][2]["t"] = 4
        ed, why = self.ed()
        self.assertIsNone(ed)
        self.assertIn("quotation", why)

    def test_posted_date_fills_card(self):
        self.data.posted = {"diary1": "2026-12-03"}
        card = be.card_text(self.data, "diary1")
        self.assertIn("entered  2026-12-03", card)
        self.assertIn("rev.date  2026-12-03", card)


class Cli(unittest.TestCase):
    def test_write_removes_stale_and_check(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "edition"
            out.mkdir()
            (out / "p999.html").write_text("stale")
            self.assertEqual(quiet(be.main, ["--write", "--out", str(out)]), 0)
            self.assertFalse((out / "p999.html").exists())
            self.assertTrue((out / "p001.html").is_file())
            self.assertEqual(quiet(be.main, ["--check", "--out", str(out)]), 0)
            (out / "p001.html").write_text("edited")
            self.assertEqual(quiet(be.main, ["--check", "--out", str(out)]), 1)

    def test_usage(self):
        with redirect_stdout(io.StringIO()), io.StringIO() as err:
            sys_stderr, sys.stderr = sys.stderr, err
            try:
                self.assertEqual(be.main(["--write", "--check"]), 64)
            finally:
                sys.stderr = sys_stderr


if __name__ == "__main__":
    unittest.main()
